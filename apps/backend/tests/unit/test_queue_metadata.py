"""Unit tests for the queue's metadata extraction and failure codes."""

import time

import pytest
from fastapi import HTTPException

from app.ai_budget import AIOperationDeadlineExceeded
from app.ai_limits import PromptSizeError
from app.services.queue_worker import extract_job_details, failure_code


class TestExtractJobDetails:
    """Test heuristic metadata extraction with 0 LLM calls."""

    def test_extract_explicit_labels(self):
        text = """
Job Title: Principal Software Engineer
Company: Stripe
Req ID: REQ-987654

About the role:
We are seeking a senior engineer to design distributed financial systems...
"""
        details = extract_job_details(text)
        assert details["role"] == "Principal Software Engineer"
        assert details["company"] == "Stripe"
        assert details["job_req_id"] == "REQ-987654"

    def test_extract_at_pattern(self):
        text = """
Senior Data Scientist @ Netflix
Los Gatos, CA

Netflix is seeking a Senior Data Scientist to work on recommendation algorithms...
"""
        details = extract_job_details(text)
        assert details["role"] == "Senior Data Scientist"
        assert details["company"] == "Netflix"

    def test_extract_about_company_heuristic(self):
        text = """
Fullstack Developer

About Datadog
Datadog is the monitoring and security platform for cloud applications...
"""
        details = extract_job_details(text)
        assert details["role"] == "Fullstack Developer"
        assert details["company"] == "Datadog"

    @pytest.mark.parametrize(
        "heading",
        [
            "About the role",
            "About The Role:",
            "ABOUT THE JOB",
            "About this position",
            "About you",
            "About us",
            "About our team",
            "About the team and the role",
            "About the role and responsibilities",
            "About the job requirements",
        ],
    )
    def test_a_section_heading_is_not_a_company(self, heading: str) -> None:
        details = extract_job_details(f"Backend Engineer\n\n{heading}\nYou will ...")
        assert details["company"] == ""

    @pytest.mark.parametrize(
        ("heading", "company"),
        [
            ("ABOUT DATADOG", "DATADOG"),
            ("About The Browser Company", "The Browser Company"),
            ("About Team Liquid", "Team Liquid"),
        ],
    )
    def test_a_company_after_about_is_kept(self, heading: str, company: str) -> None:
        details = extract_job_details(f"Backend Engineer\n\n{heading}\nWe make ...")
        assert details["company"] == company

    def test_the_company_is_found_below_a_section_heading(self) -> None:
        text = "Backend Engineer\n\nAbout the role\nYou will ...\n\nAbout Datadog\n..."
        assert extract_job_details(text)["company"] == "Datadog"

    def test_empty_text_returns_empty_details(self):
        details = extract_job_details("")
        assert details["role"] == ""
        assert details["company"] == ""
        assert details["job_req_id"] == ""

        whitespace_details = extract_job_details("   \n\n   ")
        assert whitespace_details["role"] == ""

    @pytest.mark.parametrize(
        ("first_line", "role", "company"),
        [
            ("Frontend Developer @ Google", "Frontend Developer", "Google"),
            ("Senior   Engineer at Stripe", "Senior Engineer", "Stripe"),
            # An earlier "at" whose tail is not a company name stays in the role.
            ("Engineer at Google, Inc at Foo", "Engineer at Google, Inc", "Foo"),
        ],
    )
    def test_extract_at_pattern_variants(self, first_line, role, company):
        details = extract_job_details(first_line)
        assert (details["role"], details["company"]) == (role, company)

    @pytest.mark.parametrize(
        ("text", "role", "company"),
        [
            # A header first line is skipped; the title is on line two.
            (
                "About Us\nSenior Platform Engineer\nWe build things.",
                "Senior Platform Engineer",
                "",
            ),
            # The "Role at Company" pattern is found on a later line too.
            ("Welcome!\nStaff Engineer at Acme\nRemote", "Staff Engineer", "Acme"),
            # The company name as a header is not the role.
            (
                "Stripe\nPayments Engineer\nCompany: Stripe",
                "Payments Engineer",
                "Stripe",
            ),
            # Only the first three non-empty lines are considered.
            ("About Us\n\nOverview\nWelcome\nBackend Engineer", "", ""),
        ],
    )
    def test_role_fallback_checks_the_first_three_nonempty_lines(
        self, text, role, company
    ):
        details = extract_job_details(text)
        assert (details["role"], details["company"]) == (role, company)

    @pytest.mark.parametrize(
        "prefix", ["role-", "client-", "job id", "req #", "a", "x at"]
    )
    def test_long_whitespace_runs_are_parsed_in_linear_time(self, prefix):
        """CodeQL py/polynomial-redos: ~100 KB used to take about a minute."""
        started = time.perf_counter()
        extract_job_details(prefix + " " * 100_000 + "!")
        assert time.perf_counter() - started < 1.0


def _named(name: str, base: type[Exception] = Exception) -> type[Exception]:
    """A stand-in for a provider library's exception class, by name."""
    return type(name, (base,), {})


def _caused(error: Exception, cause: Exception) -> Exception:
    """``error`` as ``raise error from cause`` leaves it."""
    error.__cause__ = cause
    return error


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (HTTPException(status_code=404, detail="Resume not found"), "not_found"),
        (HTTPException(status_code=422, detail="Too large: 123 chars"), "too_large"),
        (PromptSizeError("prompt has 999999 characters"), "too_large"),
        (AIOperationDeadlineExceeded("deadline"), "timeout"),
        (TimeoutError(), "timeout"),
        (RuntimeError("401 from provider: key sk-secret rejected"), "failed"),
        # Model failures get the reason uploads give, so the row can say what to fix.
        (_named("AuthenticationError")("key sk-secret rejected"), "model_auth"),
        (_named("RateLimitError")(), "model_rate_limited"),
        (_named("APIConnectionError")(), "model_unreachable"),
        (_named("BadRequestError")(), "model_rejected"),
        (_named("Timeout", _named("APIConnectionError"))(), "timeout"),
        (ValueError("No JSON found in response"), "model_output"),
        (
            _caused(
                ValueError("LLM completion failed"), _named("AuthenticationError")()
            ),
            "model_auth",
        ),
    ],
)
def test_failure_code_never_exposes_error_text(error: Exception, code: str) -> None:
    assert failure_code(error) == code
