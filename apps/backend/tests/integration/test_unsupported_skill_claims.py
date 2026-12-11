"""A job skill the resume lacks never reaches the summary or a bullet.

``apply_diffs`` refuses such a rewrite in the first step. The keyword pass and
the writing loop write after it, so both tailoring paths check the finished
text against the text that first step left. Real routers and a real temp
database; every LLM boundary is mocked.
"""

import copy
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import db
from app.main import app
from app.schemas.refinement import RefinementResult
from app.services.improver import restore_unsupported_skill_claims
from app.services.tailoring import execute_tailoring_pipeline

MISSING = ["Kubernetes", "React"]
BULLET = "Led migration from monolith to microservices architecture"
CLAIM = "Led migration from monolith to microservices architecture on Kubernetes"


class TestRestoreUnsupportedSkillClaims:
    def test_a_bullet_that_now_names_a_missing_skill_goes_back(
        self, sample_resume: dict[str, Any]
    ) -> None:
        written = copy.deepcopy(sample_resume)
        written["workExperience"][0]["description"][1] = CLAIM
        written["workExperience"][0]["description"][2] = "Mentored 3 junior engineers"

        result = restore_unsupported_skill_claims(sample_resume, written, MISSING)

        assert result["workExperience"][0]["description"] == [
            sample_resume["workExperience"][0]["description"][0],
            BULLET,
            # A rewrite that names no missing skill stays.
            "Mentored 3 junior engineers",
        ]
        assert written["workExperience"][0]["description"][1] == CLAIM

    def test_the_summary_and_a_project_bullet_go_back(
        self, sample_resume: dict[str, Any]
    ) -> None:
        written = copy.deepcopy(sample_resume)
        written["summary"] = "Backend engineer with 6 years of Python and React."
        written["personalProjects"][0]["description"][0] = "React CLI for API clients"

        result = restore_unsupported_skill_claims(sample_resume, written, MISSING)

        assert result["summary"] == sample_resume["summary"]
        assert result["personalProjects"] == sample_resume["personalProjects"]

    def test_an_education_description_goes_back(
        self, sample_resume: dict[str, Any]
    ) -> None:
        written = copy.deepcopy(sample_resume)
        written["education"][0]["description"] = "Graduated with honors; React thesis"

        result = restore_unsupported_skill_claims(sample_resume, written, MISSING)

        assert result["education"] == sample_resume["education"]

    def test_a_split_bullet_restores_the_whole_entry(
        self, sample_resume: dict[str, Any]
    ) -> None:
        """Rows no longer line up, so the entry's rows and their styles go back."""
        trusted = copy.deepcopy(sample_resume)
        trusted["workExperience"][0]["descriptionStyles"] = ["bullet"] * 3
        written = copy.deepcopy(trusted)
        written["workExperience"][0]["description"] = [
            "Built REST APIs serving 50K requests/day",
            "Used Python and FastAPI on Kubernetes",
            BULLET,
            "Mentored 3 junior developers on backend best practices",
        ]
        written["workExperience"][0]["descriptionStyles"] = ["bullet"] * 4

        result = restore_unsupported_skill_claims(trusted, written, MISSING)

        assert result["workExperience"][0] == trusted["workExperience"][0]

    def test_a_skill_the_trusted_text_already_named_is_not_a_new_claim(
        self, sample_resume: dict[str, Any]
    ) -> None:
        trusted = copy.deepcopy(sample_resume)
        trusted["workExperience"][0]["description"][1] = CLAIM
        written = copy.deepcopy(trusted)
        written["workExperience"][0]["description"][1] = (
            "Moved the monolith to microservices on Kubernetes"
        )

        assert restore_unsupported_skill_claims(trusted, written, MISSING) == written

    def test_the_skills_list_is_left_alone(self, sample_resume: dict[str, Any]) -> None:
        written = copy.deepcopy(sample_resume)
        written["additional"]["technicalSkills"].append("Kubernetes")

        assert (
            restore_unsupported_skill_claims(sample_resume, written, MISSING) == written
        )

    def test_whole_terms_only(self, sample_resume: dict[str, Any]) -> None:
        written = copy.deepcopy(sample_resume)
        written["workExperience"][0]["description"][1] = (
            "Led a reactive migration from monolith to microservices"
        )

        assert (
            restore_unsupported_skill_claims(sample_resume, written, MISSING) == written
        )


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _master_and_job(sample_resume: dict[str, Any]) -> tuple[str, str]:
    with (
        patch(
            "app.routers.resumes.parse_document",
            new_callable=AsyncMock,
            return_value="# Jane Doe\n",
        ),
        patch(
            "app.routers.resumes.parse_resume_to_json",
            new_callable=AsyncMock,
            return_value=copy.deepcopy(sample_resume),
        ),
    ):
        async with _client() as client:
            upload = await client.post(
                "/api/v1/resumes/upload",
                files={"file": ("resume.pdf", b"%PDF-1.4 fake", "application/pdf")},
            )
    assert upload.status_code == 200, upload.text
    async with _client() as client:
        job = await client.post(
            "/api/v1/jobs/upload",
            json={
                "job_descriptions": [
                    "Senior backend engineer. Python, FastAPI, microservices and "
                    "Kubernetes. Lead platform migrations and mentor engineers."
                ]
            },
        )
    assert job.status_code == 200, job.text
    return upload.json()["resume_id"], job.json()["job_id"][0]


