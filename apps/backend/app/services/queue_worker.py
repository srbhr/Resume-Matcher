"""Background queue worker for sequential resume tailoring with rate limiting and metadata extraction."""

import asyncio
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import HTTPException

from app.ai_budget import operation_budget, operation_timeout_seconds
from app.ai_limits import PromptSizeError
from app.database import DatabaseBusyError, db, set_reset_guard
from app.schemas.models import PageFitSettings
from app.services.job_details import user_job_details
from app.services.processing_errors import classify_parse_failure
from app.services.progress import Progress, tracked_progress

logger = logging.getLogger(__name__)

# A company name after "at" / "@" is 2-40 characters of this set.
_COMPANY_AFTER_AT_RE = re.compile(r"[A-Za-z0-9&.\s]{2,40}")


def _split_role_at_company(line: str) -> tuple[str, str] | None:
    """Split "Role at Company" / "Role @ Company" in linear time.

    A single backtracking regex over a user-pasted line is quadratic on long
    whitespace runs. The company is at most 40 characters, so "at" must be one
    of the last 21 whitespace-separated tokens; only those are tried.
    """
    tokens = line.split()
    for i in range(max(1, len(tokens) - 21), len(tokens) - 1):
        if tokens[i].lower() in ("at", "@"):
            company = " ".join(tokens[i + 1 :])
            if _COMPANY_AFTER_AT_RE.fullmatch(company):
                return " ".join(tokens[:i]), company
    return None


# Words that head a section of a posting: "About the role", "About our team".
_SECTION_WORDS = frozenset(
    "a an and of our the this us you your "
    "benefits candidate company job opportunity organisation organization position "
    "requirements responsibilities role team work".split()
)


def _names_a_company(words: str) -> bool:
    """Whether what follows "About" is a name, not a section of the posting."""
    return not _SECTION_WORDS.issuperset(words.casefold().split())


def extract_job_details(text: str) -> dict[str, str]:
    """Heuristically extract role, company, and job_req_id from job description without LLM calls.

    Extracts details quickly and accurately from common job posting formats.
    """
    details: dict[str, str] = {
        "role": "",
        "company": "",
        "job_req_id": "",
    }
    if not text or not text.strip():
        return details

    lines = [line.strip() for line in text.strip().split("\n") if line.strip()]
    if not lines:
        return details

    # 1. Scan for explicit key-value labels in the first 25 lines
    for line in lines[:25]:
        # Role / Position / Title
        if not details["role"]:
            m_role = re.search(
                r"^(?:job\s+title|role|position|title)\s*[:\-]\s*(\S.*)$",
                line,
                re.IGNORECASE,
            )
            if m_role:
                details["role"] = m_role.group(1).strip()

        # Company / Organization / Client
        if not details["company"]:
            m_comp = re.search(
                r"^(?:company|organization|employer|client)\s*[:\-]\s*(\S.*)$",
                line,
                re.IGNORECASE,
            )
            if m_comp:
                details["company"] = m_comp.group(1).strip()

        # Job ID / Requisition ID / Req #
        if not details["job_req_id"]:
            m_id = re.search(
                r"(?:job\s*id|req(?:uisition)?\s*id|req\s*#|job\s*#|requisition)\s*(?:[:\-#]\s*)?([a-zA-Z0-9_\-]+)",
                line,
                re.IGNORECASE,
            )
            if m_id:
                details["job_req_id"] = m_id.group(1).strip()

    # 2. If role is still empty, look at first 3 non-empty lines
    if not details["role"]:
        for line in lines[:3]:
            # Pattern like "Senior Software Engineer at Stripe" or "Frontend Developer @ Google"
            at_split = _split_role_at_company(line)
            if at_split:
                details["role"] = at_split[0]
                if not details["company"]:
                    details["company"] = at_split[1]
                break
            # A short title-like line; skip section headers and the company name itself.
            if (
                len(line) < 70
                and not any(
                    w in line.lower()
                    for w in ["about us", "overview", "description", "welcome"]
                )
                and line.casefold() != details["company"].casefold()
            ):
                details["role"] = line
                break

    # 3. If company is still empty, check for "About <Company>" or "<Company> is looking for"
    if not details["company"]:
        for line in lines[:20]:
            m_about = re.search(
                r"^about\s+([A-Z][A-Za-z0-9&.\s]{2,35})\b", line, re.IGNORECASE
            )
            if m_about and _names_a_company(m_about.group(1)):
                details["company"] = m_about.group(1).strip()
                break
            m_hiring = re.search(
                r"^([A-Z][A-Za-z0-9&.\s]{2,35})\s+is\s+(?:looking|hiring|seeking)", line
            )
            if m_hiring:
                details["company"] = m_hiring.group(1).strip()
                break

    # Clean up and normalize string lengths
    details["role"] = details["role"][:70].strip()
    details["company"] = details["company"][:60].strip()
    details["job_req_id"] = details["job_req_id"][:35].strip()
    return details


