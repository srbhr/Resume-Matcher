"""A queued job keeps the Tailor page's page limit and bullets per role.

Through the real route, worker and tailoring pipeline (the model calls are
stubbed): the saved tailored resume is checked, not the arguments, because a
step handed the full master could put the dropped bullets back.
"""

import json
from collections.abc import AsyncIterator
from contextlib import ExitStack
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import Database
from app.main import app
from app.schemas.models import ImproveDiffResult, ResumeData
from app.services import tailor_selection
from app.services.queue_worker import QueueManager

WORK_BULLETS = [
    "Reduced checkout latency by profiling hot database queries",
    "Designed the event pipeline that feeds the analytics warehouse",
    "Organised weekly reading groups for the platform team",
    "Migrated the billing service from cron jobs to a queue",
    "Wrote runbooks covering the on-call escalation paths",
    "Introduced contract tests between the API and its consumers",
]
# Highest scores first: bullets 1, 3, 5, then 0.
SCORES = {
    ("workExperience", 0, i): float(s) for i, s in enumerate([40, 90, 20, 80, 30, 70])
}
TOP_THREE = [WORK_BULLETS[i] for i in (1, 3, 5)]


def _master_data() -> dict[str, Any]:
    return ResumeData.model_validate(
        {
            "personalInfo": {"name": "Jane Doe", "email": "jane@example.com"},
            "summary": "Backend engineer building reliable Python services.",
            "workExperience": [
                {
                    "id": 1,
                    "title": "Senior Backend Engineer",
                    "company": "Acme Corp",
                    "years": "Jan 2021 - Present",
                    "description": WORK_BULLETS,
                }
            ],
            "additional": {"technicalSkills": ["Python", "Kubernetes"]},
        }
    ).model_dump()


@pytest.fixture
async def master(isolated_db: Database) -> dict[str, Any]:
    data = _master_data()
    return await isolated_db.create_resume_atomic_master(
        content=json.dumps(data),
        content_type="json",
        filename="master.json",
        processed_data=data,
        processing_status="ready",
    )


