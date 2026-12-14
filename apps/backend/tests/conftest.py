"""Shared test fixtures for Resume Matcher backend tests."""

import asyncio
import copy
import os
import socket
import sys
import tempfile
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any, NoReturn
from uuid import uuid4

import pytest
from sqlalchemy import event

# Set DATA_DIR before pytest imports any test module. Several integration tests
# import app.main at module scope, which constructs Settings and the global
# Database during collection; a function fixture would be too late to protect
# developer state from those imports.
_ORIGINAL_DATA_DIR = os.environ.get("DATA_DIR")
_TEST_DATA_DIR_CONTEXT = tempfile.TemporaryDirectory(prefix="resume-matcher-tests-")
_TEST_DATA_DIR = Path(_TEST_DATA_DIR_CONTEXT.name)
os.environ["DATA_DIR"] = str(_TEST_DATA_DIR)
# A developer DATABASE_URL must never reach the suite; TEST_DATABASE_URL opts in.
_ORIGINAL_DATABASE_ENV = {
    key: os.environ.get(key) for key in ("DATABASE_URL", "DATABASE_SCHEMA")
}
os.environ["DATABASE_URL"] = ""
os.environ["DATABASE_SCHEMA"] = ""
# The suite's httpx clients address the app as http://test (or http://t); the
# ChatGPT origin-guard tests model a LAN deployment (192.168.1.5) that opted in.
_ORIGINAL_ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS")
os.environ["ALLOWED_HOSTS"] = "test,t,192.168.1.5,other"
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or None

import app.config as _config_module  # noqa: E402 - DATA_DIR must be set first

_IMPORTED_CONFIG_FILE_PATH = _config_module.CONFIG_FILE_PATH


class UnexpectedNetworkAccess(RuntimeError):
    """Raised when a deterministic backend test attempts a real connection."""


def pytest_unconfigure(config: pytest.Config) -> None:
    """Restore the caller environment and remove session-level temporary data."""
    del config  # Hook argument is required by pytest but otherwise unused.
    if _ORIGINAL_DATA_DIR is None:
        os.environ.pop("DATA_DIR", None)
    else:
        os.environ["DATA_DIR"] = _ORIGINAL_DATA_DIR
    if _ORIGINAL_ALLOWED_HOSTS is None:
        os.environ.pop("ALLOWED_HOSTS", None)
    else:
        os.environ["ALLOWED_HOSTS"] = _ORIGINAL_ALLOWED_HOSTS
    for key, value in _ORIGINAL_DATABASE_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    _TEST_DATA_DIR_CONTEXT.cleanup()


# Test files that drive the PDF renderer. Under pytest-xdist each group runs on one
# worker: with Chromium tests spread over many busy workers, a Playwright driver can
# outlast the renderer's cleanup window and the worker hangs forever closing its
# event loop (seen at -n 12 on a 12-core machine). Two groups keep the slowest
# worker short: renderer lifecycle (module globals, timeouts) and real renders.
_PDF_LIFECYCLE_TEST_FILES = (
    "test_pdf_lifecycle",
    "test_pdf_idle_close",
    "test_pdf_retired_generations",
)
_PDF_RENDER_TEST_FILES = ("test_pdf_", "test_vivid_single_text_layer")


# tryfirst: xdist reads `xdist_group` in its own collection hook, so the marker
# must be added before that hook runs.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Skip by database backend; keep real-Chromium tests on one xdist worker."""
    grouping = config.pluginmanager.hasplugin("xdist")
    for item in items:
        if TEST_DATABASE_URL and "sqlite_only" in item.keywords:
            item.add_marker(pytest.mark.skip(reason="SQLite-specific"))
        if not TEST_DATABASE_URL and "postgres" in item.keywords:
            item.add_marker(pytest.mark.skip(reason="TEST_DATABASE_URL not set"))
        if not grouping:
            continue
        if item.path.name.startswith(_PDF_LIFECYCLE_TEST_FILES):
            item.add_marker(pytest.mark.xdist_group("pdf-lifecycle"))
        elif item.path.name.startswith(_PDF_RENDER_TEST_FILES):
            item.add_marker(pytest.mark.xdist_group("pdf-render"))


