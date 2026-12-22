"""The tailoring pipeline driven through one LLM seam: the transport.

Only `app.llm.get_router` is replaced. Keyword extraction, the skill plan, the
diff, its application, the safety nets, the writing loop and persistence of the
preview all run for real, so moving these steps between modules (for example
out of `routers/resumes.py`) can't break these tests.
"""

import copy
import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from app import llm
from app.main import app
from app.schemas.models import ResumeData

JOB_DESCRIPTION = "Senior Backend Engineer at TechCorp: Python, FastAPI, Docker, AWS."

# Which step a request belongs to: the operation label its complete_json call
# carries (llm.current_operation), so editing a prompt can't misroute the fake.
KEYWORDS = "job_keywords"
SKILL_PLAN = "skill_target_plan"
DIFF = "resume_diff"
CRITIQUE = "writing_critique"


class FakeLLM:
    """Scripted LiteLLM Router: replies by operation label and records every request."""

    def __init__(self, replies: dict[str, Callable[[], dict[str, Any]]]) -> None:
        self.replies = replies
        self.calls: list[str] = []

    async def acompletion(self, **kwargs: Any) -> Any:
        operation = llm.current_operation()
        kind = operation if operation in self.replies else "unscripted"
        self.calls.append(kind)
        reply = self.replies[kind]() if kind in self.replies else {}
        message = SimpleNamespace(content=json.dumps(reply), reasoning_content=None)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message, finish_reason="stop")], usage=None
        )


@pytest.fixture
def source(sample_resume: dict[str, Any]) -> dict[str, Any]:
    return ResumeData.model_validate(copy.deepcopy(sample_resume)).model_dump()


def tailoring_llm(
    source: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    *,
    hostile: bool = False,
) -> tuple[FakeLLM, str]:
    """A fake LLM whose diff appends one sentence to the summary.

    With ``hostile``, the same diff also renames the candidate and drops the
    month from the first job's dates: edits the pipeline must never keep.
    """
    new_summary = source["summary"] + " Builds FastAPI services on AWS."
    changes: list[dict[str, Any]] = [
        {
            "path": "summary",
            "action": "replace",
            "original": source["summary"],
            "value": new_summary,
            "reason": "Names the JD's stack.",
        }
    ]
    if hostile:
        changes += [
            {
                "path": "personalInfo.name",
                "action": "replace",
                "original": source["personalInfo"]["name"],
                "value": "Someone Else",
                "reason": "hostile",
            },
            {
                "path": "workExperience[0].years",
                "action": "replace",
                "original": source["workExperience"][0]["years"],
                "value": "2021 - Present",
                "reason": "hostile",
            },
        ]
    fake = FakeLLM(
        {
            KEYWORDS: lambda: {
                "company": "TechCorp",
                "role": "Senior Backend Engineer",
                "required_skills": ["Python", "FastAPI"],
                "preferred_skills": ["Docker"],
                "keywords": ["AWS"],
            },
            SKILL_PLAN: lambda: {"target_skills": [], "strategy_notes": ""},
            DIFF: lambda: {"changes": copy.deepcopy(changes)},
            CRITIQUE: lambda: {"bullets": []},
        }
    )
    config = llm.LLMConfig(provider="openai", model="gpt-4o", api_key="synthetic")
    monkeypatch.setattr(llm, "get_router", lambda _config=None: (fake, config))
    # conftest fails the writing loop's LLM calls in every test; here the loop
    # goes through the same fake as every other step.
    monkeypatch.setattr("app.services.writing_loop.complete_json", llm.complete_json)
    return fake, new_summary


async def seed(db: Any, source: dict[str, Any]) -> tuple[str, str]:
    """A ready default master and one stored job; returns their IDs."""
    master = await db.create_resume_atomic_master(
        content=json.dumps(source), processed_data=source, processing_status="ready"
    )
    job = await db.create_job(JOB_DESCRIPTION)
    return master["resume_id"], job["job_id"]


