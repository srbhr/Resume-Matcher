"""Session-local inputs and reports. Browser paths are labels, never disk paths."""

import asyncio
import logging
import re
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor

import reflex as rx

from resume_matcher import Document, InferenceError, InputError, parse_bytes
from resume_matcher.matching import evidence_lines
from resume_matcher.parsing.documents import MAX_BYTES, SUPPORTED

from .presentation import Detail, Report, Row

LOG = logging.getLogger(__name__)
MAX_RESUMES = 100
MAX_JOBS = 20
LIMIT = f"Choose 1–{MAX_JOBS} jobs and 1–{MAX_RESUMES} resumes. Each file can be up to 5 MiB."


def safe_error(exception: Exception) -> rx.event.EventSpec:
    LOG.error("Unexpected report error (%s)", type(exception).__name__)
    return rx.toast.error("Could not create the report. Check the local installation.")


def _role(file: rx.UploadFile) -> str | None:
    path = file.path
    if not path or path.suffix.lower() not in SUPPORTED or path.name.startswith("."):
        return None
    for part in reversed(path.parts[:-1]):
        parent = re.sub(r"[ _-]", "", part.casefold())
        if parent in {"jobs", "jobdescription", "jobdescriptions"}:
            return "job"
        if parent == "resumes":
            return "resume"
    return None


def folder(files: list[rx.UploadFile]):
    """Sort relative paths naturally so resume 10 follows resume 9."""
    jobs, resumes = [], []
    for file in files:
        role = _role(file)
        if role == "job":
            jobs.append(file)
        elif role == "resume":
            resumes.append(file)
    if not jobs or not resumes:
        raise InputError(
            "Choose a folder containing Jobs and Resumes subfolders with PDF, DOCX or TXT files."
        )
    if len(resumes) > MAX_RESUMES or len(jobs) > MAX_JOBS:
        raise InputError(LIMIT)

    def key(file):
        return [
            int(s) if s.isdecimal() else s
            for s in re.split(r"(\d+)", str(file.path).casefold())
        ]

    def read(indexed):
        i, file = indexed
        try:
            doc = parse_bytes(file.file.read(MAX_BYTES + 1), file.path.suffix)
            if i >= len(jobs):
                evidence_lines(doc)
            return doc
        except InputError as exc:
            raise InputError(f"{file.filename}: {exc}") from exc

    jobs.sort(key=key)
    resumes.sort(key=key)
    with ThreadPoolExecutor(max_workers=4) as pool:
        docs = list(pool.map(read, enumerate(jobs + resumes)))
    return (
        [f.filename for f in jobs],
        docs[: len(jobs)],
        [f.filename for f in resumes],
        docs[len(jobs) :],
    )


class AnalysisState(rx.State):
    mode: str = "folder"
    busy: bool = False
    error: str = ""
    jobs: rx.Field[list[str]] = rx.field(default_factory=list[str])
    job: int = 1
    rows: rx.Field[list[Row]] = rx.field(default_factory=list[Row])
    detail: rx.Field[Detail] = rx.field(default_factory=Detail)
    download: rx.Field[dict[str, object]] = rx.field(default_factory=dict[str, object])
    _jobs: rx.Field[list[Document]] = rx.field(default_factory=list[Document])
    _resumes: rx.Field[list[Document]] = rx.field(default_factory=list[Document])
    _names: rx.Field[list[str]] = rx.field(default_factory=list[str])
    _reports: rx.Field[dict[int, Report]] = rx.field(default_factory=dict[int, Report])

    @rx.event
    def clear_all(self):
        if not self.busy:
            self.reset()

    @rx.event
    def change_mode(self, mode: str):
        if not self.busy and mode in ("paste", "folder"):
            self.reset()
            self.mode = mode

    @rx.event
    def reject_upload(self):
        self.clear_all()
        self.error = LIMIT

    def _show(self, report: Report):
        self.job = report.job
        self.rows = report.rows
        self.download = report.export()
        self.detail = report.detail(1, self._resumes)

    async def _rank(self, job: int):
        if job not in self._reports:
            self._reports[job] = await asyncio.to_thread(
                Report.build, job, self._jobs[job - 1], self._resumes, self._names
            )
        self._show(self._reports[job])

    @rx.event
    async def upload_folder(self, files: list[rx.UploadFile]) -> AsyncIterator[None]:
        if self.busy:
            return
        self.reset()
        self.busy = True
        yield
        try:
            self.jobs, self._jobs, self._names, self._resumes = await asyncio.to_thread(
                folder, files
            )
            await self._rank(1)
        except (InputError, InferenceError) as exc:
            self.reset()
            self.error = str(exc)
        finally:
            self.busy = False

    @rx.event
    async def compare(self, fields: dict[str, str]) -> AsyncIterator[None]:
        if self.busy:
            return
        self.change_mode("paste")
        self.busy = True
        yield
        try:
            if not all(fields.get(k, "").strip() for k in ("job", "resume")):
                raise InputError("Paste both a job description and a resume.")
            self.jobs = ["Pasted job description"]
            self._jobs = [Document(fields["job"])]
            self._names = ["Pasted resume"]
            self._resumes = [Document(fields["resume"])]
            await self._rank(1)
        except (InputError, InferenceError) as exc:
            self.reset()
            self.mode = "paste"
            self.error = str(exc)
        finally:
            self.busy = False

    @rx.event
    async def select_job(self, value: str) -> AsyncIterator[None]:
        if self.busy or value not in {str(i + 1) for i in range(len(self.jobs))}:
            return
        self.busy = True
        self.error = ""
        yield
        try:
            await self._rank(int(value))
        except (InputError, InferenceError) as exc:
            self.error = str(exc)
        finally:
            self.busy = False

    @rx.event
    def select_resume(self, position: int):
        if not self.busy and 1 <= position <= len(self.rows):
            self.detail = self._reports[self.job].detail(position, self._resumes)
