"""generate_auxiliary_messages: each generation lands in its own slot, and a
failed or empty one becomes a warning instead of failing the tailoring."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from app.ai_limits import PromptSizeError
from app.schemas import InterviewPrepData
from app.services import tailoring

PREP = InterviewPrepData(
    role_fit_analysis=["Python API work matches the role."],
    resume_questions=[],
    project_follow_ups=[],
    skill_gaps=[],
    talking_points=[],
)


def _generator(result: object) -> AsyncMock:
    if isinstance(result, BaseException):
        return AsyncMock(side_effect=result)
    return AsyncMock(return_value=result)


async def _generate(
    title: object = "Backend Engineer",
    cover_letter: object = "Dear team",
    outreach: object = "Hi there",
    interview_prep: object = PREP,
) -> tuple:
    with (
        patch.object(tailoring, "generate_resume_title", _generator(title)),
        patch.object(tailoring, "generate_cover_letter", _generator(cover_letter)),
        patch.object(tailoring, "generate_outreach_message", _generator(outreach)),
        patch.object(tailoring, "generate_interview_prep", _generator(interview_prep)),
    ):
        return await tailoring.generate_auxiliary_messages(
            {"summary": "x"},
            "Need FastAPI",
            "en",
            enable_cover_letter=True,
            enable_outreach=True,
            enable_interview_prep=True,
        )


async def test_each_generation_lands_in_its_slot() -> None:
    assert await _generate(title="  Backend Engineer \n") == (
        "Dear team",
        "Hi there",
        "Backend Engineer",
        PREP,
        [],
    )


async def test_empty_or_failed_generations_become_warnings() -> None:
    cover_letter, outreach, title, prep, warnings = await _generate(
        title="   ", cover_letter=RuntimeError("provider down")
    )

    assert (cover_letter, outreach, title, prep) == (None, "Hi there", None, PREP)
    assert warnings == [
        "TITLE_FAILED: Title generation failed",
        "COVER_LETTER_FAILED: Cover Letter generation failed",
    ]


async def test_failed_interview_prep_leaves_the_others() -> None:
    cover_letter, outreach, title, prep, warnings = await _generate(
        interview_prep=ValueError("malformed JSON")
    )

    assert (cover_letter, outreach, title, prep) == (
        "Dear team",
        "Hi there",
        "Backend Engineer",
        None,
    )
    assert warnings == ["INTERVIEW_PREP_FAILED: Interview Prep generation failed"]


async def test_an_oversized_prompt_fails_the_whole_call() -> None:
    with pytest.raises(PromptSizeError):
        await _generate(outreach=PromptSizeError("prompt too large"))


async def test_a_cancelled_generation_is_raised_not_kept() -> None:
    with pytest.raises(asyncio.CancelledError):
        await _generate(interview_prep=asyncio.CancelledError())
