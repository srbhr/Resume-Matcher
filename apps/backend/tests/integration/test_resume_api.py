"""Integration tests for resume CRUD endpoints."""

import copy
import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import Database, ResumeNotFoundError
from app.main import app
from app.schemas import InterviewPrepData
from app.schemas.models import DEFAULT_SECTION_META

SAMPLE_INTERVIEW_PREP = {
    "role_fit_analysis": ["Backend API experience maps to the role."],
    "resume_questions": [
        {
            "question": "How did you design the FastAPI service on your resume?",
            "focus_area": "Backend architecture",
            "suggested_answer_points": ["Discuss the documented API work only."],
        }
    ],
    "project_follow_ups": [
        {
            "question": "What tradeoffs did you make in the resume matcher project?",
            "focus_area": "Project implementation",
            "suggested_answer_points": [
                "Explain real project choices from the resume."
            ],
        }
    ],
    "skill_gaps": [
        {
            "skill": "Kubernetes",
            "why_it_matters": "The job description mentions production deployment.",
            "preparation_suggestion": "Review core concepts without claiming production use.",
        }
    ],
    "talking_points": ["Connect API work to the job's backend requirements."],
}


@pytest.fixture
def client():
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
def mock_resume_record(sample_resume):
    """A resume DB record with all fields."""
    return {
        "resume_id": "res-123",
        "content": "# Jane Doe\nSenior Backend Engineer",
        "content_type": "md",
        "filename": "resume.pdf",
        "is_master": True,
        "parent_id": None,
        "processed_data": sample_resume,
        "processing_status": "ready",
        "cover_letter": None,
        "outreach_message": None,
        "interview_prep": None,
        "title": None,
        "original_markdown": "# Jane Doe\nSenior Backend Engineer",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }


class TestGetResume:
    """GET /api/v1/resumes?resume_id=..."""

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_fetch_existing_resume(self, mock_db, client, mock_resume_record):
        mock_db.get_resume.return_value = mock_resume_record
        async with client:
            resp = await client.get("/api/v1/resumes", params={"resume_id": "res-123"})
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["resume_id"] == "res-123"
        assert data["processed_resume"] is not None
        assert data["processed_resume"]["summary"] != ""
        assert data["interview_prep"] is None

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_invalid_interview_prep_does_not_break_fetch(
        self, mock_db, client, mock_resume_record
    ):
        mock_db.get_resume.return_value = {
            **mock_resume_record,
            "interview_prep": "{not-json",
        }
        async with client:
            resp = await client.get("/api/v1/resumes", params={"resume_id": "res-123"})
        assert resp.status_code == 200
        assert resp.json()["data"]["interview_prep"] is None

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_fetch_nonexistent_returns_404(self, mock_db, client):
        mock_db.get_resume.return_value = None
        async with client:
            resp = await client.get(
                "/api/v1/resumes", params={"resume_id": "nonexistent"}
            )
        assert resp.status_code == 404


class TestListResumes:
    """GET /api/v1/resumes/list"""

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_list_excludes_master_by_default(self, mock_db, client):
        mock_db.list_resumes.return_value = [
            {
                "resume_id": "master",
                "is_master": True,
                "created_at": "2026-01-01",
                "updated_at": "2026-01-01",
            },
            {
                "resume_id": "tailored-1",
                "is_master": False,
                "created_at": "2026-01-02",
                "updated_at": "2026-01-02",
            },
        ]
        async with client:
            resp = await client.get("/api/v1/resumes/list")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["resume_id"] == "tailored-1"

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_list_includes_master_when_requested(self, mock_db, client):
        mock_db.list_resumes.return_value = [
            {
                "resume_id": "master",
                "is_master": True,
                "created_at": "2026-01-01",
                "updated_at": "2026-01-01",
            },
            {
                "resume_id": "tailored-1",
                "is_master": False,
                "created_at": "2026-01-02",
                "updated_at": "2026-01-02",
            },
        ]
        async with client:
            resp = await client.get(
                "/api/v1/resumes/list", params={"include_master": True}
            )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 2


class TestDeleteResume:
    """DELETE /api/v1/resumes/{resume_id}"""

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_delete_existing_resume(self, mock_db, client):
        mock_db.delete_resume.return_value = True
        async with client:
            resp = await client.delete("/api/v1/resumes/res-123")
        assert resp.status_code == 200

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_delete_nonexistent_returns_404(self, mock_db, client):
        mock_db.delete_resume.return_value = False
        async with client:
            resp = await client.delete("/api/v1/resumes/nonexistent")
        assert resp.status_code == 404


