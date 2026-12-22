"""The cover letter generator: the finished letter is signed with the candidate's name."""

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from app.services.cover_letter import generate_cover_letter

RESUME = {"personalInfo": {"name": "Sam Rivera"}, "summary": "Built Python APIs"}
JOB = "Backend engineer at Acme: improve API reliability"
SIGNED = "Dear Hiring Manager,\n\nI build APIs.\n\nSincerely,\nSam Rivera"


async def _letter(
    written: str, resume: dict[str, Any] = RESUME, custom_prompt: str = ""
) -> tuple[str, str]:
    """Return (letter, prompt sent to the model)."""
    with (
        patch(
            "app.services.cover_letter.complete",
            new_callable=AsyncMock,
            return_value=written,
        ) as complete,
        patch(
            "app.services.cover_letter.load_config_file",
            return_value={"cover_letter_prompt": custom_prompt},
        ),
    ):
        letter = await generate_cover_letter(resume, JOB)
    return letter, complete.call_args.kwargs["prompt"]


async def test_the_prompt_asks_for_a_sign_off_with_the_candidates_name() -> None:
    _, prompt = await _letter(SIGNED)

    assert "candidate's full name" in prompt


async def test_a_signed_letter_is_left_alone() -> None:
    assert (await _letter(f"  {SIGNED}\n"))[0] == SIGNED


@pytest.mark.parametrize(
    "ending",
    ["Sincerely,\nSAM RIVERA", "Kind regards,\nSam  Rivera", "Best, Sam Rivera"],
)
async def test_the_name_is_recognised_as_people_sign_it(ending: str) -> None:
    letter = f"Dear team,\n\nI build APIs.\n\n{ending}"

    assert (await _letter(letter))[0] == letter


async def test_a_letter_without_the_name_gets_it() -> None:
    letter, _ = await _letter("Dear team,\n\nI build APIs.\n\nSincerely,")

    assert letter == "Dear team,\n\nI build APIs.\n\nSincerely,\nSam Rivera"


async def test_the_name_in_the_letters_text_is_not_a_signature() -> None:
    body = "Dear team,\n\nI am Sam Rivera and I build APIs that stay up all night."

    assert (await _letter(body))[0] == f"{body}\n\nSam Rivera"


@pytest.mark.parametrize(
    ("ending", "signed"),
    [
        ("Best,\nSam", "Best,\nSam Rivera"),
        ("Best, Sam", "Best, Sam Rivera"),
        ("Regards,\nRivera", "Regards,\nSam Rivera"),
    ],
)
async def test_a_partial_signature_becomes_the_full_name(
    ending: str, signed: str
) -> None:
    letter = "Dear team,\n\nI build APIs.\n\n"

    assert (await _letter(letter + ending))[0] == letter + signed


@pytest.mark.parametrize(
    ("ending", "signed"),
    [
        # The closing holds a word of the name; the signature under it is whole.
        ("All the best,\nGeorge Best", "All the best,\nGeorge Best"),
        # Not signed at all: the closing is not mistaken for part of the name.
        ("All the best,", "All the best,\nGeorge Best"),
        # An initial is the writer's choice, not a partial name to complete.
        ("Regards,\nG. Best", "Regards,\nG. Best"),
    ],
)
async def test_a_closing_that_shares_a_word_with_the_name_is_left_as_written(
    ending: str, signed: str
) -> None:
    letter = "Dear team,\n\nI build APIs.\n\n"
    resume = {"personalInfo": {"name": "George Best"}}

    assert (await _letter(letter + ending, resume))[0] == letter + signed


@pytest.mark.parametrize(
    ("name", "ending"),
    [
        # "Tim" sits inside "time", and "Maria" opens a sentence: neither signs it.
        ("Tim Lee", "Thank you for your time.\n\nSincerely,"),
        ("Ana Maria", "Maria fits.\n\nBest,"),
    ],
)
async def test_a_name_inside_a_closing_line_is_not_a_signature(
    name: str, ending: str
) -> None:
    letter, _ = await _letter(
        f"Dear team,\n\nI build APIs.\n\n{ending}", {"personalInfo": {"name": name}}
    )

    assert letter.endswith(f",\n{name}")


async def test_a_resume_without_a_name_is_told_to_stop_at_the_sign_off() -> None:
    _, prompt = await _letter("Dear team,\n\nHello.", {"personalInfo": {}})

    assert "If the resume has no name, end with the sign-off" in prompt


@pytest.mark.parametrize("info", [{}, {"name": None}, {"name": "  "}])
async def test_a_resume_without_a_name_adds_nothing(info: dict[str, Any]) -> None:
    letter, _ = await _letter("Dear team,\n\nHello.", {"personalInfo": info})

    assert letter == "Dear team,\n\nHello."


async def test_a_custom_prompt_decides_its_own_ending() -> None:
    letter, _ = await _letter(
        "Dear team,\n\nHello.", custom_prompt="Write: {job_description}"
    )

    assert letter == "Dear team,\n\nHello."
