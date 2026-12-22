"""The tailoring queue worker against the real per-test database, with a stub pipeline."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from app.database import Database, DatabaseBusyError
from app.services import queue_worker
from app.services.queue_worker import QueueManager

Pipeline = Callable[..., Awaitable[tuple[Any, ...]]]


@pytest.fixture
def calls() -> list[dict[str, Any]]:
    return []


@pytest.fixture
def stub_pipeline(
    monkeypatch: pytest.MonkeyPatch, calls: list[dict[str, Any]]
) -> Callable[[Pipeline], None]:
    """Replace the LLM pipeline; the default records the call and returns a resume."""

    async def succeed(
        *, resume_id: str, job_id: str, prompt_id: str | None, **options: Any
    ) -> tuple:
        calls.append({"resume_id": resume_id, "job_id": job_id, "prompt_id": prompt_id})
        return (
            {"resume_id": f"tailored-{len(calls)}", "title": "Dev @ Co"},
            {},
            [],
            "",
            {},
        )

    def install(pipeline: Pipeline) -> None:
        monkeypatch.setattr(
            "app.services.tailoring.execute_tailoring_pipeline", pipeline
        )

    install(succeed)
    return install


@pytest.fixture
def cooldowns(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []

    async def record(self: QueueManager, seconds: float) -> None:
        del self
        recorded.append(seconds)

    monkeypatch.setattr(QueueManager, "_cooldown", record)
    return recorded


async def test_drain_tailors_pending_items_oldest_first(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    calls: list[dict[str, Any]],
    cooldowns: list[float],
) -> None:
    await isolated_db.create_queue_item(
        "q1", "r1", "First JD", rate_limit_seconds=3.0, prompt_id="nudge"
    )
    await isolated_db.create_queue_item("q2", "r1", "Second JD", rate_limit_seconds=0)

    await QueueManager().drain()

    first = await isolated_db.get_queue_item("q1")
    second = await isolated_db.get_queue_item("q2")
    assert first is not None and second is not None
    assert [call["job_id"] for call in calls] == [first["job_id"], second["job_id"]]
    assert calls[0]["prompt_id"] == "nudge"
    job = await isolated_db.get_job(first["job_id"])
    assert job is not None
    assert (job["content"], job["resume_id"]) == ("First JD", "r1")
    assert (first["status"], first["tailored_resume_id"], first["title"]) == (
        "completed",
        "tailored-1",
        "Dev @ Co",
    )
    assert (second["status"], second["tailored_resume_id"]) == (
        "completed",
        "tailored-2",
    )
    assert cooldowns == [3.0]


async def test_failed_item_is_recorded_and_the_queue_moves_on(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    cooldowns: list[float],
) -> None:
    seen: list[str] = []

    async def fail_first(
        *, resume_id: str, job_id: str, prompt_id: str | None, **options: Any
    ) -> tuple:
        del resume_id, prompt_id
        seen.append(job_id)
        if len(seen) == 1:
            raise RuntimeError("provider exploded")
        return ({"resume_id": "tailored-ok", "title": None}, {}, [], "", {})

    stub_pipeline(fail_first)
    await isolated_db.create_queue_item("q1", "r1", "First JD")
    await isolated_db.create_queue_item("q2", "r1", "Second JD")

    await QueueManager().drain()

    failed = await isolated_db.get_queue_item("q1")
    done = await isolated_db.get_queue_item("q2")
    assert failed is not None and failed["status"] == "failed"
    assert failed["error"] == "failed"
    assert done is not None and done["status"] == "completed"
    assert cooldowns == [5.0, 5.0]


async def test_final_status_write_is_retried_while_the_database_is_busy(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    cooldowns: list[float],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(queue_worker, "_FINAL_WRITE_BACKOFF_SECONDS", 0)
    real_update = isolated_db.update_queue_item
    busy_writes: list[str] = []

    async def busy_twice(item_id: str, updates: dict[str, Any]) -> Any:
        if updates.get("status") == "completed" and len(busy_writes) < 2:
            busy_writes.append(item_id)
            raise DatabaseBusyError("Database is busy")
        return await real_update(item_id, updates)

    monkeypatch.setattr(isolated_db, "update_queue_item", busy_twice)
    await isolated_db.create_queue_item("q1", "r1", "First JD")

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item is not None and item["status"] == "completed"
    assert len(busy_writes) == 2


async def test_the_job_and_its_link_are_retried_while_the_database_is_busy(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    calls: list[dict[str, Any]],
    cooldowns: list[float],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The job and its id on the row are one write: a busy one leaves neither,
    so the retry creates the only job."""
    monkeypatch.setattr(queue_worker, "_FINAL_WRITE_BACKOFF_SECONDS", 0)
    real_create = isolated_db.create_job_for_queue_item
    busy_writes: list[str] = []

    async def busy_once(item_id: str, metadata: dict[str, Any]) -> Any:
        if not busy_writes:
            busy_writes.append(item_id)
            raise DatabaseBusyError("Database is busy")
        return await real_create(item_id, metadata)

    monkeypatch.setattr(isolated_db, "create_job_for_queue_item", busy_once)
    await isolated_db.create_queue_item("q1", "r1", "First JD")

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    assert busy_writes == ["q1"]
    assert (item["status"], item["job_id"]) == ("completed", calls[0]["job_id"])
    assert (await isolated_db.get_stats())["total_jobs"] == 1


