"""Cover letter, outreach message, and resume title generation service."""

import json
import logging
import re
from typing import Any

from app.ai_limits import MAX_JOB_CHARACTERS, validate_source_size
from app.config_store import load_config_file
from app.llm import complete
from app.prompts import get_language_name
from app.prompts.templates import (
    COVER_LETTER_PROMPT,
    FOLLOW_UP_EMAIL_PROMPT,
    GENERATE_TITLE_PROMPT,
    OUTREACH_MESSAGE_PROMPT,
)

_WORD_RE = re.compile(r"\w+")


def _resolve_feature_prompt(
    custom_key: str,
    default_template: str,
) -> tuple[str, bool]:
    """Resolve a feature-prompt template at runtime.

    Returns ``(template, is_custom)``. If the stored custom prompt is
    empty or absent, returns the default template. The ``is_custom`` flag
    lets callers decide whether to fall back to the default on a format
    failure (defensive — save-time validation should have caught a
    malformed custom prompt).
    """
    stored = load_config_file()
    custom = (stored.get(custom_key) or "").strip()
    if not custom:
        return default_template, False
    return custom, True


def _signed(letter: str, resume_data: dict[str, Any]) -> str:
    """The letter, with the candidate's name under it when the model left it off."""
    name = " ".join(((resume_data.get("personalInfo") or {}).get("name") or "").split())
    if not name or not letter:
        return letter
    # A signature is a short line at the end that closes on the name ("Best,
    # Sam Rivera"). The name inside a sentence, or inside another word ("Tim" in
    # "time"), is not one, and neither is a closing that ends in a comma ("All
    # the best," for George Best).
    name_words = set(_WORD_RE.findall(name.casefold()))
    lines = letter.splitlines()
    # For each of the last four lines that closes on words of the name, from the
    # bottom: where those words start, and which they are.
    closings: list[tuple[int, int, set[str]]] = []
    for index in range(len(lines) - 1, max(-1, len(lines) - 5), -1):
        line = lines[index].rstrip()
        words = list(_WORD_RE.finditer(line))
        if not words or len(line) > len(name) + 20 or line.endswith(","):
            continue
        start = len(words)
        while start > 0 and words[start - 1].group().casefold() in name_words:
            start -= 1
        if start < len(words):
            found = {word.group().casefold() for word in words[start:]}
            closings.append((index, words[start].start(), found))
    if not closings:
        return letter + ("\n" if letter.endswith(",") else "\n\n") + name
    if any(found == name_words for _, _, found in closings):
        return letter
    # Signed with part of the name, alone on its line or after the closing's
    # comma ("Best,\nSam", "Best, Sam"): the full name takes its place. Any other
    # line that ends on the name ("S. Rivera") is left as written.
    for index, at, _ in closings:
        before = lines[index][:at]
        if not before.strip() or before.rstrip().endswith(","):
            lines[index] = before + name
            return "\n".join(lines)
    return letter


async def generate_cover_letter(
    resume_data: dict[str, Any],
    job_description: str,
    language: str = "en",
) -> str:
    """Generate a cover letter based on resume and job description.

    Args:
        resume_data: Structured resume data (ResumeData format)
        job_description: Target job description text
        language: Output language code (en, es, zh, ja)

    Returns:
        Generated cover letter as plain text
    """
    validate_source_size(job_description, MAX_JOB_CHARACTERS)
    output_language = get_language_name(language)

    template, is_custom = _resolve_feature_prompt(
        "cover_letter_prompt", COVER_LETTER_PROMPT
    )
    try:
        prompt = template.format(
            job_description=job_description,
            resume_data=json.dumps(resume_data),
            output_language=output_language,
        )
    except (KeyError, IndexError, ValueError) as e:
        # str.format() raises KeyError for unknown placeholders, IndexError for
        # positional out-of-range, and ValueError for unmatched/invalid braces
        # (e.g., ``{foo``). If the failing template is the built-in default,
        # something is broken upstream and the caller should see it — re-raise.
        # If it's a user-supplied custom prompt, fall back to the default with a
        # warning so generation doesn't crash on out-of-band disk edits.
        if not is_custom:
            raise
        logging.warning(
            "Custom cover letter prompt failed to format (%s); falling back to default",
            e,
        )
        is_custom = False
        prompt = COVER_LETTER_PROMPT.format(
            job_description=job_description,
            resume_data=json.dumps(resume_data),
            output_language=output_language,
        )

    result = await complete(
        prompt=prompt,
        system_prompt="You are a professional career coach and resume writer. Write compelling, personalized cover letters.",
    )

    # A custom prompt decides its own ending.
    return result.strip() if is_custom else _signed(result.strip(), resume_data)