def failure_code(error: Exception) -> str:
    """Map a failure to a stable code the client translates; details stay in the log."""
    if isinstance(error, HTTPException):
        if error.status_code == 404:
            return "not_found"
        if error.status_code == 422:
            return "too_large"
    if isinstance(error, PromptSizeError):
        return "too_large"
    if isinstance(error, TimeoutError):
        return "timeout"
    # A model failure gets the reason an upload gives: a refused key needs
    # different advice from a server that isn't running. The text helper wraps
    # provider errors in a ValueError, so the cause is the one to read.
    cause = error.__cause__ if isinstance(error, ValueError) else None
    code = classify_parse_failure(cause or error)
    if code == "model_timeout":
        return "timeout"
    return "failed" if code == "unknown" else code


def _typed_job_details(item: dict[str, Any]) -> dict[str, Any]:
    """The item's role and company that the user typed, keyed for ``user_job_details``.

    The row also holds what ``extract_job_details`` read off the posting. That is
    a guess, so it is left out and the extraction during tailoring decides. A row
    records which of the two the request gave; one queued before that was recorded
    is compared with a fresh reading instead, and a heading ("the role") that older
    versions queued as the company is left out.
    """
    given = item.get("user_details")
    if given is not None:
        return user_job_details(
            **{key: item.get(key) or "" for key in ("role", "company") if key in given}
        )
    guessed = extract_job_details(item.get("job_description") or "")
    typed = {
        key: value
        for key in ("role", "company")
        if (value := item.get(key) or "") != guessed[key]
        and (key == "role" or _names_a_company(value))
    }
    return user_job_details(**typed)