def postgres_test_url() -> str:
    from app.db_url import normalize_database_url

    assert TEST_DATABASE_URL
    return normalize_database_url(TEST_DATABASE_URL)


def drop_postgres_schema(schema: str) -> None:
    from sqlalchemy import create_engine

    engine = create_engine(postgres_test_url())
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def imported_config_file_path() -> Path:
    """Return config.py's path alias as captured immediately after safe import."""
    return _IMPORTED_CONFIG_FILE_PATH


@pytest.fixture(scope="session")
def backend_test_data_dir() -> Path:
    """Return the temporary DATA_DIR installed before application imports."""
    return _TEST_DATA_DIR


@pytest.fixture(autouse=True)
def deny_external_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Make accidental provider traffic fail before opening a socket.

    ASGITransport and respx-backed HTTP tests do not open sockets and continue
    to exercise their real in-process transports. Tests requiring an actual
    network connection must explicitly replace this guard at their boundary.
    """

    def blocked_connection(*args: Any, **kwargs: Any) -> NoReturn:
        del args, kwargs
        raise UnexpectedNetworkAccess(
            "External network access blocked in deterministic backend tests"
        )

    real_connect = socket.socket.connect
    real_socketpair = socket.socketpair
    pairing = False

    def guarded_connect(sock: socket.socket, address: Any) -> None:
        # Only the in-process socketpair() below may connect.
        if pairing:
            real_connect(sock, address)
            return
        blocked_connection()

    def guarded_socketpair(*args: Any, **kwargs: Any) -> tuple[Any, Any]:
        # Windows emulates socketpair() with a loopback connect(), and every
        # asyncio event loop builds its self-pipe from it.
        nonlocal pairing
        pairing = True
        try:
            return real_socketpair(*args, **kwargs)
        finally:
            pairing = False

    monkeypatch.setattr(socket, "create_connection", blocked_connection)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked_connection)
    if sys.platform == "win32":
        monkeypatch.setattr(socket, "socketpair", guarded_socketpair)
    yield


@pytest.fixture(autouse=True)
def writing_loop_llm_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail the writing loop's LLM calls at once in pipeline tests.

    Tailoring now ends with a critique-and-rewrite loop. Tests that mock the
    earlier pipeline steps would otherwise reach a real provider call and wait
    out its retries; the loop treats this failure as "keep the text" and the
    code-rule report still runs. Writing-loop tests patch ``complete_json``
    themselves, which takes precedence inside their ``with patch(...)``.
    """

    async def unavailable(*args: Any, **kwargs: Any) -> NoReturn:
        del args, kwargs
        raise RuntimeError("LLM unavailable in deterministic backend tests")

    monkeypatch.setattr("app.services.writing_loop.complete_json", unavailable)


async def drain_pdf_cleanup() -> None:
    """Let the PDF renderer's background browser teardown finish on this loop.

    Retired browsers close in background tasks, and ``close_pdf_renderer`` waits
    for them only briefly, by design. One still running when the test's loop
    closes is cancelled together with Playwright's pipe reader. Playwright's
    cancellation handler then waits for an abort reply that can no longer arrive
    (``playwright/_impl/_connection.py``), so the loop never closes and the xdist
    worker hangs. That happened about once in 12 parallel runs, under load.
    """
    pdf = sys.modules.get("app.pdf")
    if pdf is None:
        return
    loop = asyncio.get_running_loop()
    owners = {task for task in pdf._background_owners if task.get_loop() is loop}
    if not owners:
        return
    _, pending = await asyncio.wait(owners, timeout=30)
    assert not pending, f"{len(pending)} PDF teardown task(s) still running after 30 s"