class TestUpdateTitle:
    """PATCH /api/v1/resumes/{resume_id}/title"""

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_update_title(self, mock_db, client, mock_resume_record):
        mock_db.get_resume.return_value = mock_resume_record
        mock_db.update_resume.return_value = {
            **mock_resume_record,
            "title": "New Title",
        }
        async with client:
            resp = await client.patch(
                "/api/v1/resumes/res-123/title", json={"title": "New Title"}
            )
        assert resp.status_code == 200

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_update_title_nonexistent_returns_404(self, mock_db, client):
        mock_db.get_resume.return_value = None
        async with client:
            resp = await client.patch(
                "/api/v1/resumes/nonexistent/title", json={"title": "X"}
            )
        assert resp.status_code == 404


class TestUpdateCoverLetter:
    """PATCH /api/v1/resumes/{resume_id}/cover-letter"""

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_update_cover_letter(self, mock_db, client, mock_resume_record):
        mock_db.get_resume.return_value = mock_resume_record
        mock_db.update_resume.return_value = {
            **mock_resume_record,
            "cover_letter": "Dear hiring manager...",
        }
        async with client:
            resp = await client.patch(
                "/api/v1/resumes/res-123/cover-letter",
                json={"content": "Dear hiring manager..."},
            )
        assert resp.status_code == 200


class TestUpdateOutreachMessage:
    """PATCH /api/v1/resumes/{resume_id}/outreach-message"""

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_update_outreach(self, mock_db, client, mock_resume_record):
        mock_db.get_resume.return_value = mock_resume_record
        mock_db.update_resume.return_value = {
            **mock_resume_record,
            "outreach_message": "Hi, I saw your posting...",
        }
        async with client:
            resp = await client.patch(
                "/api/v1/resumes/res-123/outreach-message",
                json={"content": "Hi, I saw your posting..."},
            )
        assert resp.status_code == 200


GENERATED = [
    ("generate-cover-letter", "Cover letter"),
    ("generate-outreach", "Outreach message"),
    ("generate-interview-prep", "Interview preparation"),
]


@pytest.mark.parametrize(("route", "name"), GENERATED)
class TestGenerationSources:
    """What each generate endpoint says when it has nothing to write from."""

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_an_unknown_resume_is_404(self, mock_db, client, route, name):
        mock_db.get_resume.return_value = None

        async with client:
            resp = await client.post(f"/api/v1/resumes/res-123/{route}")

        assert (resp.status_code, resp.json()["detail"]) == (404, "Resume not found")

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_a_master_resume_is_refused_by_name(
        self, mock_db, client, mock_resume_record, route, name
    ):
        mock_db.get_resume.return_value = mock_resume_record

        async with client:
            resp = await client.post(f"/api/v1/resumes/res-123/{route}")

        assert resp.status_code == 400
        assert resp.json()["detail"] == (
            f"{name} can only be generated for tailored resumes. "
            "Please tailor this resume to a job description first."
        )

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_a_resume_with_no_job_link_is_400(
        self, mock_db, client, mock_resume_record, route, name
    ):
        mock_db.get_resume.return_value = {**mock_resume_record, "parent_id": "m-1"}
        mock_db.get_improvement_by_tailored_resume.return_value = None

        async with client:
            resp = await client.post(f"/api/v1/resumes/res-123/{route}")

        assert resp.status_code == 400
        assert resp.json()["detail"] == (
            "No job context found for this resume. "
            "The resume may have been created before job tracking was implemented."
        )

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_a_deleted_job_is_404(
        self, mock_db, client, mock_resume_record, route, name
    ):
        mock_db.get_resume.return_value = {**mock_resume_record, "parent_id": "m-1"}
        mock_db.get_improvement_by_tailored_resume.return_value = {"job_id": "job-1"}
        mock_db.get_job.return_value = None

        async with client:
            resp = await client.post(f"/api/v1/resumes/res-123/{route}")

        assert (resp.status_code, resp.json()["detail"]) == (
            404,
            "The associated job description was not found.",
        )
        mock_db.get_job.assert_awaited_once_with("job-1")

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_a_resume_with_no_parsed_data_is_400(
        self, mock_db, client, mock_resume_record, route, name
    ):
        mock_db.get_resume.return_value = {
            **mock_resume_record,
            "parent_id": "m-1",
            "processed_data": None,
        }
        mock_db.get_improvement_by_tailored_resume.return_value = {"job_id": "job-1"}
        mock_db.get_job.return_value = {"job_id": "job-1", "content": "Need FastAPI"}

        async with client:
            resp = await client.post(f"/api/v1/resumes/res-123/{route}")

        assert (resp.status_code, resp.json()["detail"]) == (
            400,
            "Resume has no processed data. Please re-upload the resume.",
        )


