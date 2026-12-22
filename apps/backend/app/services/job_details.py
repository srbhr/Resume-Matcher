"""The role and company a user gave for a job, as tailoring stores them."""


def user_job_details(
    role: str | None = None, company: str | None = None
) -> dict[str, str | list[str]]:
    """Job metadata for what the user typed; empty when they typed nothing.

    Each is recorded in ``user_details`` too, so the extraction that runs during
    tailoring leaves it alone (see ``tailoring._cache_job_keywords``).
    """
    details: dict[str, str | list[str]] = {
        key: value
        for key, value in (
            ("role", (role or "").strip()),
            ("company", (company or "").strip()),
        )
        if value
    }
    if details:
        details["user_details"] = sorted(details)
    return details
