"""Reflex session state for a local, single-pair comparison."""

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path

import reflex as rx

from scripts.comparison import compare
from scripts.documents import MAX_BYTES, MAX_CHARS, Document, from_bytes, from_file
from scripts.errors import InferenceError, InputError
from scripts.matching import manual_criteria

from .presentation import View, present

DATA = Path(__file__).resolve().parents[1] / "Data"
SAMPLES = {
    "resume": {
        "Barry Allen · Front end": "Resumes/barry_allen_fe.pdf",
        "Alfred Pennyworth · Product": "Resumes/alfred_pennyworth_pm.pdf",
        "Bruce Wayne · Full stack": "Resumes/bruce_wayne_fullstack.pdf",
        "Harvey Dent · Machine learning": "Resumes/harvey_dent_mle.pdf",
        "John Doe · Java": "Resumes/john_doe.pdf",
    },
    "job": {
        "Front-end engineer": "JobDescription/job_desc_front_end_engineer.pdf",
        "Full-stack engineer": "JobDescription/job_desc_full_stack_engineer.pdf",
        "Java developer": "JobDescription/job_desc_java_developer.pdf",
        "Product manager": "JobDescription/job_desc_product_manager.pdf",
    },
}
MODES = ("sample", "paste", "upload")
TABS = ("Skills", "Scores", "Parser")
LOG = logging.getLogger(__name__)


UPLOAD_LIMIT = "Select one PDF, DOCX or text file up to 5 MiB."


def safe_error(exception: Exception) -> rx.event.EventSpec:
    """The underlying exception may include private file contents."""
    LOG.error("Unexpected local comparison error (%s)", type(exception).__name__)
    return rx.toast.error(
        "Comparison failed. Check the local installation and try again."
    )


async def read_upload(files: list[rx.UploadFile], *, ocr: bool = False) -> Document:
    if len(files) != 1:
        raise InputError(UPLOAD_LIMIT)
    file = files[0]
    suffix = Path(file.filename or "").suffix
    content = await file.read(MAX_BYTES + 1)
    return await asyncio.to_thread(from_bytes, content, suffix, ocr=ocr)


def _entries(value: str) -> list[str]:
    return [line.strip() for line in value.splitlines() if line.strip()]