class TestGenerateInterviewPrep:
    """POST /api/v1/resumes/{resume_id}/generate-interview-prep"""

    @patch("app.routers.resumes.get_content_language", return_value="en")
    @patch("app.routers.resumes.generate_interview_prep", new_callable=AsyncMock)
    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_success_saves_structured_json(
        self,
        mock_db,
        mock_generate,
        _mock_language,
        client,
        mock_resume_record,
        sample_resume,
    ):
        tailored = {
            **mock_resume_record,
            "parent_id": "master-1",
            "processed_data": sample_resume,
        }
        mock_db.get_resume.return_value = tailored
        mock_db.get_improvement_by_tailored_resume.return_value = {"job_id": "job-1"}
        mock_db.get_job.return_value = {"job_id": "job-1", "content": "Need FastAPI"}
        mock_generate.return_value = InterviewPrepData.model_validate(
            SAMPLE_INTERVIEW_PREP
        )

        async with client:
            resp = await client.post("/api/v1/resumes/res-123/generate-interview-prep")

        assert resp.status_code == 200
        data = resp.json()
        assert data["message"] == "Interview preparation generated successfully"
        assert (
            data["interview_prep"]["role_fit_analysis"]
            == SAMPLE_INTERVIEW_PREP["role_fit_analysis"]
        )
        mock_generate.assert_awaited_once_with(sample_resume, "Need FastAPI", "en")
        update_payload = mock_db.update_resume.await_args.args[1]
        saved_payload = json.loads(update_payload["interview_prep"])
        assert saved_payload == SAMPLE_INTERVIEW_PREP

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_rejects_non_tailored_resume(
        self, mock_db, client, mock_resume_record
    ):
        mock_db.get_resume.return_value = mock_resume_record

        async with client:
            resp = await client.post("/api/v1/resumes/res-123/generate-interview-prep")

        assert resp.status_code == 400
        assert "tailored resumes" in resp.json()["detail"]

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_rejects_missing_improvement_context(
        self, mock_db, client, mock_resume_record
    ):
        mock_db.get_resume.return_value = {
            **mock_resume_record,
            "parent_id": "master-1",
        }
        mock_db.get_improvement_by_tailored_resume.return_value = None

        async with client:
            resp = await client.post("/api/v1/resumes/res-123/generate-interview-prep")

        assert resp.status_code == 400
        assert "No job context" in resp.json()["detail"]

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_rejects_missing_processed_data(
        self, mock_db, client, mock_resume_record
    ):
        mock_db.get_resume.return_value = {
            **mock_resume_record,
            "parent_id": "master-1",
            "processed_data": None,
        }
        mock_db.get_improvement_by_tailored_resume.return_value = {"job_id": "job-1"}
        mock_db.get_job.return_value = {"job_id": "job-1", "content": "Need FastAPI"}

        async with client:
            resp = await client.post("/api/v1/resumes/res-123/generate-interview-prep")

        assert resp.status_code == 400
        assert "processed data" in resp.json()["detail"]

    @patch("app.routers.resumes.generate_interview_prep", new_callable=AsyncMock)
    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_generation_failure_returns_500(
        self, mock_db, mock_generate, client, mock_resume_record, sample_resume
    ):
        mock_db.get_resume.return_value = {
            **mock_resume_record,
            "parent_id": "master-1",
            "processed_data": sample_resume,
        }
        mock_db.get_improvement_by_tailored_resume.return_value = {"job_id": "job-1"}
        mock_db.get_job.return_value = {"job_id": "job-1", "content": "Need FastAPI"}
        mock_generate.side_effect = RuntimeError("llm failed")

        async with client:
            resp = await client.post("/api/v1/resumes/res-123/generate-interview-prep")

        assert resp.status_code == 500
        assert "Failed to generate interview preparation" in resp.json()["detail"]


