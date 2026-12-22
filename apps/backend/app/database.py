"""SQLAlchemy data layer for Resume Matcher (SQLite, or PostgreSQL via DATABASE_URL).

This is a behavior-preserving replacement for the original TinyDB wrapper. The
``Database`` facade keeps the same method names/signatures and returns **plain
dicts** (never ORM rows), so the ~50 call sites only needed ``await`` added.

Two engines back one database:
- an **async** engine (``aiosqlite`` / ``psycopg``) for the document tables and applications;
- a **sync** engine for the encrypted ``api_keys`` table, which is read on the
  synchronous LLM hot path (``get_llm_config`` → ``resolve_api_key``).
"""

import copy
import logging
import shutil
import sqlite3
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import (
    AbstractAsyncContextManager,
    asynccontextmanager,
    contextmanager,
    nullcontext,
)
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, cast
from uuid import uuid4

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.engine import CursorResult, Result
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db_engine import (
    PG_LOCK_NAMESPACE,
    init_models_sync,
    make_async_engine,
    make_sync_engine,
)
from app.db_url import validate_schema_name
from app.models import (
    ApiKey,
    Application,
    Improvement,
    Job,
    QueueItem,
    Resume,
    TailoringPreview,
)
from app.preview import (
    PreviewBusyError,
    PreviewClaim,
    PreviewConflictError,
    PreviewValidationError,
    job_fingerprint,
    resume_fingerprint,
)

logger = logging.getLogger(__name__)

# Columns that are first-class on the jobs table; everything else the pipeline
# attaches dynamically is stored in ``metadata_json`` (see Job model).
_JOB_CORE_FIELDS = frozenset({"job_id", "content", "resume_id", "created_at"})

ProcessingFinishOutcome = Literal["committed", "stale", "missing"]
QueueDeleteOutcome = Literal["deleted", "missing", "in_progress"]
QueueRetryOutcome = Literal["requeued", "missing", "not_failed"]

# A user keeps at most this many master resumes (career tracks).
MAX_MASTER_RESUMES = 5

# A resume's formatting remembers the save order of this many recent builder sessions.
TEMPLATE_SETTINGS_SESSIONS_KEPT = 20


class DatabaseBusyError(RuntimeError):
    """A write reservation could not be obtained; retry the unchanged request."""


class MasterResumeLimitError(Exception):
    """Raised when creating a master would exceed MAX_MASTER_RESUMES."""


# lock_not_available (lock_timeout), serialization_failure, deadlock_detected.
_PG_BUSY_SQLSTATES = frozenset({"55P03", "40001", "40P01"})
_PG_WRITE_LOCK = text("SELECT pg_advisory_xact_lock(:ns, hashtext(current_schema()))")
WRITE_LOCK_TIMEOUT_MS = 5000

# What must stop while reset_database clears the document tables. The tailoring
# queue registers itself here (services/queue_worker.py); a hook, because that
# module imports this one.
_reset_guard: Callable[[], AbstractAsyncContextManager[None]] | None = None


def set_reset_guard(guard: Callable[[], AbstractAsyncContextManager[None]]) -> None:
    """Run ``guard()`` around every database reset (one guard; the last one wins)."""
    global _reset_guard
    _reset_guard = guard


@contextmanager
def _translate_write_errors() -> Iterator[None]:
    """Expose only database contention as retryable, for async and sync writers."""
    try:
        yield
    except OperationalError as error:
        code = getattr(error.orig, "sqlite_errorcode", None)
        if isinstance(code, int) and code & 0xFF in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
        ):
            raise DatabaseBusyError("Database is busy") from error
        if getattr(error.orig, "sqlstate", None) in _PG_BUSY_SQLSTATES:
            raise DatabaseBusyError("Database is busy") from error
        raise


def _write_lock_statements(postgres: bool, lock_timeout_ms: int) -> list[Any]:
    """SQL that reserves the single writer: BEGIN IMMEDIATE, or a schema-wide advisory lock."""
    if not postgres:
        return [text("BEGIN IMMEDIATE")]
    return [
        text(f"SET LOCAL lock_timeout = {int(lock_timeout_ms)}"),
        _PG_WRITE_LOCK.bindparams(ns=PG_LOCK_NAMESPACE),
    ]


class ResumeNotFoundError(ValueError):
    """Raised when a write targets a resume ID that no longer exists.

    Subclasses ``ValueError`` deliberately: every pre-existing
    ``except ValueError`` handler around resume writes keeps working unchanged,
    while callers that need to distinguish "the row is gone" from any other
    bad-argument error can catch this type instead of string-matching the
    message (the message is not an API).
    """

    def __init__(self, resume_id: str) -> None:
        self.resume_id = resume_id
        super().__init__(f"Resume not found: {resume_id}")


def _now() -> str:
    """Current UTC time as an ISO-8601 string (TinyDB-era format)."""
    return datetime.now(timezone.utc).isoformat()


def _rowcount(result: Result[Any]) -> int:
    """Rows an UPDATE or DELETE matched. AsyncSession.execute types every result
    as a Result; for these statements it is a CursorResult."""
    return cast(CursorResult[Any], result).rowcount