async def _keyword_pass_claims_kubernetes(
    initial_tailored: dict[str, Any], **_: Any
) -> RefinementResult:
    """The keyword writer restores a supported keyword and adds a claim with it."""
    refined = copy.deepcopy(initial_tailored)
    refined["workExperience"][0]["description"][1] = CLAIM
    return RefinementResult(refined_data=refined, passes_completed=1)


def _tailor_mocks(refine: Any) -> list[Any]:
    return [
        patch(
            "app.services.tailoring.extract_job_keywords",
            new_callable=AsyncMock,
            return_value={
                "keywords": ["microservices"],
                "required_skills": ["Python", "Kubernetes"],
            },
        ),
        patch(
            "app.services.tailoring.generate_skill_target_plan",
            new_callable=AsyncMock,
            return_value={"accepted": [], "rejected": []},
        ),
        patch(
            "app.services.tailoring.generate_resume_diffs",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(changes=[]),
        ),
        patch("app.services.tailoring.refine_resume", side_effect=refine),
        patch(
            "app.services.tailoring.generate_resume_title",
            new_callable=AsyncMock,
            return_value="Backend Engineer - Acme",
        ),
        # The writing loop finds nothing to rewrite.
        patch(
            "app.services.writing_loop.complete_json",
            new_callable=AsyncMock,
            return_value={"bullets": []},
        ),
    ]


@pytest.fixture
def tailoring_with_a_claiming_keyword_pass() -> Any:
    mocks = _tailor_mocks(_keyword_pass_claims_kubernetes)
    for mock in mocks:
        mock.start()
    yield
    for mock in mocks:
        mock.stop()


async def test_the_preview_drops_a_claim_the_keyword_pass_added(
    isolated_db: Any,
    sample_resume: dict[str, Any],
    tailoring_with_a_claiming_keyword_pass: Any,
) -> None:
    resume_id, job_id = await _master_and_job(sample_resume)

    async with _client() as client:
        resp = await client.post(
            "/api/v1/resumes/improve/preview",
            json={"resume_id": resume_id, "job_id": job_id, "prompt_id": "keywords"},
        )

    assert resp.status_code == 200, resp.text
    bullets = resp.json()["data"]["resume_preview"]["workExperience"][0]["description"]
    assert bullets[1] == BULLET


async def test_the_queue_pipeline_drops_a_claim_the_keyword_pass_added(
    isolated_db: Any,
    sample_resume: dict[str, Any],
    tailoring_with_a_claiming_keyword_pass: Any,
) -> None:
    resume_id, job_id = await _master_and_job(sample_resume)

    _, improved_data, *_ = await execute_tailoring_pipeline(
        resume_id=resume_id, job_id=job_id, prompt_id="keywords"
    )

    assert improved_data["workExperience"][0]["description"][1] == BULLET


async def test_a_skill_the_master_names_may_still_be_written_in(
    isolated_db: Any, sample_resume: dict[str, Any]
) -> None:
    """The keyword pass exists to restore what the master resume has."""
    master = copy.deepcopy(sample_resume)
    master["workExperience"][0]["description"][0] += " on Kubernetes"
    master_id, job_id = await _master_and_job(master)
    # A resume made from that master, which no longer names Kubernetes.
    tailored = await db.create_resume(
        content=json.dumps(sample_resume),
        content_type="json",
        parent_id=master_id,
        processed_data=copy.deepcopy(sample_resume),
        processing_status="ready",
    )

    mocks = _tailor_mocks(_keyword_pass_claims_kubernetes)
    for mock in mocks:
        mock.start()
    try:
        _, improved_data, *_ = await execute_tailoring_pipeline(
            resume_id=tailored["resume_id"], job_id=job_id, prompt_id="keywords"
        )
    finally:
        for mock in mocks:
            mock.stop()

    assert improved_data["workExperience"][0]["description"][1] == CLAIM