class QueueManager:
    """Tailor queued job descriptions one at a time, oldest first, in the API process.

    The ``queue_items`` table is the queue: the worker claims the oldest pending
    row, so items survive restarts and a deleted row is never picked up. Every
    database step is its own short transaction, so no write reservation is held
    while the LLM runs.
    """

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._wake = asyncio.Event()

    async def start(self) -> None:
        """Start the worker; it first returns rows left ``processing`` to ``pending``."""
        if self._task is not None:
            return
        self._wake = asyncio.Event()
        self._wake.set()
        self._task = asyncio.create_task(self._run(), name="tailoring-queue")
        logger.info("Tailoring queue worker started.")

    async def stop(self) -> None:
        """Cancel the worker and wait for it to finish unwinding."""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        # wait() lets a cancellation of stop() itself propagate, unlike
        # awaiting the task and swallowing every CancelledError.
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            # Let the worker finish handing its item back before the caller
            # moves on (shutdown closes the database next). A second cancel
            # interrupts this wait too.
            await asyncio.wait({task})
            raise
        if not task.cancelled():
            task.result()  # surface a crash that finished before the cancel landed
        logger.info("Tailoring queue worker stopped.")

    @asynccontextmanager
    async def paused(self) -> AsyncIterator[None]:
        """Stop the worker for the block, handing its in-flight item back.

        A database reset runs inside it. Without this a tailoring that is
        mid-LLM would save its job and resume after the tables were cleared.
        The worker is restarted afterwards if it was running.
        """
        was_running = self._task is not None
        try:
            # Inside the try: a cancelled stop must still restart the worker.
            await self.stop()
            yield
        finally:
            if was_running:
                await self.start()

    def notify(self) -> None:
        """Wake the worker after a new item was committed."""
        self._wake.set()

    async def _run(self) -> None:
        recovered = False
        while True:
            await self._wake.wait()
            self._wake.clear()
            try:
                if not recovered:
                    count = await db.requeue_interrupted_queue_items()
                    recovered = True
                    if count:
                        logger.info("Requeued %d interrupted tailoring item(s).", count)
                await self.drain()
            except Exception:
                logger.exception("Tailoring queue worker error; retrying shortly.")
                await asyncio.sleep(_RETRY_DELAY_SECONDS)
                self._wake.set()

    async def drain(self) -> None:
        """Process pending items until none is left, cooling down after each one."""
        while (item := await db.claim_next_queue_item()) is not None:
            await self._process_item(item)
            if item["rate_limit_seconds"] > 0:
                await self._cooldown(item["rate_limit_seconds"])

    async def _cooldown(self, seconds: float) -> None:
        logger.info("Tailoring queue cooldown: %ss before the next item.", seconds)
        await asyncio.sleep(seconds)

    async def _process_item(self, item: dict[str, Any]) -> None:
        """Tailor one claimed item and record the outcome on its row."""
        item_id = item["item_id"]
        try:
            # Followed by its item id: GET /resumes/improve/progress/{item_id}.
            with tracked_progress(item_id, "load_job_keywords") as progress:
                tailored_resume, bullet_selection = await self._tailor(item, progress)
        except asyncio.CancelledError:
            # Shutdown: hand the item back so the next start resumes it.
            await self._requeue(item_id)
            raise
        except Exception as error:
            logger.exception("Tailoring queue item %s failed.", item_id)
            await self._record_outcome(
                item_id, {"status": "failed", "error": failure_code(error)}
            )
            return

        await self._record_outcome(
            item_id,
            {
                "status": "completed",
                "tailored_resume_id": tailored_resume["resume_id"],
                "title": tailored_resume.get("title"),
                "error": None,
                "bullet_selection": bullet_selection,
            },
        )
        logger.info(
            "Tailoring queue item %s produced resume %s.",
            item_id,
            tailored_resume["resume_id"],
        )

    @staticmethod
    async def _create_linked_job(item: dict[str, Any]) -> str:
        """The id of a new job for the item, already written on its row.

        One transaction, so a busy database leaves neither: no job without its
        link (a retry would create it again), and no tailoring for a row that
        does not name its job (a restart could not find the resume and would
        tailor again). Retried a few times; then the item fails.
        """
        item_id = item["item_id"]
        typed = _typed_job_details(item)
        attempt = 1
        while True:
            try:
                job_id = await db.create_job_for_queue_item(item_id, typed)
                break
            except DatabaseBusyError:
                if attempt == _FINAL_WRITE_ATTEMPTS:
                    raise
                await asyncio.sleep(_FINAL_WRITE_BACKOFF_SECONDS * attempt)
                attempt += 1
        if job_id is None:
            raise LookupError(f"Queue item {item_id} no longer exists")
        return job_id

    @staticmethod
    async def _record_outcome(item_id: str, updates: dict[str, Any]) -> None:
        """Write to the item's row, riding out brief database contention.

        A final status that never lands leaves the row ``processing`` until the
        next start requeues it, so busy reservations are retried a few times.
        """
        for attempt in range(1, _FINAL_WRITE_ATTEMPTS + 1):
            try:
                await db.update_queue_item(item_id, updates)
                return
            except DatabaseBusyError:
                if attempt == _FINAL_WRITE_ATTEMPTS:
                    logger.exception(
                        "Could not write %s to queue item %s after %d attempts; "
                        "the next start recovers it.",
                        sorted(updates),
                        item_id,
                        attempt,
                    )
                    return
                await asyncio.sleep(_FINAL_WRITE_BACKOFF_SECONDS * attempt)

    async def _tailor(
        self, item: dict[str, Any], progress: Progress
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """The tailored resume, and what the length options did to it."""
        from app.services import tailoring

        job_id = item.get("job_id")
        if job_id:
            # An interrupted run may already have saved its resume; never tailor twice.
            improvement = await db.get_improvement_by_job(job_id)
            saved = (
                await db.get_resume(improvement["tailored_resume_id"])
                if improvement
                else None
            )
            if saved is not None:
                # Tailored by an interrupted run, whose summary went with it.
                return saved, None
        else:
            job_id = await self._create_linked_job(item)
        # The same per-operation deadline AIOperationRoute gives POST /improve.
        async with operation_budget(operation_timeout_seconds()):
            tailored_resume, *_, extra = await tailoring.execute_tailoring_pipeline(
                resume_id=item["resume_id"],
                job_id=job_id,
                prompt_id=item.get("prompt_id"),
                max_bullets_per_entry=item.get("max_bullets_per_entry"),
                page_fit=(
                    PageFitSettings.model_validate(item["page_fit"])
                    if item.get("page_fit")
                    else None
                ),
                max_pages=item.get("max_pages") or 1,
                progress=progress,
            )
        selection = extra.get("bullet_selection")
        return tailored_resume, selection.model_dump() if selection else None

    @staticmethod
    async def _requeue(item_id: str) -> None:
        try:
            await db.update_queue_item(item_id, {"status": "pending"})
        except Exception:
            logger.exception(
                "Could not requeue interrupted item %s; the next start recovers it.",
                item_id,
            )


_RETRY_DELAY_SECONDS = 1.0
_FINAL_WRITE_ATTEMPTS = 4
_FINAL_WRITE_BACKOFF_SECONDS = 0.25

# Global singleton instance
queue_manager = QueueManager()

# A database reset stops the worker first, so an item mid-LLM can't save into the
# cleared tables. Looked up at reset time, so a swapped `queue_manager` is used.
set_reset_guard(lambda: queue_manager.paused())