class TestRetryProcessing:
    """POST /api/v1/resumes/{resume_id}/retry-processing"""

    @patch("app.routers.resumes.parse_resume_to_json", new_callable=AsyncMock)
    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_retry_successful(
        self,
        mock_db: AsyncMock,
        mock_parse: AsyncMock,
        client: AsyncClient,
        mock_resume_record: dict[str, Any],
        sample_resume: dict[str, Any],
    ) -> None:
        failed_record = {**mock_resume_record, "processing_status": "failed"}
        mock_db.get_resume.return_value = failed_record
        mock_db.claim_resume_processing.return_value = "token-1"
        mock_db.finish_resume_processing.return_value = "committed"
        mock_parse.return_value = sample_resume
        async with client:
            resp = await client.post("/api/v1/resumes/res-123/retry-processing")
        assert resp.status_code == 200
        data = resp.json()
        assert data["processing_status"] == "ready"

    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_retry_not_failed_returns_400(
        self,
        mock_db: AsyncMock,
        client: AsyncClient,
        mock_resume_record: dict[str, Any],
    ) -> None:
        # processing_status is "ready", not "failed"
        mock_db.get_resume.return_value = mock_resume_record
        async with client:
            resp = await client.post("/api/v1/resumes/res-123/retry-processing")
        assert resp.status_code == 400

    @patch("app.routers.resumes.parse_resume_to_json", new_callable=AsyncMock)
    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_retry_empty_legacy_ready_resume(
        self,
        mock_db: AsyncMock,
        mock_parse: AsyncMock,
        client: AsyncClient,
        mock_resume_record: dict[str, Any],
        sample_resume: dict[str, Any],
    ) -> None:
        empty_ready_record = {
            **mock_resume_record,
            "processing_status": "ready",
            "processed_data": {},
        }
        mock_db.get_resume.return_value = empty_ready_record
        mock_db.claim_resume_processing.return_value = "token-1"
        mock_db.finish_resume_processing.return_value = "committed"
        mock_parse.return_value = sample_resume
        async with client:
            resp = await client.post("/api/v1/resumes/res-123/retry-processing")
        assert resp.status_code == 200
        mock_parse.assert_awaited_once_with(empty_ready_record["content"])

    @patch("app.routers.resumes.parse_resume_to_json", new_callable=AsyncMock)
    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_retry_legacy_ready_resume_with_schema_defaults(
        self,
        mock_db: AsyncMock,
        mock_parse: AsyncMock,
        client: AsyncClient,
        mock_resume_record: dict[str, Any],
        sample_resume: dict[str, Any],
    ) -> None:
        legacy_default_record = {
            **mock_resume_record,
            "processing_status": "ready",
            "processed_data": {
                "workExperience": [
                    {
                        "id": 0,
                        "title": "",
                        "company": "",
                        "description": [],
                        "descriptionStyles": [],
                    }
                ],
                "customSections": {
                    "empty": {
                        "sectionType": "itemList",
                        "items": [{"id": 0, "title": "", "description": []}],
                    }
                },
            },
        }
        mock_db.get_resume.return_value = legacy_default_record
        mock_db.claim_resume_processing.return_value = "token-1"
        mock_db.finish_resume_processing.return_value = "committed"
        mock_parse.return_value = sample_resume

        async with client:
            resp = await client.post("/api/v1/resumes/res-123/retry-processing")

        assert resp.status_code == 200
        assert resp.json()["processing_status"] == "ready"
        mock_parse.assert_awaited_once_with(legacy_default_record["content"])
        mock_db.finish_resume_processing.assert_awaited_once_with(
            "res-123",
            "token-1",
            processing_status="ready",
            processed_data=sample_resume,
        )

    @patch("app.routers.resumes.parse_resume_to_json", new_callable=AsyncMock)
    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_retry_returns_404_when_resume_deleted_mid_retry(
        self,
        mock_db: AsyncMock,
        mock_parse: AsyncMock,
        client: AsyncClient,
        mock_resume_record: dict[str, Any],
    ) -> None:
        """A compare-and-set miss for a deleted retry target yields 404."""
        mock_db.get_resume.return_value = {
            **mock_resume_record,
            "processing_status": "failed",
        }
        mock_db.claim_resume_processing.return_value = "token-1"
        mock_parse.side_effect = RuntimeError("llm exploded")
        mock_db.finish_resume_processing.return_value = "missing"

        async with client:
            resp = await client.post("/api/v1/resumes/res-123/retry-processing")

        assert resp.status_code == 404
        assert resp.json()["detail"] == "Resume was deleted during retry."

    @patch("app.routers.resumes.parse_resume_to_json", new_callable=AsyncMock)
    @patch("app.routers.resumes.db", new_callable=AsyncMock)
    async def test_retry_does_not_swallow_unrelated_value_errors(
        self,
        mock_db: AsyncMock,
        mock_parse: AsyncMock,
        client: AsyncClient,
        mock_resume_record: dict[str, Any],
    ) -> None:
        """Only ResumeNotFoundError becomes a 404; other ValueErrors propagate."""
        mock_db.get_resume.return_value = {
            **mock_resume_record,
            "processing_status": "failed",
        }
        mock_db.claim_resume_processing.return_value = "token-1"
        mock_parse.side_effect = RuntimeError("llm exploded")
        mock_db.finish_resume_processing.side_effect = ValueError(
            "Resume not found: res-123"
        )

        with pytest.raises(ValueError, match="Resume not found"):
            async with client:
                await client.post("/api/v1/resumes/res-123/retry-processing")