async def generate_outreach_message(
    resume_data: dict[str, Any],
    job_description: str,
    language: str = "en",
) -> str:
    """Generate a cold outreach message for networking.

    Args:
        resume_data: Structured resume data (ResumeData format)
        job_description: Target job description text
        language: Output language code (en, es, zh, ja)

    Returns:
        Generated outreach message as plain text
    """
    validate_source_size(job_description, MAX_JOB_CHARACTERS)
    output_language = get_language_name(language)

    template, is_custom = _resolve_feature_prompt(
        "outreach_message_prompt", OUTREACH_MESSAGE_PROMPT
    )
    try:
        prompt = template.format(
            job_description=job_description,
            resume_data=json.dumps(resume_data),
            output_language=output_language,
        )
    except (KeyError, IndexError, ValueError) as e:
        # See generate_cover_letter for rationale on the exception set.
        if not is_custom:
            raise
        logging.warning(
            "Custom outreach message prompt failed to format (%s); falling back to default",
            e,
        )
        prompt = OUTREACH_MESSAGE_PROMPT.format(
            job_description=job_description,
            resume_data=json.dumps(resume_data),
            output_language=output_language,
        )

    result = await complete(
        prompt=prompt,
        system_prompt="You are a professional networking coach. Write genuine, engaging cold outreach messages.",
    )

    return result.strip()


async def generate_follow_up_email(
    resume_data: dict[str, Any],
    job_description: str,
    *,
    company: str | None,
    role: str | None,
    days_since_applied: int | None,
    language: str = "en",
) -> str:
    """Draft a follow-up email for an application that has had no reply.

    ``days_since_applied`` is left out of the prompt when the applied date is unknown.
    """
    validate_source_size(job_description, MAX_JOB_CHARACTERS)
    context = [
        f"Company: {company or 'not stated'}",
        f"Role: {role or 'not stated'}",
    ]
    if days_since_applied is not None:
        context.append(f"Applied: {days_since_applied} days ago")
    prompt = FOLLOW_UP_EMAIL_PROMPT.format(
        application_context="\n".join(context),
        job_description=job_description,
        resume_data=json.dumps(resume_data),
        output_language=get_language_name(language),
    )
    result = await complete(
        prompt=prompt,
        system_prompt="You are a career coach. Write brief, courteous follow-up emails for job applications.",
    )
    return result.strip()


async def generate_resume_title(
    job_description: str,
    language: str = "en",
) -> str:
    """Generate a short descriptive title from a job description.

    Args:
        job_description: Target job description text
        language: Output language code (en, es, zh, ja)

    Returns:
        Generated title like "Senior Frontend Engineer @ Stripe"
    """
    validate_source_size(job_description, MAX_JOB_CHARACTERS)
    output_language = get_language_name(language)

    prompt = GENERATE_TITLE_PROMPT.format(
        job_description=job_description,
        output_language=output_language,
    )

    result = await complete(
        prompt=prompt,
        system_prompt="You extract job titles and company names from job descriptions.",
        temperature=0.3,
    )

    # Strip quotes and whitespace, truncate to 80 chars
    title = result.strip().strip("\"'")
    return title[:80]