@pytest.fixture
async def client(isolated_db: Database) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest.fixture(autouse=True)
def model_calls(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Stub every model call; with no diff and no refinement, tailored == source."""
    score_bullets = AsyncMock(return_value=(SCORES, "llm"))
    monkeypatch.setattr(tailor_selection, "score_bullets", score_bullets)
    stubs = {
        "extract_job_keywords": AsyncMock(
            return_value={
                "keywords": ["Python"],
                "required_skills": [],
                "preferred_skills": [],
            }
        ),
        "generate_resume_diffs": AsyncMock(return_value=ImproveDiffResult(changes=[])),
        "refine_resume": AsyncMock(side_effect=RuntimeError("no refinement in tests")),
        "generate_resume_title": AsyncMock(return_value="Backend Engineer - Example"),
    }
    with ExitStack() as stack:
        for name, stub in stubs.items():
            stack.enter_context(patch(f"app.services.tailoring.{name}", stub))
        yield score_bullets


async def _queue_and_run(
    client: AsyncClient, isolated_db: Database, master: dict[str, Any], **options: Any
) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/jobs/queue",
        json={
            "resume_id": master["resume_id"],
            "job_description": "Backend Engineer at Example: Python and Kubernetes",
            "rate_limit_seconds": 0,
            **options,
        },
    )
    assert res.status_code == 200, res.text
    await QueueManager().drain()
    item = await isolated_db.get_queue_item(res.json()["item_id"])
    assert item is not None and item["status"] == "completed", item
    saved = await isolated_db.get_resume(item["tailored_resume_id"])
    assert saved is not None
    return saved


def _bullets(resume: dict[str, Any]) -> list[str]:
    return resume["processed_data"]["workExperience"][0]["description"]


async def test_a_queued_job_keeps_the_most_relevant_bullets_per_role(
    client: AsyncClient, isolated_db: Database, master: dict[str, Any]
) -> None:
    saved = await _queue_and_run(client, isolated_db, master, max_bullets_per_entry=3)

    assert _bullets(saved) == TOP_THREE
    stored_master = await isolated_db.get_resume(master["resume_id"])
    assert stored_master is not None and _bullets(stored_master) == WORK_BULLETS


async def test_a_queued_job_is_fitted_to_its_page_limit(
    client: AsyncClient,
    isolated_db: Database,
    master: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    measured: list[Any] = []

    async def measure(
        data: dict[str, Any], fit: Any, photo_resume_id: str | None = None
    ) -> int:
        measured.append(fit)
        # One page holds four bullets.
        return 1 if len(data["workExperience"][0]["description"]) <= 4 else 2

    monkeypatch.setattr(tailor_selection, "measure_page_count", measure)
    saved = await _queue_and_run(
        client,
        isolated_db,
        master,
        page_fit={"template": "swiss-single", "pageSize": "LETTER"},
        max_pages=1,
    )

    assert len(_bullets(saved)) == 4
    assert set(_bullets(saved)) == {WORK_BULLETS[i] for i in (0, 1, 3, 5)}
    # Measured with the settings the job was queued with.
    assert measured and all(fit.pageSize == "LETTER" for fit in measured)


async def test_a_job_queued_without_options_keeps_every_bullet(
    client: AsyncClient,
    isolated_db: Database,
    master: dict[str, Any],
    model_calls: AsyncMock,
) -> None:
    saved = await _queue_and_run(client, isolated_db, master)

    assert _bullets(saved) == WORK_BULLETS
    model_calls.assert_not_called()


async def test_a_job_that_cannot_fit_says_so_on_its_queue_row(
    client: AsyncClient,
    isolated_db: Database,
    master: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def two_pages(*_args: Any, **_kwargs: Any) -> int:
        return 2

    monkeypatch.setattr(tailor_selection, "measure_page_count", two_pages)
    await _queue_and_run(
        client,
        isolated_db,
        master,
        page_fit={"template": "swiss-single", "pageSize": "A4"},
        max_pages=1,
    )

    [row] = (await client.get("/api/v1/jobs/queue")).json()
    outcome = row["bullet_selection"]
    assert (outcome["page_fit"], outcome["max_pages"]) == ("over", 1)
    assert outcome["bullets_before"] == len(WORK_BULLETS)


async def test_a_job_queued_without_options_has_no_outcome_to_show(
    client: AsyncClient, isolated_db: Database, master: dict[str, Any]
) -> None:
    await _queue_and_run(client, isolated_db, master)

    [row] = (await client.get("/api/v1/jobs/queue")).json()
    assert row["bullet_selection"] is None


async def test_the_one_step_endpoint_honours_the_same_options(
    client: AsyncClient, isolated_db: Database, master: dict[str, Any]
) -> None:
    job = await isolated_db.create_job(
        content="Backend Engineer at Example: Python and Kubernetes",
        resume_id=master["resume_id"],
    )

    res = await client.post(
        "/api/v1/resumes/improve",
        json={
            "resume_id": master["resume_id"],
            "job_id": job["job_id"],
            "max_bullets_per_entry": 3,
        },
    )

    assert res.status_code == 200, res.text
    saved = await isolated_db.get_resume(res.json()["data"]["resume_id"])
    assert saved is not None and _bullets(saved) == TOP_THREE


@pytest.mark.parametrize(
    "options",
    [{"max_bullets_per_entry": 11}, {"max_bullets_per_entry": 0}, {"max_pages": 6}],
)
async def test_out_of_range_options_are_refused(
    client: AsyncClient, master: dict[str, Any], options: dict[str, Any]
) -> None:
    res = await client.post(
        "/api/v1/jobs/queue",
        json={
            "resume_id": master["resume_id"],
            "job_description": "Backend Engineer at Example",
            **options,
        },
    )
    assert res.status_code == 422