class Database:
    """Async SQLAlchemy facade for resume matcher data."""

    def __init__(
        self,
        db_path: Path | None = None,
        *,
        url: str | None = None,
        schema: str | None = None,
    ):
        if db_path is None and url is None and settings.database_url:
            url, schema = settings.database_url, settings.database_schema
        self.url = None if db_path is not None else url
        self.schema = validate_schema_name(schema) if self.url and schema else None
        self.db_path: Path | None = None
        if self.url is None:
            self.db_path = db_path or settings.sqlite_path
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_timeout_ms = WRITE_LOCK_TIMEOUT_MS
        self._async_engine = None
        self._async_session_factory: async_sessionmaker[AsyncSession] | None = None
        self._sync_engine = None
        self._sync_session_factory: sessionmaker[Session] | None = None
        self._initialized = False

    # -- engine / session plumbing ------------------------------------------

    def _ensure_initialized(self) -> None:
        """Create engines and tables once (idempotent).

        Tables are created via the **sync** engine so both the sync (api_keys)
        and async (docs) paths see them immediately, without needing an event
        loop. Both engines point at the same database.
        """
        if self._initialized:
            return
        target = {"url": self.url, "schema": self.schema}
        self._sync_engine = make_sync_engine(self.db_path, **target)
        self._sync_session_factory = sessionmaker(
            self._sync_engine, expire_on_commit=False
        )
        init_models_sync(self._sync_engine, self.schema)
        self._async_engine = make_async_engine(self.db_path, **target)
        self._async_session_factory = async_sessionmaker(
            self._async_engine, expire_on_commit=False
        )
        self._initialized = True

    @property
    def _session(self) -> async_sessionmaker[AsyncSession]:
        self._ensure_initialized()
        assert self._async_session_factory is not None
        return self._async_session_factory

    @property
    def backend(self) -> Literal["sqlite", "postgresql"]:
        return "postgresql" if self.url else "sqlite"

    def _write_lock(self) -> list[Any]:
        return _write_lock_statements(self.url is not None, self.lock_timeout_ms)

    @asynccontextmanager
    async def _write_session(self) -> AsyncIterator[AsyncSession]:
        """Reserve the database's single writer before reading state that a write depends on.

        The reservation (SQLite ``BEGIN IMMEDIATE``, or a PostgreSQL advisory lock
        per schema) serializes across connections and processes, unlike an
        in-memory lock. Callers commit the complete operation; closing the session
        rolls back every change if any stage raises.
        """
        with _translate_write_errors():
            async with self._session() as session:
                for statement in self._write_lock():
                    await session.execute(statement)
                yield session

    @property
    def _sync(self) -> sessionmaker[Session]:
        self._ensure_initialized()
        assert self._sync_session_factory is not None
        return self._sync_session_factory

    @contextmanager
    def _sync_write_session(self) -> Iterator[Session]:
        """Reserve a synchronous key-store writer with the same busy contract."""
        with _translate_write_errors():
            with self._sync() as session:
                for statement in self._write_lock():
                    session.execute(statement)
                yield session

    async def close(self) -> None:
        """Dispose engines and release file handles."""
        if self._async_engine is not None:
            await self._async_engine.dispose()
            self._async_engine = None
            self._async_session_factory = None
        if self._sync_engine is not None:
            self._sync_engine.dispose()
            self._sync_engine = None
            self._sync_session_factory = None
        self._initialized = False

    # -- row -> dict converters ---------------------------------------------

    @staticmethod
    def _resume_to_dict(row: Resume) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "resume_id": row.resume_id,
            "content": row.content,
            "content_type": row.content_type,
            "filename": row.filename,
            "is_master": row.is_master,
            "is_default_master": row.is_default_master,
            "parent_id": row.parent_id,
            "processed_data": row.processed_data,
            "processing_status": row.processing_status,
            "processing_error": row.processing_error,
            "cover_letter": row.cover_letter,
            "outreach_message": row.outreach_message,
            "interview_prep": row.interview_prep,
            "title": row.title,
            "template_settings": row.template_settings,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }
        # Preserve TinyDB absence semantics: omit the key entirely when None.
        if row.original_markdown is not None:
            doc["original_markdown"] = row.original_markdown
        return doc

    @staticmethod
    def _job_to_dict(row: Job) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "job_id": row.job_id,
            "content": row.content,
            "resume_id": row.resume_id,
            "created_at": row.created_at,
        }
        meta = row.metadata_json or {}
        if isinstance(meta, dict):
            doc.update(meta)  # flatten dynamic fields to top level
        return doc

    @staticmethod
    def _improvement_to_dict(row: Improvement) -> dict[str, Any]:
        return {
            "request_id": row.request_id,
            "original_resume_id": row.original_resume_id,
            "tailored_resume_id": row.tailored_resume_id,
            "job_id": row.job_id,
            "improvements": row.improvements,
            "ats_score": row.ats_score,
            "forced_keywords": list(row.forced_keywords or []),
            "created_at": row.created_at,
        }

    @staticmethod
    def _application_to_dict(row: Application) -> dict[str, Any]:
        return {
            "application_id": row.application_id,
            "job_id": row.job_id,
            "resume_id": row.resume_id,
            "master_resume_id": row.master_resume_id,
            "status": row.status,
            "company": row.company,
            "role": row.role,
            "applied_at": row.applied_at,
            "notes": row.notes,
            "position": row.position,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    @staticmethod
    def _queue_item_to_dict(row: QueueItem) -> dict[str, Any]:
        return {
            "item_id": row.item_id,
            "resume_id": row.resume_id,
            "job_description": row.job_description,
            "role": row.role,
            "company": row.company,
            "user_details": None
            if row.user_details is None
            else list(row.user_details),
            "job_req_id": row.job_req_id,
            "status": row.status,
            "job_id": row.job_id,
            "tailored_resume_id": row.tailored_resume_id,
            "title": row.title,
            "error": row.error,
            "rate_limit_seconds": row.rate_limit_seconds,
            "prompt_id": row.prompt_id,
            "max_bullets_per_entry": row.max_bullets_per_entry,
            "page_fit": copy.deepcopy(row.page_fit),
            "max_pages": row.max_pages,
            "bullet_selection": copy.deepcopy(row.bullet_selection),
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    # -- Resume operations --------------------------------------------------

    async def create_resume(
        self,
        content: str,
        content_type: str = "md",
        filename: str | None = None,
        is_master: bool = False,
        parent_id: str | None = None,
        processed_data: dict[str, Any] | None = None,
        processing_status: str = "pending",
        cover_letter: str | None = None,
        outreach_message: str | None = None,
        title: str | None = None,
        original_markdown: str | None = None,
        interview_prep: str | None = None,
        is_default_master: bool = False,
        template_settings: dict[str, Any] | None = None,
        photo: str | None = None,
    ) -> dict[str, Any]:
        """Create a new resume entry.

        processing_status: "pending", "processing", "ready", "failed"
        """
        row = self._new_resume(
            content=content,
            content_type=content_type,
            filename=filename,
            is_master=is_master,
            is_default_master=is_default_master,
            parent_id=parent_id,
            processed_data=processed_data,
            processing_status=processing_status,
            cover_letter=cover_letter,
            outreach_message=outreach_message,
            interview_prep=interview_prep,
            title=title,
            original_markdown=original_markdown,
            template_settings=template_settings,
            photo=photo,
        )
        async with self._write_session() as session:
            session.add(row)
            await session.commit()
        return self._resume_to_dict(row)

    @staticmethod
    def _new_resume(**values: Any) -> Resume:
        """Construct a resume row for standalone or compound transactions."""
        now = _now()
        return Resume(resume_id=str(uuid4()), created_at=now, updated_at=now, **values)

    async def create_resume_atomic_master(
        self,
        content: str,
        content_type: str = "md",
        filename: str | None = None,
        processed_data: dict[str, Any] | None = None,
        processing_status: str = "pending",
        cover_letter: str | None = None,
        outreach_message: str | None = None,
        original_markdown: str | None = None,
        title: str | None = None,
        interview_prep: str | None = None,
        template_settings: dict[str, Any] | None = None,
        photo: str | None = None,
        *,
        take_over_stuck_default: bool = True,
        replay_if: Callable[[dict[str, Any]], bool] | None = None,
    ) -> dict[str, Any]:
        """Create a new master track in one transaction.

        The first master becomes the default. A default stuck in failed/processing
        hands the default to the new upload (it stays a master) unless
        take_over_stuck_default is False, in which case the new row is default only
        when no default exists at all. Raises MasterResumeLimitError when
        MAX_MASTER_RESUMES masters already exist. When ``replay_if`` accepts an
        existing master (oldest first), that master is returned and nothing is
        written; the check runs inside the write transaction, so concurrent
        identical requests cannot both insert.
        """
        async with self._write_session() as session:
            masters = (
                (
                    await session.execute(
                        select(Resume)
                        .where(Resume.is_master.is_(True))
                        .order_by(Resume.created_at)
                    )
                )
                .scalars()
                .all()
            )
            if replay_if is not None:
                for master in masters:
                    existing = self._resume_to_dict(master)
                    if replay_if(existing):
                        return existing
            if len(masters) >= MAX_MASTER_RESUMES:
                raise MasterResumeLimitError(
                    f"Master resume limit reached ({MAX_MASTER_RESUMES})"
                )
            current_default = next((m for m in masters if m.is_default_master), None)
            is_default = current_default is None
            if (
                take_over_stuck_default
                and current_default is not None
                and current_default.processing_status in ("failed", "processing")
            ):
                current_default.is_default_master = False
                # Release the partial unique-index slot within this transaction.
                # An insertion failure still rolls this demotion back.
                await session.flush()
                is_default = True
            row = self._new_resume(
                content=content,
                content_type=content_type,
                filename=filename,
                is_master=True,
                is_default_master=is_default,
                processed_data=processed_data,
                processing_status=processing_status,
                cover_letter=cover_letter,
                outreach_message=outreach_message,
                interview_prep=interview_prep,
                title=title,
                original_markdown=original_markdown,
                template_settings=template_settings,
                photo=photo,
            )
            session.add(row)
            await session.commit()
            return self._resume_to_dict(row)

    async def get_resume(self, resume_id: str) -> dict[str, Any] | None:
        """Get resume by ID."""
        async with self._session() as session:
            row = await session.get(Resume, resume_id)
            return self._resume_to_dict(row) if row else None

    async def get_master_resume(self) -> dict[str, Any] | None:
        """Get the default master resume (earliest master as a fallback)."""
        async with self._session() as session:
            result = await session.execute(
                select(Resume)
                .where(Resume.is_master.is_(True))
                .order_by(Resume.is_default_master.desc(), Resume.created_at)
            )
            row = result.scalars().first()
            return self._resume_to_dict(row) if row else None

    async def list_master_resumes(self) -> list[dict[str, Any]]:
        """List every master track, oldest first."""
        async with self._session() as session:
            result = await session.execute(
                select(Resume)
                .where(Resume.is_master.is_(True))
                .order_by(Resume.created_at)
            )
            return [self._resume_to_dict(row) for row in result.scalars().all()]

    async def update_resume(
        self, resume_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        """Update resume by ID.

        Raises:
            ResumeNotFoundError: If resume not found. It subclasses
                ``ValueError``, so existing ``except ValueError`` callers are
                unaffected.
        """
        async with self._write_session() as session:
            row = await session.get(Resume, resume_id)
            if row is None:
                raise ResumeNotFoundError(resume_id)
            for key, value in updates.items():
                # The mapper, not hasattr: reading a deferred column (photo) to
                # test for it would lazy-load it, which an async session can't.
                if key in Resume.__mapper__.attrs:
                    setattr(row, key, value)
                else:
                    logger.warning("Ignoring unknown resume field on update: %s", key)
            row.updated_at = _now()
            await session.commit()
            return self._resume_to_dict(row)

    async def get_resume_photo(self, resume_id: str) -> str | None:
        """The resume's photo data URL, or None when it has none.

        Raises:
            ResumeNotFoundError: If the resume doesn't exist.
        """
        async with self._session() as session:
            result = await session.execute(
                select(Resume.resume_id, Resume.photo).where(
                    Resume.resume_id == resume_id
                )
            )
            row = result.first()
            if row is None:
                raise ResumeNotFoundError(resume_id)
            return row.photo

    async def set_resume_photo(self, resume_id: str, photo: str | None) -> None:
        """Store (or with None, remove) the resume's photo.

        Raises:
            ResumeNotFoundError: If the resume doesn't exist.
        """
        async with self._write_session() as session:
            row = await session.get(Resume, resume_id)
            if row is None:
                raise ResumeNotFoundError(resume_id)
            row.photo = photo
            row.updated_at = _now()
            await session.commit()

    @staticmethod
    async def _source_photo(session: AsyncSession, source_id: str) -> str | None:
        """The photo a resume made from ``source_id`` starts with: the source's."""
        result = await session.execute(
            select(Resume.photo).where(Resume.resume_id == source_id)
        )
        return result.scalar_one_or_none()

    async def save_template_settings(
        self, resume_id: str, settings: dict[str, Any]
    ) -> dict[str, Any]:
        """Store a resume's formatting unless its session already stored a newer save.

        The stored JSON keeps the highest revision accepted from each recent
        session under ``seen`` (API responses drop it), so saves from other
        sessions in between cannot make a session's older request valid again.
        Returns the stored settings. The read and the write share one write
        reservation, so two concurrent saves cannot both pass the check.

        Raises:
            ResumeNotFoundError: If resume not found.
        """
        async with self._write_session() as session:
            row = await session.get(Resume, resume_id)
            if row is None:
                raise ResumeNotFoundError(resume_id)
            stored = row.template_settings or {}
            seen: dict[str, int] = dict(stored.get("seen") or {})
            saver = settings.get("session")
            revision = settings.get("revision", 0)
            if saver:
                if revision < seen.get(saver, -1):
                    return stored
                seen.pop(saver, None)
                seen[saver] = revision
                seen = dict(list(seen.items())[-TEMPLATE_SETTINGS_SESSIONS_KEPT:])
            saved = {**settings, "seen": seen}
            row.template_settings = saved
            row.updated_at = _now()
            await session.commit()
            return saved

    async def claim_resume_processing(
        self,
        resume_id: str,
        *,
        allow_ready_at: str | None = None,
    ) -> str | None:
        """Rotate processing ownership and return its opaque operation token.

        Failed and processing rows are retryable. A legacy ready row is only
        claimable when the caller observed the same version and found its
        structured content empty. ``None`` means a concurrent completion made
        the row ineligible; a missing row raises ``ResumeNotFoundError``.
        """
        token = str(uuid4())
        eligible = Resume.processing_status.in_(("failed", "processing"))
        if allow_ready_at is not None:
            eligible = or_(
                eligible,
                and_(
                    Resume.processing_status == "ready",
                    Resume.updated_at == allow_ready_at,
                ),
            )

        async with self._write_session() as session:
            result = await session.execute(
                update(Resume)
                .where(Resume.resume_id == resume_id, eligible)
                .values(
                    processing_status="processing",
                    processing_token=token,
                    updated_at=_now(),
                )
            )
            if _rowcount(result) == 1:
                await session.commit()
                return token

            exists = await session.scalar(
                select(Resume.resume_id).where(Resume.resume_id == resume_id)
            )
            if exists is None:
                raise ResumeNotFoundError(resume_id)
            return None

    async def finish_resume_processing(
        self,
        resume_id: str,
        token: str | None,
        *,
        processing_status: Literal["ready", "failed"],
        processed_data: dict[str, Any] | None = None,
        processing_error: str | None = None,
    ) -> ProcessingFinishOutcome:
        """Finish an owned attempt, or retire an unclaimed row with ``None``.

        ``processing_error`` says why a failed attempt failed; a ready one clears it.
        """
        if token is None and processing_status != "failed":
            raise ValueError("Ready processing requires an ownership token")
        values: dict[str, Any] = {
            "processing_status": processing_status,
            "processing_token": None,
            "processing_error": processing_error
            if processing_status == "failed"
            else None,
            "updated_at": _now(),
        }
        values["processed_data"] = (
            processed_data if processing_status == "ready" else None
        )

        async with self._write_session() as session:
            result = await session.execute(
                update(Resume)
                .where(
                    Resume.resume_id == resume_id,
                    Resume.processing_token == token,
                    Resume.processing_status == "processing",
                )
                .values(**values)
            )
            if _rowcount(result) == 1:
                await session.commit()
                return "committed"

            exists = await session.scalar(
                select(Resume.resume_id).where(Resume.resume_id == resume_id)
            )
            return "stale" if exists is not None else "missing"

    async def delete_resume(self, resume_id: str) -> bool:
        """Delete resume by ID."""
        async with self._write_session() as session:
            row = await session.get(Resume, resume_id)
            if row is None:
                return False
            # Keep a content-free consumed marker for deleted results so retries
            # cannot recreate them, while removing their cached personal data.
            previews = await session.execute(
                select(TailoringPreview).where(
                    TailoringPreview.result_resume_id == resume_id,
                )
            )
            for preview in previews.scalars():
                preview.response_data = None
                preview.source_data = None
            await session.execute(
                delete(TailoringPreview).where(TailoringPreview.source_id == resume_id)
            )
            # A tailored resume's improvement row (AI change log, ATS score) is
            # reachable only through that resume, so it goes with it. Rows where this
            # resume is only the original stay: the tailored result outlives its master.
            await session.execute(
                delete(Improvement).where(Improvement.tailored_resume_id == resume_id)
            )
            was_default = row.is_default_master
            await session.delete(row)
            if was_default:
                await session.flush()
                successor = (
                    await session.execute(
                        select(Resume)
                        .where(Resume.is_master.is_(True))
                        .order_by(Resume.created_at)
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if successor is not None:
                    successor.is_default_master = True
            await session.commit()
            return True

    async def list_resumes(self) -> list[dict[str, Any]]:
        """List all resumes as summaries, without content or generated documents.

        The dashboard lists every resume on each load, and those columns grow
        with every tailored resume. Use ``get_resume`` for a full row.
        """
        async with self._session() as session:
            result = await session.execute(
                select(
                    Resume.resume_id,
                    Resume.filename,
                    Resume.is_master,
                    Resume.is_default_master,
                    Resume.parent_id,
                    Resume.processing_status,
                    Resume.title,
                    Resume.template_settings,
                    Resume.created_at,
                    Resume.updated_at,
                ).order_by(Resume.created_at)
            )
            return [dict(row._mapping) for row in result]

    async def set_default_master_resume(self, resume_id: str) -> bool:
        """Make an existing master the default; False if missing or not a master."""
        async with self._write_session() as session:
            target = await session.get(Resume, resume_id)
            if target is None or not target.is_master:
                logger.warning(
                    "Cannot set default master: %s is not a master", resume_id
                )
                return False
            current = await session.execute(
                select(Resume).where(Resume.is_default_master.is_(True))
            )
            for row in current.scalars().all():
                if row.resume_id != resume_id:
                    row.is_default_master = False
            # Flush the demotion before promoting to satisfy the unique index.
            await session.flush()
            target.is_default_master = True
            await session.commit()
            return True

    # -- Job operations -----------------------------------------------------

    async def create_job(
        self,
        content: str,
        resume_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create one job description; ``metadata`` is stored with it in one transaction."""
        row = Job(
            job_id=str(uuid4()),
            content=content,
            resume_id=resume_id,
            created_at=_now(),
            metadata_json=copy.deepcopy(metadata) if metadata else {},
        )
        async with self._write_session() as session:
            session.add(row)
            await session.commit()
        return self._job_to_dict(row)

    async def create_jobs(
        self, contents: list[str], resume_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Persist a validated job-description batch atomically, in input order."""
        rows = [
            Job(
                job_id=str(uuid4()),
                content=content,
                resume_id=resume_id,
                created_at=_now(),
                metadata_json={},
            )
            for content in contents
        ]
        async with self._write_session() as session:
            session.add_all(rows)
            await session.commit()
        return [self._job_to_dict(row) for row in rows]

    async def get_job(self, job_id: str) -> dict[str, Any] | None:
        """Get job by ID (dynamic fields flattened to top level)."""
        async with self._session() as session:
            row = await session.get(Job, job_id)
            return self._job_to_dict(row) if row else None

    async def update_job(
        self, job_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update a job by ID.

        Core columns are set directly; every other key is merged into
        ``metadata_json`` so dynamic pipeline fields (``preview_hash``,
        ``job_keywords``, ``company``/``role``, …) round-trip through
        ``get_job`` as top-level keys.
        """
        async with self._write_session() as session:
            row = await session.get(Job, job_id)
            if row is None:
                return None
            meta = dict(row.metadata_json or {})
            for key, value in updates.items():
                if key in _JOB_CORE_FIELDS:
                    setattr(row, key, value)
                else:
                    meta[key] = value
            # Reassign so SQLAlchemy detects the JSON mutation.
            row.metadata_json = meta
            await session.commit()
            return self._job_to_dict(row)

    # -- Preview and confirmation operations --------------------------------

    @staticmethod
    async def _validate_preview_inputs(
        session: AsyncSession,
        preview: TailoringPreview,
    ) -> None:
        source = await session.get(Resume, preview.source_id)
        job = await session.get(Job, preview.job_id)
        if (
            source is None
            or job is None
            or resume_fingerprint(
                source.content, source.processed_data, source.original_markdown
            )
            != preview.source_hash
            or job_fingerprint(job.content) != preview.job_hash
        ):
            raise PreviewConflictError(
                "Resume or job description changed. Please retry preview."
            )

    async def register_preview(
        self,
        *,
        source_id: str,
        job_id: str,
        payload_hash: str,
        source_hash: str,
        job_hash: str,
        prompt_id: str,
        ttl_seconds: int,
        improvements: list[dict[str, Any]] | None = None,
        source_data: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        """Register the exact input/output snapshot before acknowledging preview."""
        now = _now()
        row = TailoringPreview(
            preview_id=str(uuid4()),
            improvements=copy.deepcopy(improvements or []),
            source_data=copy.deepcopy(source_data),
            source_id=source_id,
            job_id=job_id,
            payload_hash=payload_hash,
            source_hash=source_hash,
            job_hash=job_hash,
            created_at=now,
            expires_at=(
                datetime.fromisoformat(now) + timedelta(seconds=ttl_seconds)
            ).isoformat(),
        )
        async with self._write_session() as session:
            await self._validate_preview_inputs(session, row)
            await session.execute(
                delete(TailoringPreview).where(
                    TailoringPreview.expires_at <= now,
                    TailoringPreview.result_resume_id.is_(None),
                    or_(
                        TailoringPreview.claim_token.is_(None),
                        TailoringPreview.claim_expires_at <= now,
                    ),
                )
            )
            job = await session.get(Job, job_id)
            assert job is not None  # Validated in the same reserved transaction.
            metadata = dict(job.metadata_json or {})
            hashes = metadata.get("preview_hashes")
            hashes = dict(hashes) if isinstance(hashes, dict) else {}
            hashes[prompt_id] = payload_hash
            metadata.update(
                preview_hash=payload_hash,
                preview_prompt_id=prompt_id,
                preview_hashes=hashes,
            )
            job.metadata_json = metadata
            session.add(row)
            await session.commit()
        return {"preview_id": row.preview_id, "expires_at": row.expires_at}

    async def get_preview(self, preview_id: str) -> dict[str, Any] | None:
        """Read a registered preview without claiming it."""
        async with self._session() as session:
            row = await session.get(TailoringPreview, preview_id)
            if row is None:
                return None
            return {
                "preview_id": row.preview_id,
                "source_id": row.source_id,
                "job_id": row.job_id,
                "payload_hash": row.payload_hash,
                "source_hash": row.source_hash,
                "job_hash": row.job_hash,
                "expires_at": row.expires_at,
                "improvements": copy.deepcopy(row.improvements or []),
                "source_data": copy.deepcopy(row.source_data),
                "result_resume_id": row.result_resume_id,
            }

    async def claim_preview(
        self,
        *,
        preview_id: str | None,
        source_id: str,
        job_id: str,
        payload_hash: str,
        lease_seconds: int,
    ) -> PreviewClaim:
        """Claim once across workers; committed retries bypass generation."""
        async with self._write_session() as session:
            if preview_id:
                row = await session.get(TailoringPreview, preview_id)
            else:
                # Compatibility for clients that omit the new operation ID.
                row = (
                    await session.execute(
                        select(TailoringPreview)
                        .where(
                            TailoringPreview.source_id == source_id,
                            TailoringPreview.job_id == job_id,
                            TailoringPreview.payload_hash == payload_hash,
                            or_(
                                TailoringPreview.result_resume_id.is_not(None),
                                TailoringPreview.expires_at > _now(),
                            ),
                        )
                        .order_by(
                            TailoringPreview.result_resume_id.is_not(None).desc(),
                            TailoringPreview.created_at.desc(),
                        )
                        .limit(1)
                    )
                ).scalar_one_or_none()
            if row is None:
                raise PreviewValidationError(
                    "Preview required before confirmation. Please retry preview."
                )
            if row.source_id != source_id or row.job_id != job_id:
                raise PreviewConflictError(
                    "Preview belongs to different inputs. Please retry preview."
                )
            if row.payload_hash != payload_hash:
                raise PreviewValidationError(
                    "Invalid improved resume data. Please retry preview."
                )
            if row.result_resume_id is not None:
                if (
                    row.response_data is None
                    or await session.get(Resume, row.result_resume_id) is None
                ):
                    raise PreviewConflictError(
                        "Confirmed resume was deleted. Please retry preview."
                    )
                return PreviewClaim(
                    row.preview_id, response=copy.deepcopy(row.response_data)
                )
            now = _now()
            if row.expires_at <= now:
                raise PreviewConflictError("Preview expired. Please retry preview.")
            await self._validate_preview_inputs(session, row)
            if row.claim_token and row.claim_expires_at and row.claim_expires_at > now:
                raise PreviewBusyError(
                    "Confirmation is already in progress. Please retry shortly."
                )
            row.claim_token = str(uuid4())
            row.claim_expires_at = (
                datetime.fromisoformat(now) + timedelta(seconds=lease_seconds)
            ).isoformat()
            await session.commit()
            return PreviewClaim(
                row.preview_id,
                token=row.claim_token,
                improvements=copy.deepcopy(row.improvements or []),
                source_data=copy.deepcopy(row.source_data),
            )

    async def release_preview_claim(self, claim: PreviewClaim) -> None:
        """Release only this request's uncommitted claim, including on cancellation."""
        if not claim.token:
            return
        async with self._write_session() as session:
            row = await session.get(TailoringPreview, claim.preview_id)
            if row is not None and claim.token and row.claim_token == claim.token:
                row.claim_token = None
                row.claim_expires_at = None
                await session.commit()

    async def complete_preview(
        self,
        *,
        claim: PreviewClaim,
        resume_fields: dict[str, Any],
        response_data: dict[str, Any],
        improvements: list[dict[str, Any]],
        ats_score: dict[str, Any] | None = None,
        forced_keywords: list[str] | None = None,
    ) -> dict[str, Any]:
        """Commit resume, required relation and replay snapshot atomically."""
        async with self._write_session() as session:
            preview = await session.get(TailoringPreview, claim.preview_id)
            now = _now()
            if (
                preview is None
                or not claim.token
                or preview.claim_token != claim.token
                or not preview.claim_expires_at
                or preview.claim_expires_at <= now
            ):
                raise PreviewConflictError(
                    "Confirmation ownership expired. Please retry preview."
                )
            await self._validate_preview_inputs(session, preview)
            row = self._new_resume(**resume_fields)
            row.photo = await self._source_photo(session, preview.source_id)
            result = copy.deepcopy(response_data)
            result.update(
                resume_id=row.resume_id,
                preview_id=preview.preview_id,
                preview_expires_at=preview.expires_at,
            )
            session.add(row)
            await session.flush()
            session.add(
                Improvement(
                    request_id=result["request_id"],
                    original_resume_id=preview.source_id,
                    tailored_resume_id=row.resume_id,
                    job_id=preview.job_id,
                    improvements=improvements,
                    ats_score=copy.deepcopy(ats_score),
                    forced_keywords=list(forced_keywords or []) or None,
                    created_at=now,
                )
            )
            preview.response_data = result
            # Replays read response_data only; drop the condensed master copy (personal data).
            preview.source_data = None
            preview.result_resume_id = row.resume_id
            preview.claim_token = None
            preview.claim_expires_at = None
            await session.commit()
            return result

    # -- Improvement operations ---------------------------------------------

    async def create_tailored_resume(
        self,
        *,
        request_id: str,
        original_resume_id: str,
        job_id: str,
        resume_fields: dict[str, Any],
        improvements: list[dict[str, Any]],
        ats_score: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Commit a direct tailoring result and its required relation together."""
        row = self._new_resume(**resume_fields)
        async with self._write_session() as session:
            if "photo" not in resume_fields:
                row.photo = await self._source_photo(session, original_resume_id)
            session.add(row)
            await session.flush()
            session.add(
                Improvement(
                    request_id=request_id,
                    original_resume_id=original_resume_id,
                    tailored_resume_id=row.resume_id,
                    job_id=job_id,
                    improvements=copy.deepcopy(improvements),
                    ats_score=copy.deepcopy(ats_score),
                    created_at=_now(),
                )
            )
            await session.commit()
        return self._resume_to_dict(row)

    async def create_improvement(
        self,
        original_resume_id: str,
        tailored_resume_id: str,
        job_id: str,
        improvements: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Create an improvement result entry."""
        request_id = str(uuid4())
        now = _now()
        async with self._write_session() as session:
            session.add(
                Improvement(
                    request_id=request_id,
                    original_resume_id=original_resume_id,
                    tailored_resume_id=tailored_resume_id,
                    job_id=job_id,
                    improvements=improvements,
                    created_at=now,
                )
            )
            await session.commit()
        return {
            "request_id": request_id,
            "original_resume_id": original_resume_id,
            "tailored_resume_id": tailored_resume_id,
            "job_id": job_id,
            "improvements": improvements,
            "created_at": now,
        }

    async def add_resume_skills(self, resume_id: str, skills: list[str]) -> list[str]:
        """Append skills a resume lacks, reading and writing in one transaction.

        Concurrent confirmations and editor saves cannot overwrite each other's
        additions. Returns the skills actually added.
        """
        async with self._write_session() as session:
            row = await session.get(Resume, resume_id)
            if row is None:
                raise ResumeNotFoundError(resume_id)
            data = copy.deepcopy(row.processed_data or {})
            if not data:
                return []
            additional = data.get("additional")
            if not isinstance(additional, dict):
                additional = {}
                data["additional"] = additional
            current = additional.get("technicalSkills")
            current = (
                [s for s in current if isinstance(s, str)]
                if isinstance(current, list)
                else []
            )
            known = {s.casefold() for s in current}
            added = [s for s in dict.fromkeys(skills) if s.casefold() not in known]
            if not added:
                return []
            additional["technicalSkills"] = current + added
            row.processed_data = data
            row.updated_at = _now()
            await session.commit()
            return added

    async def get_improvement_by_job(self, job_id: str) -> dict[str, Any] | None:
        """Get the latest improvement record tailored against a job, if any."""
        async with self._session() as session:
            result = await session.execute(
                select(Improvement)
                .where(Improvement.job_id == job_id)
                .order_by(Improvement.created_at.desc())
                .limit(1)
            )
            row = result.scalars().first()
            return self._improvement_to_dict(row) if row else None

    async def get_improvement_by_tailored_resume(
        self, tailored_resume_id: str
    ) -> dict[str, Any] | None:
        """Get improvement record by tailored resume ID."""
        async with self._session() as session:
            result = await session.execute(
                select(Improvement).where(
                    Improvement.tailored_resume_id == tailored_resume_id
                )
            )
            row = result.scalars().first()
            return self._improvement_to_dict(row) if row else None

    async def set_ats_score(
        self, tailored_resume_id: str, ats_score: dict[str, Any]
    ) -> bool:
        """Store the last calculated ATS score on a tailored resume's job link.

        Returns False when the resume has no improvement (job) link.
        """
        async with self._write_session() as session:
            result = await session.execute(
                select(Improvement).where(
                    Improvement.tailored_resume_id == tailored_resume_id
                )
            )
            row = result.scalars().first()
            if row is None:
                return False
            row.ats_score = copy.deepcopy(ats_score)
            await session.commit()
            return True

    # -- Application (tracker) operations -----------------------------------

    async def _next_position(self, session: AsyncSession, status: str) -> int:
        result = await session.execute(
            select(func.count())
            .select_from(Application)
            .where(Application.status == status)
        )
        return int(result.scalar() or 0)

    async def _renumber(self, session: AsyncSession, status: str) -> None:
        """Renumber a column's positions to a contiguous 0..n-1 sequence."""
        result = await session.execute(
            select(Application)
            .where(Application.status == status)
            .order_by(Application.position, Application.created_at)
        )
        for index, row in enumerate(result.scalars().all()):
            if row.position != index:
                row.position = index

    async def _insert_application(
        self,
        session: AsyncSession,
        *,
        job_id: str,
        resume_id: str,
        master_resume_id: str | None = None,
        status: str = "applied",
        company: str | None = None,
        role: str | None = None,
        applied_at: str | None = None,
        notes: str | None = None,
    ) -> Application:
        """Stage one card with shared date and ordering rules, without committing."""
        now = _now()
        if applied_at is None and status != "saved":
            applied_at = now
        position = await self._next_position(session, status)
        row = Application(
            application_id=str(uuid4()),
            job_id=job_id,
            resume_id=resume_id,
            master_resume_id=master_resume_id,
            status=status,
            company=company,
            role=role,
            applied_at=applied_at,
            notes=notes,
            position=position,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        return row

    async def create_manual_application(
        self,
        *,
        content: str,
        resume_id: str,
        status: str = "applied",
        company: str | None = None,
        role: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Commit a pasted job and its tracker card together, or roll back both."""
        async with self._write_session() as session:
            job = Job(
                job_id=str(uuid4()),
                content=content,
                resume_id=resume_id,
                created_at=_now(),
                metadata_json=(
                    {"company": company, "role": role} if company or role else {}
                ),
            )
            session.add(job)
            await session.flush()
            row = await self._insert_application(
                session,
                job_id=job.job_id,
                resume_id=resume_id,
                status=status,
                company=company,
                role=role,
                notes=notes,
            )
            await session.commit()
            return self._application_to_dict(row)

    async def create_application(
        self,
        job_id: str,
        resume_id: str,
        master_resume_id: str | None = None,
        status: str = "applied",
        company: str | None = None,
        role: str | None = None,
        applied_at: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Create a tracker card, deduped on (job_id, resume_id).

        If a card for the same job+resume already exists it is returned as-is
        (survives double-submit / retried confirms).
        """
        # A replay needs only a read. Recheck under the reservation before an
        # insert so concurrent new cards still share the position allocation.
        async with self._session() as session:
            found = await session.scalar(
                select(Application).where(
                    Application.job_id == job_id, Application.resume_id == resume_id
                )
            )
            if found is not None:
                return self._application_to_dict(found)
        async with self._write_session() as session:
            existing = await session.execute(
                select(Application).where(
                    Application.job_id == job_id, Application.resume_id == resume_id
                )
            )
            found = existing.scalars().first()
            if found is not None:
                return self._application_to_dict(found)

            row = await self._insert_application(
                session,
                job_id=job_id,
                resume_id=resume_id,
                master_resume_id=master_resume_id,
                status=status,
                company=company,
                role=role,
                applied_at=applied_at,
                notes=notes,
            )
            try:
                await session.commit()
            except IntegrityError:
                # A concurrent create won the (job_id, resume_id) unique
                # constraint — return the existing card instead of duplicating.
                await session.rollback()
                dup = await session.execute(
                    select(Application).where(
                        Application.job_id == job_id,
                        Application.resume_id == resume_id,
                    )
                )
                found = dup.scalars().first()
                if found is not None:
                    logger.debug(
                        "Deduped concurrent application create for job=%s resume=%s",
                        job_id,
                        resume_id,
                    )
                    return self._application_to_dict(found)
                raise
            return self._application_to_dict(row)

    async def list_applications(
        self, status: str | None = None
    ) -> list[dict[str, Any]]:
        """List applications ordered by (status, position)."""
        async with self._session() as session:
            stmt = select(Application)
            if status is not None:
                stmt = stmt.where(Application.status == status)
            stmt = stmt.order_by(Application.status, Application.position)
            result = await session.execute(stmt)
            return [self._application_to_dict(row) for row in result.scalars().all()]

    async def get_application(self, application_id: str) -> dict[str, Any] | None:
        """Get an application by ID."""
        async with self._session() as session:
            row = await session.get(Application, application_id)
            return self._application_to_dict(row) if row else None

    async def update_application(
        self, application_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update an application; renumber columns when status/position change.

        ``position`` is interpreted as the desired index within the (possibly
        new) ``status`` column; siblings are renumbered server-side so the
        column stays a contiguous 0..n-1 sequence.
        """
        async with self._write_session() as session:
            row = await session.get(Application, application_id)
            if row is None:
                return None

            old_status = row.status
            new_status = updates.get("status", old_status)
            target_position = updates.get("position", None)

            for key in ("company", "role", "applied_at", "notes"):
                if key in updates:
                    setattr(row, key, updates[key])

            if (
                old_status == "saved"
                and new_status != "saved"
                and row.applied_at is None
                and "applied_at" not in updates
            ):
                row.applied_at = _now()

            moved = "status" in updates or "position" in updates
            if moved:
                row.status = new_status
                # Park it out of the way, renumber both columns, then reinsert.
                row.position = 10_000_000
                await session.flush()
                if old_status != new_status:
                    await self._renumber(session, old_status)
                # Renumber the target column excluding this row, then splice in.
                siblings = await session.execute(
                    select(Application)
                    .where(
                        Application.status == new_status,
                        Application.application_id != application_id,
                    )
                    .order_by(Application.position, Application.created_at)
                )
                ordered = list(siblings.scalars().all())
                if target_position is None or target_position > len(ordered):
                    target_position = len(ordered)
                if target_position < 0:
                    target_position = 0
                ordered.insert(target_position, row)
                for index, item in enumerate(ordered):
                    item.position = index

            row.updated_at = _now()
            await session.commit()
            return self._application_to_dict(row)

    async def bulk_update_applications(
        self, application_ids: list[str], status: str
    ) -> int:
        """Move many applications to the end of ``status``. Returns count moved."""
        moved = 0
        async with self._write_session() as session:
            affected_old: set[str] = set()
            for application_id in application_ids:
                row = await session.get(Application, application_id)
                if row is None:
                    continue
                affected_old.add(row.status)
                if (
                    row.status == "saved"
                    and status != "saved"
                    and row.applied_at is None
                ):
                    row.applied_at = _now()
                row.status = status
                row.position = 20_000_000 + moved  # provisional, renumbered below
                row.updated_at = _now()
                moved += 1
            await session.flush()
            for old_status in affected_old - {status}:
                await self._renumber(session, old_status)
            await self._renumber(session, status)
            await session.commit()
        return moved

    async def delete_application(self, application_id: str) -> bool:
        """Delete an application; renumber its column."""
        async with self._write_session() as session:
            row = await session.get(Application, application_id)
            if row is None:
                return False
            status = row.status
            await session.delete(row)
            await session.flush()
            await self._renumber(session, status)
            await session.commit()
            return True

    async def bulk_delete_applications(self, application_ids: list[str]) -> int:
        """Delete many applications; renumber affected columns. Returns count."""
        deleted = 0
        async with self._write_session() as session:
            affected: set[str] = set()
            for application_id in application_ids:
                row = await session.get(Application, application_id)
                if row is None:
                    continue
                affected.add(row.status)
                await session.delete(row)
                deleted += 1
            await session.flush()
            for status in affected:
                await self._renumber(session, status)
            await session.commit()
        return deleted

    # -- Encrypted API key store (sync; read on the LLM hot path) -----------

    def get_api_key_ciphertexts(self) -> dict[str, str]:
        """Return ``{provider: ciphertext}`` for all stored keys (sync)."""
        with self._sync() as session:
            rows = session.execute(select(ApiKey)).scalars().all()
            return {row.provider: row.ciphertext for row in rows}

    def set_api_key_ciphertext(self, provider: str, ciphertext: str) -> None:
        """Upsert one provider's ciphertext (sync)."""
        with self._sync_write_session() as session:
            row = session.get(ApiKey, provider)
            if row is None:
                session.add(
                    ApiKey(provider=provider, ciphertext=ciphertext, updated_at=_now())
                )
            else:
                row.ciphertext = ciphertext
                row.updated_at = _now()
            session.commit()

    def delete_api_key(self, provider: str) -> None:
        """Delete one provider's key (sync)."""
        with self._sync_write_session() as session:
            row = session.get(ApiKey, provider)
            if row is not None:
                session.delete(row)
                session.commit()

    def clear_api_keys(self) -> None:
        """Delete all stored keys (sync)."""
        with self._sync_write_session() as session:
            session.execute(delete(ApiKey))
            session.commit()

    def replace_api_keys(self, ciphertexts: dict[str, str]) -> None:
        """Atomically replace the whole key store (clear + insert in one txn).

        A single transaction means a failure mid-write can't leave the store
        half-cleared and wipe a user's previously saved keys.
        """
        with self._sync_write_session() as session:
            session.execute(delete(ApiKey))
            now = _now()
            for provider, ciphertext in ciphertexts.items():
                if ciphertext:
                    session.add(
                        ApiKey(provider=provider, ciphertext=ciphertext, updated_at=now)
                    )
            session.commit()

    # -- Stats / maintenance ------------------------------------------------

    async def get_stats(self) -> dict[str, Any]:
        """Get database statistics."""
        async with self._session() as session:
            resumes = await session.scalar(select(func.count()).select_from(Resume))
            jobs = await session.scalar(select(func.count()).select_from(Job))
            improvements = await session.scalar(
                select(func.count()).select_from(Improvement)
            )
            master = await session.execute(
                select(Resume.resume_id).where(Resume.is_master.is_(True)).limit(1)
            )
            return {
                "backend": self.backend,
                "total_resumes": int(resumes or 0),
                "total_jobs": int(jobs or 0),
                "total_improvements": int(improvements or 0),
                "has_master_resume": master.first() is not None,
            }

    async def reset_database(self) -> None:
        """Reset by truncating user-document tables and clearing uploads.

        Clears resumes/jobs/improvements, preview replay data, and tracker applications (leaving
        orphaned cards after a full data reset would be a bug). Encrypted
        ``api_keys`` are preserved — matching the pre-existing behavior where a
        reset never wiped the user's stored credentials.

        The tailoring worker is stopped while the tables are cleared, so an item
        that is mid-LLM cannot save a job or resume into them afterwards.
        """
        guard = _reset_guard() if _reset_guard is not None else nullcontext()
        async with guard:
            async with self._write_session() as session:
                await session.execute(delete(QueueItem))
                await session.execute(delete(TailoringPreview))
                await session.execute(delete(Application))
                await session.execute(delete(Improvement))
                await session.execute(delete(Job))
                await session.execute(delete(Resume))
                await session.commit()

            uploads_dir = settings.data_dir / "uploads"
            if uploads_dir.exists():
                shutil.rmtree(uploads_dir)
                uploads_dir.mkdir(parents=True, exist_ok=True)

    # -- Tailoring queue -----------------------------------------------------

    async def create_queue_item(
        self,
        item_id: str,
        resume_id: str,
        job_description: str,
        role: str = "",
        company: str = "",
        job_req_id: str = "",
        rate_limit_seconds: float = 5.0,
        prompt_id: str | None = None,
        max_bullets_per_entry: int | None = None,
        page_fit: dict[str, Any] | None = None,
        max_pages: int | None = None,
        user_details: list[str] | None = None,
    ) -> dict[str, Any]:
        """Persist one pending tailoring request.

        ``user_details`` names which of ``role`` and ``company`` the user gave;
        None when the caller cannot tell, and the worker then works it out.
        """
        now = _now()
        row = QueueItem(
            item_id=item_id,
            resume_id=resume_id,
            job_description=job_description,
            role=role,
            company=company,
            user_details=None if user_details is None else list(user_details),
            job_req_id=job_req_id,
            status="pending",
            rate_limit_seconds=rate_limit_seconds,
            prompt_id=prompt_id,
            max_bullets_per_entry=max_bullets_per_entry,
            page_fit=copy.deepcopy(page_fit),
            max_pages=max_pages,
            created_at=now,
            updated_at=now,
        )
        async with self._write_session() as session:
            session.add(row)
            await session.commit()
        return self._queue_item_to_dict(row)

    async def get_queue_item(self, item_id: str) -> dict[str, Any] | None:
        """Get one queue item by ID."""
        async with self._session() as session:
            row = await session.get(QueueItem, item_id)
            return self._queue_item_to_dict(row) if row else None

    async def get_queue(
        self, resume_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        """List queue items, newest first, optionally for one master resume.

        Every item still waiting or running is listed, however many there are,
        plus the newest ``limit`` items of any status: a client numbers the
        waiting jobs from the oldest, so none of them may fall off the list.
        """
        order = (QueueItem.created_at.desc(), QueueItem.item_id.desc())
        recent = select(QueueItem)
        active = select(QueueItem).where(
            QueueItem.status.in_(("pending", "processing"))
        )
        if resume_id:
            recent = recent.where(QueueItem.resume_id == resume_id)
            active = active.where(QueueItem.resume_id == resume_id)
        async with self._session() as session:
            rows = {
                row.item_id: row
                for stmt in (recent.order_by(*order).limit(limit), active)
                for row in (await session.execute(stmt)).scalars().all()
            }
        newest_first = sorted(
            rows.values(), key=lambda row: (row.created_at, row.item_id), reverse=True
        )
        return [self._queue_item_to_dict(row) for row in newest_first]

    async def update_queue_item(
        self, item_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Update a queue item's columns; None when it no longer exists."""
        async with self._write_session() as session:
            row = await session.get(QueueItem, item_id)
            if row is None:
                return None
            for key, value in updates.items():
                if key != "item_id" and hasattr(QueueItem, key):
                    setattr(row, key, value)
            row.updated_at = _now()
            await session.commit()
            return self._queue_item_to_dict(row)

    async def create_job_for_queue_item(
        self, item_id: str, metadata: dict[str, Any] | None = None
    ) -> str | None:
        """Create the item's job and write its id on the row, in one transaction.

        Both or neither: a job that the row does not name would be created a
        second time by a retry. None when the item no longer exists.
        """
        async with self._write_session() as session:
            row = await session.get(QueueItem, item_id)
            if row is None:
                return None
            job = Job(
                job_id=str(uuid4()),
                content=row.job_description,
                resume_id=row.resume_id,
                created_at=_now(),
                metadata_json=copy.deepcopy(metadata) if metadata else {},
            )
            session.add(job)
            row.job_id = job.job_id
            row.updated_at = _now()
            await session.commit()
            return job.job_id

    async def delete_queue_item(self, item_id: str) -> QueueDeleteOutcome:
        """Delete one queue item, unless the worker is tailoring it right now."""
        async with self._write_session() as session:
            row = await session.get(QueueItem, item_id)
            if row is None:
                return "missing"
            if row.status == "processing":
                return "in_progress"
            await session.delete(row)
            await session.commit()
            return "deleted"

    async def retry_queue_item(self, item_id: str) -> QueueRetryOutcome:
        """Put a failed item back in line as it was queued.

        Its ``job_id`` stays, so the worker reuses the job it already saved.
        """
        async with self._write_session() as session:
            row = await session.get(QueueItem, item_id)
            if row is None:
                return "missing"
            if row.status != "failed":
                return "not_failed"
            row.status = "pending"
            row.error = None
            row.updated_at = _now()
            await session.commit()
            return "requeued"

    async def claim_next_queue_item(self) -> dict[str, Any] | None:
        """Mark the oldest pending item ``processing`` and return it; None when idle."""
        async with self._write_session() as session:
            result = await session.execute(
                select(QueueItem)
                .where(QueueItem.status == "pending")
                .order_by(QueueItem.created_at, QueueItem.item_id)
                .limit(1)
            )
            row = result.scalars().first()
            if row is None:
                return None
            row.status = "processing"
            row.updated_at = _now()
            await session.commit()
            return self._queue_item_to_dict(row)

    async def requeue_interrupted_queue_items(self) -> int:
        """Return items a previous run left ``processing`` to ``pending``. Returns count."""
        async with self._write_session() as session:
            result = await session.execute(
                update(QueueItem)
                .where(QueueItem.status == "processing")
                .values(status="pending", updated_at=_now())
            )
            await session.commit()
            return int(_rowcount(result) or 0)

    async def clear_queue(
        self, status: str | None = None, resume_id: str | None = None
    ) -> int:
        """Delete queue items, optionally by status and master resume. Returns count.

        The item the worker is tailoring is never cleared; it finishes first.
        """
        stmt = delete(QueueItem).where(QueueItem.status != "processing")
        if status:
            stmt = stmt.where(QueueItem.status == status)
        if resume_id:
            stmt = stmt.where(QueueItem.resume_id == resume_id)
        async with self._write_session() as session:
            result = await session.execute(stmt)
            await session.commit()
            return int(_rowcount(result) or 0)


class _DatabaseProxy:
    """The ``db`` every module imports: it forwards to the current ``Database``.

    Modules bind ``db`` at import time (``from app.database import db``), so the
    instance behind it can change (``set_database``, used by tests) without
    rebinding each module.
    """

    __slots__ = ()

    def __getattr__(self, name: str) -> Any:
        return getattr(_current, name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(_current, name, value)

    def __delattr__(self, name: str) -> None:
        # monkeypatch undoes a patch on ``db`` by deleting the attribute again.
        delattr(_current, name)

    def __repr__(self) -> str:
        return f"<db -> {_current!r}>"


def set_database(database: Database) -> Database:
    """Put ``database`` behind ``db``; returns the instance it replaces."""
    global _current
    previous = _current
    _current = database
    return previous


# Global database instance, reached through the proxy.
_current = Database()
db = cast(Database, _DatabaseProxy())
