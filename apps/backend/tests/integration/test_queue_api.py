"""Tailoring queue endpoints and storage against the real per-test database."""

import json
from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import Database, DatabaseBusyError
from app.main import app
from tests.db_helpers import hold_writer

JOB_DESCRIPTION = (
    "Job Title: Fullstack Dev\nCompany: Stripe\nReq ID: REQ-42\n"
    "Build payment APIs in Python."
)


@pytest.fixture
def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture
def enqueue(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock()
    monkeypatch.setattr("app.routers.jobs.queue_manager.notify", mock)
    return mock


async def _master(database: Database) -> str:
    row = await database.create_resume(
        content="Synthetic resume", is_master=True, processing_status="ready"
    )
    return row["resume_id"]


async def test_parse_metadata_endpoint(client: AsyncClient) -> None:
    async with client:
        resp = await client.post(
            "/api/v1/jobs/parse-metadata",
            json={
                "job_description": "Job Title: Staff Engineer\nCompany: Acme Corp\n"
                "Req ID: REQ-9988\nDetails here..."
            },
        )
    assert resp.status_code == 200
    assert resp.json() == {
        "role": "Staff Engineer",
        "company": "Acme Corp",
        "job_req_id": "REQ-9988",
    }


async def test_parse_metadata_rejects_an_oversized_description_unparsed(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.ai_limits import MAX_JOB_CHARACTERS

    parse = MagicMock(return_value={})
    monkeypatch.setattr("app.routers.jobs.extract_job_details", parse)
    async with client:
        too_big = await client.post(
            "/api/v1/jobs/parse-metadata",
            json={"job_description": "x" * (MAX_JOB_CHARACTERS + 1)},
        )
        at_limit = await client.post(
            "/api/v1/jobs/parse-metadata",
            json={"job_description": "x" * MAX_JOB_CHARACTERS},
        )
    assert too_big.status_code == 422
    assert at_limit.status_code == 200
    parse.assert_called_once()


async def test_add_persists_detected_metadata_and_wakes_worker(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient
) -> None:
    resume_id = await _master(isolated_db)
    async with client:
        resp = await client.post(
            "/api/v1/jobs/queue",
            json={"resume_id": resume_id, "job_description": JOB_DESCRIPTION},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["role"], body["company"], body["job_req_id"]) == (
        "Fullstack Dev",
        "Stripe",
        "REQ-42",
    )
    assert body["status"] == "pending"
    stored = await isolated_db.get_queue_item(body["item_id"])
    assert stored is not None
    assert stored["job_description"] == JOB_DESCRIPTION
    # The client did not say what was typed, so the worker works it out.
    assert stored["user_details"] is None
    enqueue.assert_called_once_with()


async def test_add_prefers_user_metadata_over_detection(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient
) -> None:
    resume_id = await _master(isolated_db)
    async with client:
        resp = await client.post(
            "/api/v1/jobs/queue",
            json={
                "resume_id": resume_id,
                "job_description": JOB_DESCRIPTION,
                "role": "Platform Engineer",
                "company": "  ",
                # An emptied field is not the user's, whatever the client says.
                "user_details": ["company", "role"],
            },
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["role"] == "Platform Engineer"
    assert resp.json()["company"] == "Stripe"
    stored = await isolated_db.get_queue_item(resp.json()["item_id"])
    assert stored is not None
    assert stored["user_details"] == ["role"]


async def test_add_records_that_nothing_was_typed(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient
) -> None:
    resume_id = await _master(isolated_db)
    async with client:
        resp = await client.post(
            "/api/v1/jobs/queue",
            json={
                "resume_id": resume_id,
                "job_description": JOB_DESCRIPTION,
                "role": "Fullstack Dev",
                "company": "Stripe",
                "user_details": [],
            },
        )
    assert resp.status_code == 200, resp.text
    stored = await isolated_db.get_queue_item(resp.json()["item_id"])
    assert stored is not None
    assert stored["user_details"] == []


async def test_a_queue_item_says_whether_tailoring_will_choose_bullets(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient
) -> None:
    resume_id = await _master(isolated_db)
    job = {"resume_id": resume_id, "job_description": JOB_DESCRIPTION}
    async with client:
        plain = await client.post("/api/v1/jobs/queue", json=job)
        limited = await client.post(
            "/api/v1/jobs/queue", json={**job, "max_bullets_per_entry": 3}
        )
        listed = await client.get("/api/v1/jobs/queue")
    assert plain.status_code == limited.status_code == 200, limited.text
    assert plain.json()["selects_bullets"] is False
    assert limited.json()["selects_bullets"] is True
    assert {item["item_id"]: item["selects_bullets"] for item in listed.json()} == {
        plain.json()["item_id"]: False,
        limited.json()["item_id"]: True,
    }


async def test_add_rejects_unknown_resume_and_blank_description(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient
) -> None:
    resume_id = await _master(isolated_db)
    async with client:
        missing = await client.post(
            "/api/v1/jobs/queue",
            json={"resume_id": "nope", "job_description": JOB_DESCRIPTION},
        )
        blank = await client.post(
            "/api/v1/jobs/queue",
            json={"resume_id": resume_id, "job_description": "   "},
        )
    assert missing.status_code == 404
    assert blank.status_code == 400
    assert await isolated_db.get_queue() == []
    enqueue.assert_not_called()


async def test_list_filters_by_resume_newest_first(
    isolated_db: Database, client: AsyncClient
) -> None:
    first = await isolated_db.create_queue_item("q1", "r1", "JD one")
    second = await isolated_db.create_queue_item("q2", "r1", "JD two")
    await isolated_db.create_queue_item("q3", "r2", "JD three")
    async with client:
        resp = await client.get("/api/v1/jobs/queue", params={"resume_id": "r1"})
    assert resp.status_code == 200
    ids = [item["item_id"] for item in resp.json()]
    assert set(ids) == {first["item_id"], second["item_id"]}
    assert ids == [
        item["item_id"] for item in await isolated_db.get_queue(resume_id="r1")
    ]


async def test_list_keeps_every_waiting_job_past_the_limit(
    isolated_db: Database,
) -> None:
    """Waiting jobs are numbered from the oldest, so an old pending job must be
    listed even when newer finished jobs fill the recent-items limit."""
    await isolated_db.create_queue_item("old-pending", "r1", "JD")
    await isolated_db.create_queue_item("old-done", "r1", "JD")
    await isolated_db.update_queue_item("old-done", {"status": "completed"})
    for i in range(3):
        await isolated_db.create_queue_item(f"new-{i}", "r1", "JD")
        await isolated_db.update_queue_item(f"new-{i}", {"status": "completed"})

    ids = [item["item_id"] for item in await isolated_db.get_queue(limit=2)]

    # The two newest, then the old pending one, newest first; the old finished
    # one is past the limit.
    assert ids == ["new-2", "new-1", "old-pending"]


async def test_delete_and_clear_remove_rows(
    isolated_db: Database, client: AsyncClient
) -> None:
    await isolated_db.create_queue_item("q1", "r1", "JD one")
    await isolated_db.create_queue_item("q2", "r1", "JD two")
    await isolated_db.update_queue_item("q2", {"status": "completed"})
    async with client:
        deleted = await client.delete("/api/v1/jobs/queue/q1")
        missing = await client.delete("/api/v1/jobs/queue/q1")
        cleared = await client.delete(
            "/api/v1/jobs/queue", params={"status": "completed"}
        )
    assert deleted.status_code == 200
    assert missing.status_code == 404
    assert cleared.json() == {"cleared_count": 1}
    assert await isolated_db.get_queue() == []


async def test_update_ignores_unknown_and_primary_key_fields(
    isolated_db: Database,
) -> None:
    await isolated_db.create_queue_item("q1", "r1", "JD one")
    updated = await isolated_db.update_queue_item(
        "q1", {"item_id": "other", "status": "failed", "bogus": 1}
    )
    assert updated is not None
    assert updated["item_id"] == "q1"
    assert updated["status"] == "failed"
    assert await isolated_db.update_queue_item("missing", {"status": "failed"}) is None


async def test_queue_writes_take_the_write_reservation(
    fast_busy_database: Database,
) -> None:
    database = fast_busy_database
    await database.create_queue_item("q1", "r1", "JD one")
    async with database._session() as writer:
        await hold_writer(writer)
        with pytest.raises(DatabaseBusyError):
            await database.create_queue_item("q2", "r1", "JD two")
        with pytest.raises(DatabaseBusyError):
            await database.update_queue_item("q1", {"status": "failed"})
        with pytest.raises(DatabaseBusyError):
            await database.clear_queue()
    stored = await database.get_queue_item("q1")
    assert stored is not None and stored["status"] == "pending"
    assert [item["item_id"] for item in await database.get_queue()] == ["q1"]


async def test_contended_add_returns_503(
    fast_busy_database: Database, enqueue: MagicMock, client: AsyncClient
) -> None:
    resume_id = await _master(fast_busy_database)
    async with client:
        async with fast_busy_database._session() as writer:
            await hold_writer(writer)
            resp = await client.post(
                "/api/v1/jobs/queue",
                json={"resume_id": resume_id, "job_description": JOB_DESCRIPTION},
            )
    assert resp.status_code == 503
    assert resp.headers["retry-after"] == "1"
    assert await fast_busy_database.get_queue() == []
    enqueue.assert_not_called()


async def test_reset_database_clears_the_queue(isolated_db: Database) -> None:
    await isolated_db.create_queue_item("q1", "r1", "JD one")
    await isolated_db.reset_database()
    assert await isolated_db.get_queue() == []


@pytest.mark.parametrize("cooldown", [-1, 60.5, 86400])
async def test_add_rejects_cooldowns_outside_zero_to_sixty_seconds(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient, cooldown: float
) -> None:
    resume_id = await _master(isolated_db)
    async with client:
        resp = await client.post(
            "/api/v1/jobs/queue",
            json={
                "resume_id": resume_id,
                "job_description": JOB_DESCRIPTION,
                "rate_limit_seconds": cooldown,
            },
        )
    assert resp.status_code == 422
    assert await isolated_db.get_queue() == []
    enqueue.assert_not_called()


@pytest.mark.parametrize("cooldown", ["1e400", "Infinity", "NaN"])
async def test_add_never_queues_a_non_finite_cooldown(
    isolated_db: Database, enqueue: MagicMock, cooldown: str
) -> None:
    resume_id = await _master(isolated_db)
    body = json.dumps({"resume_id": resume_id, "job_description": JOB_DESCRIPTION})
    # Python's JSON parser accepts these; validation must still refuse them.
    # (FastAPI then cannot echo the non-finite input in its 422 body.)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/jobs/queue",
            content=body[:-1] + f', "rate_limit_seconds": {cooldown}}}',
            headers={"content-type": "application/json"},
        )
    assert resp.status_code != 200
    assert await isolated_db.get_queue() == []
    enqueue.assert_not_called()


@pytest.mark.parametrize("cooldown", [0, 60])
async def test_add_accepts_cooldown_bounds(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient, cooldown: float
) -> None:
    resume_id = await _master(isolated_db)
    async with client:
        resp = await client.post(
            "/api/v1/jobs/queue",
            json={
                "resume_id": resume_id,
                "job_description": JOB_DESCRIPTION,
                "rate_limit_seconds": cooldown,
            },
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["rate_limit_seconds"] == cooldown


async def test_add_rejects_an_oversized_job_description_before_queueing(
    isolated_db: Database, enqueue: MagicMock, client: AsyncClient
) -> None:
    from app.ai_limits import MAX_JOB_CHARACTERS

    resume_id = await _master(isolated_db)
    async with client:
        resp = await client.post(
            "/api/v1/jobs/queue",
            json={
                "resume_id": resume_id,
                "job_description": "x" * (MAX_JOB_CHARACTERS + 1),
            },
        )
    assert resp.status_code == 422
    assert await isolated_db.get_queue() == []
    enqueue.assert_not_called()


async def test_the_item_being_tailored_is_neither_deleted_nor_cleared(
    isolated_db: Database, client: AsyncClient
) -> None:
    await isolated_db.create_queue_item("busy", "r1", "JD one")
    await isolated_db.update_queue_item("busy", {"status": "processing"})
    await isolated_db.create_queue_item("waiting", "r1", "JD two")
    async with client:
        refused = await client.delete("/api/v1/jobs/queue/busy")
        cleared = await client.delete("/api/v1/jobs/queue")
    assert refused.status_code == 409
    assert cleared.json() == {"cleared_count": 1}
    assert [item["item_id"] for item in await isolated_db.get_queue()] == ["busy"]


async def test_clear_is_scoped_to_one_master_resume(
    isolated_db: Database, client: AsyncClient
) -> None:
    await isolated_db.create_queue_item("mine-done", "r1", "JD one")
    await isolated_db.update_queue_item("mine-done", {"status": "completed"})
    await isolated_db.create_queue_item("mine-waiting", "r1", "JD two")
    await isolated_db.create_queue_item("theirs-done", "r2", "JD three")
    await isolated_db.update_queue_item("theirs-done", {"status": "completed"})
    async with client:
        completed = await client.delete(
            "/api/v1/jobs/queue", params={"status": "completed", "resume_id": "r1"}
        )
        everything = await client.delete(
            "/api/v1/jobs/queue", params={"resume_id": "r1"}
        )
    assert completed.json() == {"cleared_count": 1}
    assert everything.json() == {"cleared_count": 1}
    assert [item["item_id"] for item in await isolated_db.get_queue()] == [
        "theirs-done"
    ]


async def _queued(client: AsyncClient, database: Database) -> str:
    resp = await client.post(
        "/api/v1/jobs/queue",
        json={"resume_id": await _master(database), "job_description": JOB_DESCRIPTION},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["item_id"]


async def test_retry_puts_a_failed_job_back_in_line_as_it_was_queued(
    client: AsyncClient, isolated_db: Database, enqueue: MagicMock
) -> None:
    async with client:
        item_id = await _queued(client, isolated_db)
        await isolated_db.update_queue_item(
            item_id, {"status": "failed", "error": "model_auth", "job_id": "job-1"}
        )
        enqueue.reset_mock()

        resp = await client.post(f"/api/v1/jobs/queue/{item_id}/retry")

    assert resp.status_code == 200, resp.text
    assert (resp.json()["status"], resp.json()["error"]) == ("pending", None)
    item = await isolated_db.get_queue_item(item_id)
    assert item is not None
    # The job already saved for it is reused, so a retry never tailors twice.
    assert (item["status"], item["error"], item["job_id"]) == ("pending", None, "job-1")
    assert item["job_description"] == JOB_DESCRIPTION
    enqueue.assert_called_once()


@pytest.mark.parametrize("status", ["pending", "processing", "completed"])
async def test_retry_refuses_a_job_that_has_not_failed(
    client: AsyncClient, isolated_db: Database, enqueue: MagicMock, status: str
) -> None:
    async with client:
        item_id = await _queued(client, isolated_db)
        await isolated_db.update_queue_item(item_id, {"status": status})
        enqueue.reset_mock()

        resp = await client.post(f"/api/v1/jobs/queue/{item_id}/retry")

    assert resp.status_code == 409
    item = await isolated_db.get_queue_item(item_id)
    assert item is not None and item["status"] == status
    enqueue.assert_not_called()


async def test_retry_of_a_removed_job_is_not_found(
    client: AsyncClient, isolated_db: Database, enqueue: MagicMock
) -> None:
    async with client:
        resp = await client.post("/api/v1/jobs/queue/gone/retry")

    assert resp.status_code == 404
    enqueue.assert_not_called()