async def test_an_item_whose_job_never_lands_is_not_tailored_and_leaves_no_job(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    calls: list[dict[str, Any]],
    cooldowns: list[float],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A resume saved for a row that does not name its job is lost to recovery,
    and a job the row does not name would be created again by a retry."""
    monkeypatch.setattr(queue_worker, "_FINAL_WRITE_BACKOFF_SECONDS", 0)
    await isolated_db.create_queue_item("q1", "r1", "First JD")
    monkeypatch.setattr(
        isolated_db, "create_job_for_queue_item", _busy_inside(isolated_db)
    )

    await QueueManager().drain()

    assert calls == []
    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    assert (item["status"], item["job_id"], item["tailored_resume_id"]) == (
        "failed",
        None,
        None,
    )
    assert (await isolated_db.get_stats())["total_jobs"] == 0


def _busy_inside(database: Database) -> Any:
    """The real write, failing as busy at its commit: nothing of it may stay."""
    from sqlalchemy.ext.asyncio import AsyncSession

    real = Database.create_job_for_queue_item

    async def create(item_id: str, metadata: dict[str, Any] | None = None) -> Any:
        real_commit = AsyncSession.commit

        async def busy_commit(self: AsyncSession) -> None:
            raise DatabaseBusyError("Database is busy")

        AsyncSession.commit = busy_commit  # type: ignore[method-assign]
        try:
            return await real(database, item_id, metadata)
        finally:
            AsyncSession.commit = real_commit  # type: ignore[method-assign]

    return create


async def test_a_job_is_created_with_its_id_on_the_queue_row(
    isolated_db: Database,
) -> None:
    await isolated_db.create_queue_item("q1", "r1", "First JD")

    job_id = await isolated_db.create_job_for_queue_item("q1")

    assert job_id is not None
    item = await isolated_db.get_queue_item("q1")
    job = await isolated_db.get_job(job_id)
    assert item is not None and job is not None
    assert item["job_id"] == job_id
    assert (job["content"], job["resume_id"]) == ("First JD", "r1")
    assert await isolated_db.create_job_for_queue_item("gone") is None
    assert (await isolated_db.get_stats())["total_jobs"] == 1


async def test_a_typed_role_and_company_reach_the_job(
    isolated_db: Database, stub_pipeline: Callable[[Pipeline], None]
) -> None:
    """What the user typed wins over the extraction that runs while tailoring."""
    await isolated_db.create_queue_item(
        "q1",
        "r1",
        "Backend Engineer @ Acme\nWe build things.",
        role="Backend Engineer",
        company="Acme Bank",
    )

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    job = await isolated_db.get_job(item["job_id"])
    assert job is not None
    # The role is what the app read off the posting, so it stays open to correction.
    assert job["company"] == "Acme Bank"
    assert job["user_details"] == ["company"]
    assert "role" not in job


@pytest.mark.parametrize(
    ("role", "company", "given"),
    [
        # Typed exactly as the app would read it: still the user's.
        ("Backend Engineer", "Acme", ["company", "role"]),
        # A company named like a section heading.
        ("Backend Engineer", "Work", ["company"]),
        ("Backend Engineer", "The Company", ["company"]),
    ],
)
async def test_what_the_request_gave_reaches_the_job_whatever_it_says(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    role: str,
    company: str,
    given: list[str],
) -> None:
    await isolated_db.create_queue_item(
        "q1",
        "r1",
        "Backend Engineer @ Acme\nWe build things.",
        role=role,
        company=company,
        user_details=given,
    )

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    job = await isolated_db.get_job(item["job_id"])
    assert job is not None
    assert job["user_details"] == given
    # Only what was typed is on the job: the rest is left for tailoring to read.
    assert {key: job[key] for key in ("role", "company") if key in job} == {
        key: {"role": role, "company": company}[key] for key in given
    }


async def test_details_the_app_read_itself_stay_open_to_correction(
    isolated_db: Database, stub_pipeline: Callable[[Pipeline], None]
) -> None:
    await isolated_db.create_queue_item(
        "q1",
        "r1",
        "Backend Engineer @ Acme\nWe build things.",
        role="Backend Engineer",
        company="Acme Bank",
        user_details=[],
    )

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    job = await isolated_db.get_job(item["job_id"])
    assert job is not None
    assert "user_details" not in job
    assert "role" not in job and "company" not in job


async def test_a_heading_queued_as_the_company_does_not_stick(
    isolated_db: Database, stub_pipeline: Callable[[Pipeline], None]
) -> None:
    """Older versions queued "About the role" as the company "the role"."""
    await isolated_db.create_queue_item(
        "q1", "r1", "Backend Engineer\nAbout the role\n...", company="the role"
    )

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    job = await isolated_db.get_job(item["job_id"])
    assert job is not None
    assert "company" not in job


async def test_deleted_and_finished_items_are_never_claimed(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    calls: list[dict[str, Any]],
    cooldowns: list[float],
) -> None:
    await isolated_db.create_queue_item("gone", "r1", "Deleted JD")
    await isolated_db.delete_queue_item("gone")
    await isolated_db.create_queue_item("done", "r1", "Done JD")
    await isolated_db.update_queue_item("done", {"status": "completed"})

    await QueueManager().drain()

    assert calls == []
    assert cooldowns == []


async def test_recovery_covers_every_interrupted_and_old_pending_item(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    calls: list[dict[str, Any]],
    cooldowns: list[float],
) -> None:
    await isolated_db.create_queue_item("old-pending", "r1", "Old JD")
    await isolated_db.create_queue_item("interrupted", "r1", "Interrupted JD")
    await isolated_db.update_queue_item("interrupted", {"status": "processing"})
    # More finished rows than any list page, all newer than the stranded ones.
    for index in range(105):
        await isolated_db.create_queue_item(f"new-{index:03}", "r1", "Newer JD")
        await isolated_db.update_queue_item(f"new-{index:03}", {"status": "completed"})

    assert await isolated_db.requeue_interrupted_queue_items() == 1
    await QueueManager().drain()

    assert len(calls) == 2
    for item_id in ("old-pending", "interrupted"):
        item = await isolated_db.get_queue_item(item_id)
        assert item is not None and item["status"] == "completed"


async def test_started_worker_recovers_wakes_and_stops(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    cooldowns: list[float],
) -> None:
    await isolated_db.create_queue_item("interrupted", "r1", "Interrupted JD")
    await isolated_db.update_queue_item("interrupted", {"status": "processing"})
    manager = QueueManager()

    await manager.start()
    try:
        await _wait_for_status(isolated_db, "interrupted", "completed")
        await isolated_db.create_queue_item("later", "r1", "Later JD")
        manager.notify()
        await _wait_for_status(isolated_db, "later", "completed")
    finally:
        await manager.stop()

    assert manager._task is None


async def _wait_for_status(database: Database, item_id: str, status: str) -> None:
    async def poll() -> None:
        while True:
            item = await database.get_queue_item(item_id)
            if item is not None and item["status"] == status:
                return
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), timeout=5)


async def test_shutdown_mid_item_requeues_it_for_the_next_start(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    cooldowns: list[float],
) -> None:
    entered = asyncio.Event()

    async def hang(
        *, resume_id: str, job_id: str, prompt_id: str | None, **options: Any
    ) -> tuple:
        del resume_id, job_id, prompt_id
        entered.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    stub_pipeline(hang)
    await isolated_db.create_queue_item("q1", "r1", "First JD")
    drain = asyncio.create_task(QueueManager().drain())
    await asyncio.wait_for(entered.wait(), timeout=5)
    drain.cancel()
    with pytest.raises(asyncio.CancelledError):
        await drain

    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    assert (item["status"], item["error"]) == ("pending", None)
    assert item["job_id"]
    assert cooldowns == []


async def test_reset_stops_the_item_being_tailored_before_clearing(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    cooldowns: list[float],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered, cancelled = asyncio.Event(), asyncio.Event()

    async def hang(
        *, resume_id: str, job_id: str, prompt_id: str | None, **options: Any
    ) -> tuple:
        del resume_id, job_id, prompt_id
        entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise
        raise AssertionError("unreachable")

    stub_pipeline(hang)
    manager = QueueManager()
    # reset_database pauses the process-wide worker; stand in the test's own.
    monkeypatch.setattr(queue_worker, "queue_manager", manager)
    await isolated_db.create_queue_item("q1", "r1", "First JD")
    await manager.start()
    try:
        await asyncio.wait_for(entered.wait(), timeout=5)

        await isolated_db.reset_database()

        # The in-flight tailoring was stopped first, so it cannot save a job or
        # resume into the cleared tables; the worker is running again, idle.
        assert cancelled.is_set()
        assert await isolated_db.get_queue() == []
        assert manager._task is not None
    finally:
        await manager.stop()


async def test_recovered_item_reuses_a_resume_saved_before_the_interruption(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    calls: list[dict[str, Any]],
    cooldowns: list[float],
) -> None:
    job = await isolated_db.create_job("Saved JD", resume_id="r1")
    saved = await isolated_db.create_tailored_resume(
        request_id="req-1",
        original_resume_id="r1",
        job_id=job["job_id"],
        resume_fields={"content": "{}", "title": "Saved @ Co", "is_master": False},
        improvements=[],
    )
    await isolated_db.create_queue_item("q1", "r1", "Saved JD")
    await isolated_db.update_queue_item(
        "q1", {"status": "processing", "job_id": job["job_id"]}
    )

    await isolated_db.requeue_interrupted_queue_items()
    await QueueManager().drain()

    assert calls == []
    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    assert (item["status"], item["tailored_resume_id"], item["title"]) == (
        "completed",
        saved["resume_id"],
        "Saved @ Co",
    )


async def test_each_item_runs_under_the_ai_operation_deadline(
    isolated_db: Database,
    stub_pipeline: Callable[[Pipeline], None],
    cooldowns: list[float],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.ai_budget import remaining_timeout
    from app.config import settings

    budgets: list[float] = []

    async def stall(
        *, resume_id: str, job_id: str, prompt_id: str | None, **options: Any
    ) -> tuple:
        del resume_id, job_id, prompt_id
        budgets.append(remaining_timeout(preferred=60))
        await asyncio.sleep(30)
        raise AssertionError("unreachable")

    stub_pipeline(stall)
    monkeypatch.setattr(settings, "request_timeout_seconds", 0.2)
    await isolated_db.create_queue_item("q1", "r1", "First JD")

    await asyncio.wait_for(QueueManager().drain(), timeout=5)

    assert budgets and budgets[0] <= 0.2
    item = await isolated_db.get_queue_item("q1")
    assert item is not None
    assert (item["status"], item["error"]) == ("failed", "timeout")


def _slow_unwinding_worker() -> tuple[asyncio.Task[None], asyncio.Event, asyncio.Event]:
    """A worker that sets ``unwinding`` when cancelled and finishes only after ``release``."""
    unwinding, release = asyncio.Event(), asyncio.Event()

    async def slow_unwind() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            unwinding.set()
            await release.wait()
            raise

    return asyncio.create_task(slow_unwind()), unwinding, release


async def test_cancelled_stop_waits_for_the_worker_then_propagates() -> None:
    """Cancelling stop() must let the worker finish unwinding, then cancel the caller."""
    manager = QueueManager()
    worker, unwinding, release = _slow_unwinding_worker()
    manager._task = worker
    await asyncio.sleep(0)
    stopper = asyncio.create_task(manager.stop())
    await unwinding.wait()
    stopper.cancel()
    try:
        for _ in range(3):
            await asyncio.sleep(0)
        # The worker is still handing its item back, so stop() has not returned.
        assert not stopper.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await stopper
        assert worker.done()
    finally:
        release.set()
        await asyncio.wait({worker}, timeout=1)


async def test_cancelled_pause_still_restarts_the_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reset cancelled while the worker unwinds must not leave the queue stopped."""

    async def idle(self: QueueManager) -> None:
        del self
        await asyncio.Event().wait()

    monkeypatch.setattr(QueueManager, "_run", idle)
    manager = QueueManager()
    worker, unwinding, release = _slow_unwinding_worker()
    manager._task = worker
    await asyncio.sleep(0)

    async def reset() -> None:
        async with manager.paused():
            raise AssertionError("the reset must not run once it was cancelled")

    resetter = asyncio.create_task(reset())
    await unwinding.wait()
    resetter.cancel()
    release.set()
    try:
        with pytest.raises(asyncio.CancelledError):
            await resetter
        assert worker.done()
        assert manager._task is not None
        assert manager._task is not worker
    finally:
        await manager.stop()


async def test_stop_surfaces_a_worker_crash() -> None:
    """A worker that already died with an error must not be reported as a clean stop."""
    manager = QueueManager()

    async def crash() -> None:
        raise RuntimeError("synthetic worker crash")

    worker = asyncio.create_task(crash())
    await asyncio.wait({worker})
    manager._task = worker

    with pytest.raises(RuntimeError, match="synthetic worker crash"):
        await manager.stop()
    assert manager._task is None
