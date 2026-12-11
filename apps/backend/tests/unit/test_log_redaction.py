"""Credentials never reach a log line, whichever module logs them.

Routes log exception text server-side (coding-standards.md: ``logger.error(f"...: {e}")``),
and provider errors can echo the API key back, e.g. OpenAI's "Incorrect API key
provided: sk-proj-...". Importing ``app`` redacts every log record centrally.
"""

import io
import logging
from collections.abc import Iterator

import pytest
from uvicorn.logging import AccessFormatter

import app  # noqa: F401  (installs the redaction)
from app.redaction import redact_credentials

KEY = "sk-proj-abcdef1234567890XYZ"


@pytest.fixture
def log_output() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(name)s %(message)s"))
    logger = logging.getLogger("test.log_redaction")
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    yield logger, stream
    logger.removeHandler(handler)


def test_a_key_in_a_logged_exception_message_is_redacted(
    log_output: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_output
    error = RuntimeError(f"Incorrect API key provided: {KEY}")

    logger.error("Outreach message generation failed: %s", error)
    logger.error(f"Cover letter generation failed: {error}")

    output = stream.getvalue()
    assert KEY not in output
    assert output.count("<redacted>") == 2
    assert "Outreach message generation failed" in output


def test_a_key_in_a_logged_traceback_is_redacted(
    log_output: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_output
    try:
        raise RuntimeError(f"401 from provider, Authorization: Bearer {KEY}")
    except RuntimeError:
        logger.exception("Draft failed")

    output = stream.getvalue()
    assert "Traceback" in output
    assert KEY not in output


def test_a_route_logger_is_redacted() -> None:
    # LiteLLM filters some library loggers (httpx, uvicorn); the app's own route
    # loggers, which log provider errors, have no such filter.
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    route_logger = logging.getLogger("app.routers.resumes")
    level = route_logger.level
    route_logger.addHandler(handler)
    route_logger.setLevel(logging.ERROR)
    try:
        route_logger.error("Outreach message generation failed: %s", f"api-key: {KEY}")
    finally:
        route_logger.removeHandler(handler)
        route_logger.setLevel(level)

    assert "Outreach message generation failed" in stream.getvalue()
    assert KEY not in stream.getvalue()


def test_ordinary_messages_are_unchanged(
    log_output: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_output

    logger.info("Rendered %d pages for %s", 3, "resume-1")

    assert stream.getvalue() == "test.log_redaction Rendered 3 pages for resume-1\n"


def _access_record(path: str) -> logging.LogRecord:
    # Uvicorn logs each request with these five arguments; AccessFormatter unpacks them.
    return logging.getLogger("uvicorn.access").makeRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", path, "1.1", 200),
        None,
    )


def test_uvicorn_access_logs_still_format() -> None:
    formatter = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s')

    line = formatter.format(_access_record("/api/v1/health"))

    assert line == '127.0.0.1:5000 - "GET /api/v1/health HTTP/1.1" 200 OK'


@pytest.mark.parametrize(
    "path", ["/api/v1/config/llm-api-key", "/api/v1/config/api-keys/openai"]
)
def test_an_api_key_route_in_an_access_log_still_formats(path: str) -> None:
    """``llm-api-key`` followed by `` HTTP/1.1`` looked like an Azure key header,
    so the record was flattened and uvicorn's formatter, which unpacks the five
    request fields, raised a logging error on every Settings page load."""
    formatter = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s')

    line = formatter.format(_access_record(path))

    assert line == f'127.0.0.1:5000 - "GET {path} HTTP/1.1" 200 OK'


def test_a_key_in_an_access_log_path_is_redacted_and_the_line_still_formats() -> None:
    formatter = AccessFormatter('%(client_addr)s - "%(request_line)s" %(status_code)s')

    line = formatter.format(_access_record(f"/api/v1/status?api_key={KEY}"))

    assert line == '127.0.0.1:5000 - "GET /api/v1/status?<redacted> HTTP/1.1" 200 OK'


def test_a_key_split_between_template_and_argument_is_redacted(
    log_output: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_output

    logger.warning("request failed: api-key: %s", "azureKey0123456789abcdef")

    assert "request failed" in stream.getvalue()
    assert "azureKey0123456789abcdef" not in stream.getvalue()


class _ReprOnly:
    """Formats with %r, but str() raises."""

    def __repr__(self) -> str:
        return f"<Client api_key={KEY}>"

    def __str__(self) -> str:
        raise RuntimeError("no str for this object")


def test_an_argument_whose_str_raises_is_still_logged_and_redacted(
    log_output: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_output

    logger.error("Provider client: %r", _ReprOnly())

    assert "Provider client: <Client" in stream.getvalue()
    assert KEY not in stream.getvalue()


@pytest.mark.parametrize(
    "line",
    [
        "api-key {key}",
        "x-api-key {key}",
        "api_key\t{key}",
        "apikey {key}",
        "Authorization: ApiKey {key}",
    ],
)
def test_a_key_after_whitespace_alone_is_redacted(line: str) -> None:
    """The ':' or '=' requirement (for the access-log fix) let these leak."""
    key = "0123456789abcdef0123456789ABCDEF"

    redacted = redact_credentials(line.format(key=key))

    assert key not in redacted


@pytest.mark.parametrize(
    "line",
    [
        # Base64: "+", "/" and "=" end a run of [A-Za-z0-9_-].
        "x-api-key {key}",
        # Quoted.
        'x-api-key "{key}"',
        "apikey '{key}'",
    ],
)
def test_a_base64_or_quoted_key_after_whitespace_is_redacted(line: str) -> None:
    key = "c2VjcmV0+a2V5/Zm9y+dGVzdGluZw=="

    redacted = redact_credentials(line.format(key=key))

    assert key not in redacted
    # Nor any piece of it: "+" and "/" must not end the match early.
    for piece in ("c2VjcmV0", "a2V5", "Zm9y", "dGVzdGluZw"):
        assert piece not in redacted


def test_a_sentence_about_the_key_keeps_its_words() -> None:
    """The OpenAI client's own message must stay readable in the log."""
    message = (
        "The api_key client option must be set either by passing api_key to the "
        "client or by setting the OPENAI_API_KEY environment variable"
    )

    assert redact_credentials(message) == message