class AnalysisState(rx.State):
    resume_mode: str = "sample"
    job_mode: str = "sample"
    resume_sample: str = next(iter(SAMPLES["resume"]))
    job_sample: str = next(iter(SAMPLES["job"]))
    resume_text: str = ""
    job_text: str = ""
    resume_name: str = ""
    job_name: str = ""
    _resume_upload: Document | None = None
    _job_upload: Document | None = None
    required: str = ""
    preferred: str = ""
    custom: bool = False
    ocr: bool = False
    view: rx.Field[View] = rx.field(default_factory=View)
    ready: bool = False
    busy: bool = False
    error: str = ""
    tab: str = "Skills"
    download: rx.Field[dict[str, object]] = rx.field(default_factory=dict[str, object])

    def _invalidate(self) -> None:
        self.ready = False
        self.error = ""
        self.view = View()
        self.download = {}

    @rx.event
    def clear_all(self) -> None:
        self.reset()
        self.resume_mode = self.job_mode = "paste"
        self._resume_upload = self._job_upload = None

    @rx.event
    def change_mode(self, side: str, mode: str) -> None:
        if side not in SAMPLES or mode not in MODES or self.busy:
            return
        self._invalidate()
        if side == "resume":
            self.resume_mode = mode
        else:
            self.job_mode = mode
            self._reset_criteria()

    @rx.event
    def select_sample(self, side: str, name: str) -> None:
        self._invalidate()
        if side not in SAMPLES or name not in SAMPLES[side]:
            self.error = "Select a bundled sample."
        elif side == "resume":
            self.resume_sample = name
        else:
            self.job_sample = name
            self._reset_criteria()

    def _reset_criteria(self) -> None:
        self.custom = False
        self.required = self.preferred = ""

    @rx.event
    def edit_text(self, side: str, text: str) -> None:
        self._invalidate()
        if len(text) > MAX_CHARS:
            self.error = f"Use at most {MAX_CHARS} characters per document."
            text = ""
        if side == "resume":
            self.resume_text = text
        elif side == "job":
            self.job_text = text
            self._reset_criteria()

    @rx.event
    def toggle_custom(self) -> None:
        self._invalidate()
        self.custom = not self.custom

    @rx.event
    def edit_criteria(self, priority: str, text: str) -> None:
        self._invalidate()
        if priority == "required":
            self.required = text
        elif priority == "preferred":
            self.preferred = text

    @rx.event
    def toggle_ocr(self) -> None:
        self.ocr = not self.ocr

    @rx.event
    def select_tab(self, tab: str) -> None:
        if tab in TABS:
            self.tab = tab

    def _forget_upload(self, side: str) -> None:
        self._invalidate()
        if side == "resume":
            self._resume_upload = None
            self.resume_name = ""
        else:
            self._job_upload = None
            self.job_name = ""
            self._reset_criteria()

    @rx.event
    def reject_upload(self, side: str) -> None:
        if side in SAMPLES:
            self._forget_upload(side)
            self.error = UPLOAD_LIMIT

    async def _accept(
        self, side: str, files: list[rx.UploadFile]
    ) -> AsyncIterator[None]:
        self._forget_upload(side)
        self.busy = True
        yield
        try:
            doc = await read_upload(files, ocr=self.ocr)
            name = files[0].filename or "Uploaded document"
            if side == "resume":
                self._resume_upload = doc
                self.resume_name = name
            else:
                self._job_upload = doc
                self.job_name = name
        except InputError as exc:
            self.error = str(exc)
        except OSError as exc:
            LOG.error("Upload failed (%s)", type(exc).__name__)
            self.error = "Could not read the upload. Try pasting the text."
        finally:
            self.busy = False

    @rx.event
    async def upload_resume(self, files: list[rx.UploadFile]) -> AsyncIterator[None]:
        async for step in self._accept("resume", files):
            yield step

    @rx.event
    async def upload_job(self, files: list[rx.UploadFile]) -> AsyncIterator[None]:
        async for step in self._accept("job", files):
            yield step

    async def _document(self, side: str) -> Document:
        is_resume = side == "resume"
        mode = self.resume_mode if is_resume else self.job_mode
        if mode == "sample":
            name = self.resume_sample if is_resume else self.job_sample
            return await asyncio.to_thread(from_file, DATA / SAMPLES[side][name])
        if mode == "paste":
            text = self.resume_text if is_resume else self.job_text
            if text.strip():
                return Document(text)
        if mode == "upload":
            doc = self._resume_upload if is_resume else self._job_upload
            if doc is not None:
                return doc
        raise InputError(f"Provide the {side} before comparing.")

    @rx.event
    async def analyze(self) -> AsyncIterator[None]:
        if self.busy:
            return
        self._invalidate()
        self.busy = True
        yield
        try:
            resume = await self._document("resume")
            job = await self._document("job")
            overrides = None
            if self.custom:
                overrides = manual_criteria(
                    _entries(self.required), _entries(self.preferred)
                )
                if not overrides:
                    raise InputError(
                        "Enter at least one skill or use automatic detection."
                    )
            result = await asyncio.to_thread(compare, resume, job, [], overrides)
            if not self.custom:
                rows = result.assessment.items
                self.required = "\n".join(
                    r.skill for r in rows if r.priority != "preferred"
                )
                self.preferred = "\n".join(
                    r.skill for r in rows if r.priority == "preferred"
                )
            self.view = present(result, resume, job)
            self.download = asdict(result)
            self.tab = "Skills"
            self.ready = True
        except (InferenceError, InputError) as exc:
            self.error = str(exc)
        finally:
            self.busy = False