@pytest.fixture(autouse=True)
async def isolated_backend_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> AsyncIterator[Any]:
    """Isolate config, crypto and every imported database alias per test."""
    import app.config as config_module
    import app.database as database_module
    from app import crypto
    from app.config_cache import invalidate_config_cache
    from app.database import Database

    test_data_dir = tmp_path / "data"
    if TEST_DATABASE_URL:
        test_data_dir.mkdir(parents=True)
        test_db = Database(url=postgres_test_url(), schema=f"t_{uuid4().hex[:20]}")
    else:
        test_db = Database(db_path=test_data_dir / "resume_matcher.db")

    monkeypatch.setattr(config_module.settings, "data_dir", test_data_dir)
    # The AI time budget depends on where the model runs (a local server gets
    # longer), so a developer's LLM_PROVIDER=ollama or raised timeout in .env
    # would stretch the short budgets the suite sets, to minutes. The evals are
    # the exception: they call the developer's own model.
    if "eval" not in request.keywords:
        for name in (
            "llm_provider",
            "llm_api_base",
            "request_timeout_seconds",
            "local_llm_timeout_seconds",
        ):
            monkeypatch.setattr(
                config_module.settings,
                name,
                config_module.Settings.model_fields[name].default,
            )
    # Preserve compatibility with code/tests that still monkeypatch the legacy
    # name while guaranteeing old config implementations are safe during RED.
    monkeypatch.setattr(
        config_module, "CONFIG_FILE_PATH", test_data_dir / "config.json"
    )
    # Every module's ``db`` is a proxy for the current instance, so one swap
    # isolates routers, services, the queue worker, MCP tools and the CLI alike.
    # monkeypatch undoes in reverse order, so a test's own patches on ``db``
    # are undone while its database is still the current one.
    monkeypatch.setattr(database_module, "_current", test_db)

    invalidate_config_cache()
    crypto.reset_cache()
    try:
        yield test_db
    finally:
        try:
            # Torn down last, so the test's own PDF fixtures have closed the renderer.
            await drain_pdf_cleanup()
        finally:
            # Even when the drain times out, so the next test on this worker
            # starts clean.
            invalidate_config_cache()
            crypto.reset_cache()
            await test_db.close()
            if test_db.schema:
                drop_postgres_schema(test_db.schema)


# ---------------------------------------------------------------------------
# Sample resume data — full ResumeData-compatible dict
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_resume() -> dict:
    """A realistic resume dict matching the ResumeData schema."""
    return {
        "personalInfo": {
            "name": "Jane Doe",
            "title": "Senior Backend Engineer",
            "email": "jane@example.com",
            "phone": "+1-555-0100",
            "location": "San Francisco, CA",
            "website": "https://janedoe.dev",
            "linkedin": "linkedin.com/in/janedoe",
            "github": "github.com/janedoe",
        },
        "summary": "Backend engineer with 6 years of experience building scalable Python APIs and microservices.",
        "workExperience": [
            {
                "id": 1,
                "title": "Senior Backend Engineer",
                "company": "Acme Corp",
                "location": "San Francisco, CA",
                "years": "Jan 2021 - Present",
                "description": [
                    "Built REST APIs serving 50K requests/day using Python and FastAPI",
                    "Led migration from monolith to microservices architecture",
                    "Mentored 3 junior developers on backend best practices",
                ],
            },
            {
                "id": 2,
                "title": "Software Engineer",
                "company": "StartupCo",
                "location": "New York, NY",
                "years": "Jun 2018 - Dec 2020",
                "description": [
                    "Developed payment processing system handling $2M monthly",
                    "Wrote unit and integration tests improving coverage from 40% to 85%",
                ],
            },
        ],
        "education": [
            {
                "id": 1,
                "institution": "MIT",
                "degree": "B.S. Computer Science",
                "years": "2014 - 2018",
                "description": "Graduated with honors, Dean's List",
            }
        ],
        "personalProjects": [
            {
                "id": 1,
                "name": "OpenAPI Generator",
                "role": "Creator & Maintainer",
                "years": "Mar 2021 - Present",
                "description": [
                    "CLI tool generating API clients from OpenAPI specs",
                    "500+ GitHub stars, used by 30+ companies",
                ],
            }
        ],
        "additional": {
            "technicalSkills": [
                "Python",
                "FastAPI",
                "Docker",
                "AWS",
                "PostgreSQL",
                "Redis",
            ],
            "languages": ["English (Native)", "Spanish (Conversational)"],
            "certificationsTraining": ["AWS Solutions Architect Associate"],
            "awards": ["Employee of the Year 2022"],
        },
        "customSections": {},
        "sectionMeta": [],
    }


@pytest.fixture
def sample_resume_copy(sample_resume) -> dict:
    """Deep copy of sample_resume for mutation-safe tests."""
    return copy.deepcopy(sample_resume)