class TestResumeNotFoundError:
    """app.database.ResumeNotFoundError backward compatibility."""

    def test_is_a_value_error(self):
        """Subclassing ValueError keeps every pre-existing handler working."""
        assert issubclass(ResumeNotFoundError, ValueError)

        caught = False
        try:
            raise ResumeNotFoundError("res-123")
        except ValueError as exc:
            caught = True
            assert isinstance(exc, ResumeNotFoundError)
        assert caught

    def test_carries_the_resume_id(self):
        error = ResumeNotFoundError("res-123")
        assert error.resume_id == "res-123"
        assert "res-123" in str(error)

    async def test_real_update_resume_raises_the_typed_error(self, tmp_path):
        """The real Database.update_resume raises the typed error, not bare ValueError."""
        from app.database import Database

        database = Database(db_path=tmp_path / "typed_error.db")
        try:
            with pytest.raises(ResumeNotFoundError):
                await database.update_resume("does-not-exist", {"title": "X"})
        finally:
            await database.close()


class TestUploadResume:
    """POST /api/v1/resumes/upload"""

    @patch("app.routers.resumes.parse_resume_to_json", new_callable=AsyncMock)
    @patch("app.routers.resumes.parse_document", new_callable=AsyncMock)
    @patch("app.routers.resumes.db")
    async def test_upload_empty_extracted_text_returns_422(
        self, mock_db, mock_parse_document, mock_parse_resume_to_json, client
    ):
        mock_parse_document.return_value = "   "

        async with client:
            resp = await client.post(
                "/api/v1/resumes/upload",
                files={"file": ("resume.pdf", b"fake pdf bytes", "application/pdf")},
            )

        assert resp.status_code == 422
        assert "Could not extract text from the uploaded file" in resp.json()["detail"]
        mock_db.create_resume_atomic_master.assert_not_called()
        mock_parse_resume_to_json.assert_not_called()


def _publications() -> dict[str, Any]:
    return {"sectionType": "itemList", "items": [{"id": 1, "title": "A paper"}]}


class TestCustomSectionMeta:
    """Custom sections stored without usable section metadata (#1012)."""

    async def test_fetch_adds_meta_for_a_parsed_custom_section(
        self, client: AsyncClient, isolated_db: Database
    ) -> None:
        # Parsed uploads store customSections and no sectionMeta.
        resume = await isolated_db.create_resume(
            content="cv",
            processed_data={
                "personalInfo": {"name": "Ada"},
                "customSections": {"publications": _publications()},
            },
            processing_status="ready",
        )

        async with client:
            resp = await client.get(
                "/api/v1/resumes", params={"resume_id": resume["resume_id"]}
            )

        assert resp.status_code == 200
        meta = resp.json()["data"]["processed_resume"]["sectionMeta"]
        custom = [m for m in meta if not m["isDefault"]]
        assert [(m["key"], m["displayName"], m["sectionType"]) for m in custom] == [
            ("publications", "Publications", "itemList")
        ]

    async def test_patch_without_is_default_saves_a_custom_section(
        self, client: AsyncClient, isolated_db: Database
    ) -> None:
        resume = await isolated_db.create_resume(
            content="cv",
            processed_data={"personalInfo": {"name": "Ada"}},
            processing_status="ready",
        )
        publications_meta = {
            "id": "publications",
            "key": "publications",
            "displayName": "Publications",
            "sectionType": "itemList",
            "isVisible": True,
            "order": 6,
        }
        body = {
            "personalInfo": {"name": "Ada"},
            "customSections": {"publications": _publications()},
            "sectionMeta": copy.deepcopy(DEFAULT_SECTION_META) + [publications_meta],
        }

        async with client:
            resp = await client.patch(
                f"/api/v1/resumes/{resume['resume_id']}", json=body
            )

        assert resp.status_code == 200
        stored = await isolated_db.get_resume(resume["resume_id"])
        assert stored is not None
        returned = resp.json()["data"]["processed_resume"]["sectionMeta"]
        for meta in (returned, stored["processed_data"]["sectionMeta"]):
            flags = [m["isDefault"] for m in meta if m["key"] == "publications"]
            assert flags == [False]