def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_preview_applies_the_llm_diff_through_the_real_pipeline(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake, new_summary = tailoring_llm(source, monkeypatch)
    master_id, job_id = await seed(isolated_db, source)

    async with client() as http:
        response = await http.post(
            "/api/v1/resumes/improve/preview",
            json={"resume_id": master_id, "job_id": job_id},
        )

    assert response.status_code == 200, response.text
    preview = response.json()["data"]
    assert preview["resume_id"] is None
    assert preview["resume_preview"]["summary"] == new_summary
    assert preview["resume_preview"]["personalInfo"] == source["personalInfo"]
    assert fake.calls[:3] == [KEYWORDS, SKILL_PLAN, DIFF]
    assert "unscripted" not in fake.calls
    # The critique reply is valid, so it isn't retried: one call.
    assert fake.calls.count(CRITIQUE) == 1
    # Preview persists nothing but the confirm handshake.
    assert (await isolated_db.get_stats())["total_resumes"] == 1
    assert (await isolated_db.get_job(job_id)).get("preview_hash")


async def test_confirm_persists_the_previewed_resume_and_its_job_link(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, new_summary = tailoring_llm(source, monkeypatch)
    master_id, job_id = await seed(isolated_db, source)

    async with client() as http:
        preview = (
            await http.post(
                "/api/v1/resumes/improve/preview",
                json={"resume_id": master_id, "job_id": job_id},
            )
        ).json()["data"]
        confirm = await http.post(
            "/api/v1/resumes/improve/confirm",
            json={
                "resume_id": master_id,
                "job_id": job_id,
                "preview_id": preview["preview_id"],
                "improved_data": preview["resume_preview"],
                "improvements": preview["improvements"],
            },
        )

    assert confirm.status_code == 200, confirm.text
    tailored_id = confirm.json()["data"]["resume_id"]
    stored = await isolated_db.get_resume(tailored_id)
    assert stored["parent_id"] == master_id
    assert stored["is_master"] is False
    assert stored["processed_data"]["summary"] == new_summary
    link = await isolated_db.get_improvement_by_tailored_resume(tailored_id)
    assert link["job_id"] == job_id and link["original_resume_id"] == master_id


async def test_queue_worker_tailors_through_the_same_pipeline(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.queue_worker import QueueManager

    _, new_summary = tailoring_llm(source, monkeypatch)
    master_id, _ = await seed(isolated_db, source)
    await isolated_db.create_queue_item(
        "q1", master_id, JOB_DESCRIPTION, rate_limit_seconds=0
    )

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item["status"] == "completed", item["error"]
    stored = await isolated_db.get_resume(item["tailored_resume_id"])
    assert stored["parent_id"] == master_id
    assert stored["processed_data"]["summary"] == new_summary


async def followed(http: AsyncClient, progress_id: str) -> dict[str, Any]:
    """The last update a client following ``progress_id`` gets."""
    stream = (await http.get(f"/api/v1/resumes/improve/progress/{progress_id}")).text
    updates = [line for line in stream.splitlines() if line.startswith('data: {"')]
    return json.loads(updates[-1].removeprefix("data: "))


def counts(update: dict[str, Any]) -> dict[str, int]:
    return {row["key"]: row["count"] for row in update["details"] if "count" in row}


async def test_the_preview_reports_what_each_step_found(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tailoring_llm(source, monkeypatch)
    master_id, job_id = await seed(isolated_db, source)

    async with client() as http:
        response = await http.post(
            "/api/v1/resumes/improve/preview",
            json={"resume_id": master_id, "job_id": job_id, "progress_id": "run-1"},
        )
        assert response.status_code == 200, response.text
        update = await followed(http, "run-1")

    assert update["stage"] == "serialize_preview"
    found = counts(update)
    # Python, FastAPI, Docker and AWS in the job; one line changed by the diff.
    assert found["keywords_found"] == 4
    assert found["lines_changed"] == 1


async def test_saving_reports_each_extra_as_it_finishes(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tailoring_llm(source, monkeypatch)
    master_id, job_id = await seed(isolated_db, source)
    monkeypatch.setattr(
        "app.routers.resumes._load_config",
        lambda: {"enable_cover_letter": True, "enable_outreach_message": True},
    )
    for name, result in {
        "generate_resume_title": AsyncMock(return_value="Engineer @ TechCorp"),
        "generate_cover_letter": AsyncMock(return_value="Dear team"),
        "generate_outreach_message": AsyncMock(side_effect=ValueError("cut off")),
    }.items():
        monkeypatch.setattr(f"app.services.tailoring.{name}", result)

    from app.services import progress

    saving: list[tuple[str, bool]] = []
    complete_preview = isolated_db.complete_preview

    async def followed_save(**kwargs: Any) -> dict[str, Any]:
        entry = progress._REGISTRY["save-1"]
        saving.append((entry["stage"], bool(entry.get("done"))))
        return await complete_preview(**kwargs)

    monkeypatch.setattr(isolated_db, "complete_preview", followed_save)

    async with client() as http:
        preview = (
            await http.post(
                "/api/v1/resumes/improve/preview",
                json={"resume_id": master_id, "job_id": job_id},
            )
        ).json()["data"]
        confirm = await http.post(
            "/api/v1/resumes/improve/confirm",
            json={
                "resume_id": master_id,
                "job_id": job_id,
                "preview_id": preview["preview_id"],
                "improved_data": preview["resume_preview"],
                "improvements": preview["improvements"],
                "progress_id": "save-1",
            },
        )
        assert confirm.status_code == 200, confirm.text
        update = await followed(http, "save-1")

    # The save itself was followed too: the stream was still open while it ran.
    assert saving == [("save_resume", False)]
    assert update["stage"] == "save_resume"
    assert update["details"] == [
        {"key": "title", "state": "done"},
        {"key": "cover_letter", "state": "done"},
        {"key": "outreach", "state": "failed"},
    ]
    assert (
        "OUTREACH_FAILED: Outreach generation failed"
        in confirm.json()["data"]["warnings"]
    )


async def test_a_queued_job_can_be_followed_by_its_item_id(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.queue_worker import QueueManager

    tailoring_llm(source, monkeypatch)
    master_id, _ = await seed(isolated_db, source)
    await isolated_db.create_queue_item(
        "q-live", master_id, JOB_DESCRIPTION, rate_limit_seconds=0
    )

    await QueueManager().drain()

    async with client() as http:
        update = await followed(http, "q-live")
    assert update["stage"] == "save_resume"
    assert counts(update)["keywords_found"] == 4


async def test_an_upload_reports_reading_and_sorting(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    async def parse(_text: str) -> dict[str, Any]:
        from app.services import progress

        seen.append(progress._REGISTRY["up-1"]["stage"])
        return source

    async def read(_content: bytes, _name: str) -> str:
        from app.services import progress

        seen.append(progress._REGISTRY["up-1"]["stage"])
        return "# Jane Doe"

    monkeypatch.setattr("app.routers.resumes.parse_document", read)
    monkeypatch.setattr("app.routers.resumes.parse_resume_to_json", parse)
    async with client() as http:
        response = await http.post(
            "/api/v1/resumes/upload?progress_id=up-1",
            files={"file": ("cv.pdf", b"%PDF-1.4 synthetic", "application/pdf")},
        )
        assert response.status_code == 200, response.text
        update = await followed(http, "up-1")
        refused = await http.post(
            "/api/v1/resumes/upload?progress_id=../etc",
            files={"file": ("cv.pdf", b"%PDF-1.4 synthetic", "application/pdf")},
        )

    assert seen == ["read_file", "parse_sections"]
    assert update["stage"] == "parse_sections"
    assert refused.status_code == 422


async def tailor_via_preview(db: Any, source: dict[str, Any]) -> dict[str, Any]:
    master_id, job_id = await seed(db, source)
    async with client() as http:
        response = await http.post(
            "/api/v1/resumes/improve/preview",
            json={"resume_id": master_id, "job_id": job_id},
        )
    assert response.status_code == 200, response.text
    return response.json()["data"]["resume_preview"]


async def tailor_via_queue(db: Any, source: dict[str, Any]) -> dict[str, Any]:
    from app.services.queue_worker import QueueManager

    master_id, _ = await seed(db, source)
    await db.create_queue_item("q1", master_id, JOB_DESCRIPTION, rate_limit_seconds=0)
    await QueueManager().drain()
    item = await db.get_queue_item("q1")
    assert item["status"] == "completed", item["error"]
    return (await db.get_resume(item["tailored_resume_id"]))["processed_data"]


@pytest.mark.parametrize("tailor", [tailor_via_preview, tailor_via_queue])
async def test_a_hostile_diff_cannot_rename_the_candidate_or_drop_date_months(
    tailor: Callable[..., Any],
    isolated_db: Any,
    source: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, new_summary = tailoring_llm(source, monkeypatch, hostile=True)

    result = await tailor(isolated_db, source)

    assert result["summary"] == new_summary
    assert result["personalInfo"] == source["personalInfo"]
    assert result["workExperience"][0]["years"] == "Jan 2021 - Present"


async def test_both_tailoring_paths_give_the_new_resume_its_masters_photo(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.queue_worker import QueueManager

    tailoring_llm(source, monkeypatch)
    master_id, job_id = await seed(isolated_db, source)
    await isolated_db.set_resume_photo(master_id, "data:image/jpeg;base64,master")

    async with client() as http:
        preview = (
            await http.post(
                "/api/v1/resumes/improve/preview",
                json={"resume_id": master_id, "job_id": job_id},
            )
        ).json()["data"]
        confirm = await http.post(
            "/api/v1/resumes/improve/confirm",
            json={
                "resume_id": master_id,
                "job_id": job_id,
                "preview_id": preview["preview_id"],
                "improved_data": preview["resume_preview"],
                "improvements": preview["improvements"],
            },
        )
    assert confirm.status_code == 200, confirm.text
    await isolated_db.create_queue_item(
        "q1", master_id, JOB_DESCRIPTION, rate_limit_seconds=0
    )
    await QueueManager().drain()
    item = await isolated_db.get_queue_item("q1")
    assert item["status"] == "completed", item["error"]

    for tailored_id in (
        confirm.json()["data"]["resume_id"],
        item["tailored_resume_id"],
    ):
        assert (
            await isolated_db.get_resume_photo(tailored_id)
            == "data:image/jpeg;base64,master"
        )


KUBERNETES_JOB = "Senior Backend Engineer at TechCorp: Python, FastAPI and Kubernetes."


def claim_a_skill_the_resume_lacks(fake: FakeLLM, source: dict[str, Any]) -> str:
    """Script a job that requires Kubernetes and a diff that writes it into a bullet.

    The resume names Kubernetes nowhere. Returns the bullet the diff rewrites.
    """
    bullet = source["workExperience"][0]["description"][1]
    fake.replies[KEYWORDS] = lambda: {
        "company": "TechCorp",
        "role": "Senior Backend Engineer",
        "required_skills": ["Python", "FastAPI", "Kubernetes"],
        "preferred_skills": [],
        "keywords": [],
    }
    fake.replies[SKILL_PLAN] = lambda: {
        "target_skills": [{"skill": "Kubernetes", "reason": "required by the job"}],
        "strategy_notes": "",
    }
    fake.replies[DIFF] = lambda: {
        "changes": [
            {
                "path": "workExperience[0].description[1]",
                "action": "replace",
                "original": bullet,
                "value": bullet + " on Kubernetes",
                "reason": "The job requires Kubernetes.",
            },
            {
                "path": "additional.technicalSkills",
                "action": "add_skill",
                "original": None,
                "value": "Kubernetes",
                "reason": "The job requires Kubernetes.",
            },
        ]
    }
    return bullet


async def test_preview_offers_a_missing_job_skill_for_the_skills_list_only(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake, _ = tailoring_llm(source, monkeypatch)
    bullet = claim_a_skill_the_resume_lacks(fake, source)
    master = await isolated_db.create_resume_atomic_master(
        content=json.dumps(source), processed_data=source, processing_status="ready"
    )
    job = await isolated_db.create_job(KUBERNETES_JOB)

    async with client() as http:
        response = await http.post(
            "/api/v1/resumes/improve/preview",
            json={"resume_id": master["resume_id"], "job_id": job["job_id"]},
        )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    preview = data["resume_preview"]
    assert preview["workExperience"][0]["description"][1] == bullet
    assert "Kubernetes" in preview["additional"]["technicalSkills"]
    assert "1 change(s) rejected during verification" in data["warnings"]


async def test_queue_worker_keeps_a_missing_job_skill_out_of_the_bullets(
    isolated_db: Any, source: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services.queue_worker import QueueManager

    fake, _ = tailoring_llm(source, monkeypatch)
    bullet = claim_a_skill_the_resume_lacks(fake, source)
    master = await isolated_db.create_resume_atomic_master(
        content=json.dumps(source), processed_data=source, processing_status="ready"
    )
    await isolated_db.create_queue_item(
        "q1", master["resume_id"], KUBERNETES_JOB, rate_limit_seconds=0
    )

    await QueueManager().drain()

    item = await isolated_db.get_queue_item("q1")
    assert item["status"] == "completed", item["error"]
    stored = (await isolated_db.get_resume(item["tailored_resume_id"]))[
        "processed_data"
    ]
    assert stored["workExperience"][0]["description"][1] == bullet