# ---------------------------------------------------------------------------
# Job-related fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_job_keywords() -> dict:
    """Extracted job keywords matching the LLM output format."""
    return {
        "required_skills": ["Python", "FastAPI", "Docker", "Kubernetes"],
        "preferred_skills": ["AWS", "Terraform", "GraphQL"],
        "experience_requirements": ["5+ years backend development"],
        "education_requirements": ["Bachelor's in CS or equivalent"],
        "key_responsibilities": [
            "Design and build scalable APIs",
            "Lead technical architecture decisions",
        ],
        "keywords": ["microservices", "CI/CD", "agile", "REST API"],
        "experience_years": 5,
        "seniority_level": "senior",
    }


@pytest.fixture
def sample_job_description() -> str:
    """A realistic job description text."""
    return (
        "Senior Backend Engineer at TechCorp\n\n"
        "We are looking for a Senior Backend Engineer to join our platform team. "
        "You will design and build scalable APIs using Python and FastAPI. "
        "Experience with Docker, Kubernetes, and AWS is required. "
        "Terraform and GraphQL experience is a plus.\n\n"
        "Requirements:\n"
        "- 5+ years backend development experience\n"
        "- Strong Python skills with FastAPI or similar frameworks\n"
        "- Experience with microservices architecture\n"
        "- Familiarity with CI/CD pipelines and agile methodologies\n"
        "- Bachelor's degree in CS or equivalent\n"
    )


# ---------------------------------------------------------------------------
# Master resume — used for alignment validation
# ---------------------------------------------------------------------------


@pytest.fixture
def master_resume(sample_resume) -> dict:
    """Master resume (source of truth) — same as sample_resume by default."""
    return copy.deepcopy(sample_resume)


# ---------------------------------------------------------------------------
# ResumeChange fixtures for diff-based tests
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_changes():
    """A set of ResumeChange dicts covering all action types."""
    from app.schemas.models import ResumeChange

    return [
        ResumeChange(
            path="summary",
            action="replace",
            original="Backend engineer with 6 years of experience building scalable Python APIs and microservices.",
            value="Senior backend engineer with 6 years building scalable Python APIs, microservices, and cloud infrastructure on AWS.",
            reason="Added cloud/AWS keywords from JD",
        ),
        ResumeChange(
            path="workExperience[0].description[0]",
            action="replace",
            original="Built REST APIs serving 50K requests/day using Python and FastAPI",
            value="Designed and built REST APIs serving 50K requests/day using Python, FastAPI, and Docker",
            reason="Added Docker keyword from JD",
        ),
        ResumeChange(
            path="workExperience[0].description",
            action="append",
            original=None,
            value="Implemented CI/CD pipelines with GitHub Actions reducing deploy time by 40%",
            reason="Added CI/CD keyword from JD",
        ),
        ResumeChange(
            path="additional.technicalSkills",
            action="reorder",
            original=None,
            value=["Python", "FastAPI", "Docker", "AWS", "PostgreSQL", "Redis"],
            reason="Already in good order, no change needed",
        ),
    ]


# ---------------------------------------------------------------------------
# Isolated database — swap the global TinyDB singleton for a temp-file DB
# ---------------------------------------------------------------------------


@pytest.fixture
def isolated_db(isolated_backend_state: Any) -> Any:
    """Expose the per-test real database (SQLite, or a Postgres schema) to tests that need it."""
    return isolated_backend_state


@pytest.fixture
def fast_busy_database(isolated_db: Any) -> Iterator[Any]:
    """Keep real database locks, shortening only the busy wait on test connections."""
    if isolated_db.backend == "postgresql":
        isolated_db.lock_timeout_ms = 10
        yield isolated_db
        return
    isolated_db._ensure_initialized()
    assert isolated_db._async_engine is not None
    assert isolated_db._sync_engine is not None
    engines = [isolated_db._async_engine.sync_engine, isolated_db._sync_engine]

    def set_short_wait(connection: Any, record: Any, proxy: Any) -> None:
        del record, proxy
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout=10")
        finally:
            cursor.close()

    for engine in engines:
        event.listen(engine, "checkout", set_short_wait)
    try:
        yield isolated_db
    finally:
        for engine in engines:
            event.remove(engine, "checkout", set_short_wait)
