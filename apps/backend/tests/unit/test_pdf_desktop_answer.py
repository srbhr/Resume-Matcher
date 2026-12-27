"""What the backend makes of the desktop app's answer to a print job.

The exchange itself (the request, the token, the deadline) is covered through
the PDF routes in ``tests/integration/test_pdf_desktop_renderer.py``.
"""

import json
import logging
from typing import Any

import httpx
import pytest

from app import pdf
from app.pdf import PDFRenderError

SHOWN_URL = "http://127.0.0.1:47822/print/resumes/abc"
PDF = b"%PDF-1.7 printed by the desktop app"
RENDER_FAILED = "PDF rendering failed."


def _answer(status: int, body: bytes | dict[str, Any] | list[Any]) -> httpx.Response:
    content = body if isinstance(body, bytes) else json.dumps(body).encode()
    return httpx.Response(status, content=content)


def test_a_pdf_comes_back_as_it_was_sent() -> None:
    assert pdf._pdf_from_desktop_app(_answer(200, PDF), SHOWN_URL) == PDF


def test_a_render_the_app_gave_up_on_is_the_deadline() -> None:
    with pytest.raises(pdf._PDFDeadlineExceeded):
        pdf._pdf_from_desktop_app(_answer(504, {"error": "timeout"}), SHOWN_URL)


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (
            502,
            {"error": "page_status", "status": 404},
            "The print page failed to load (HTTP 404).",
        ),
        (502, {"error": "print_error"}, "The print page could not load the resume."),
        # A status that is not a number is not put into the message.
        (502, {"error": "page_status", "status": "404"}, RENDER_FAILED),
        (502, {"error": "page_status"}, RENDER_FAILED),
        (502, {"error": "navigation_failed"}, RENDER_FAILED),
        # JSON, but not an object.
        (502, ["timeout"], RENDER_FAILED),
        (502, b"null", RENDER_FAILED),
        (502, b"", RENDER_FAILED),
        (500, b"<html>not json</html>", RENDER_FAILED),
        (200, b"<html>not a PDF</html>", RENDER_FAILED),
        # A PDF is only taken from an answer that says it worked.
        (500, PDF, RENDER_FAILED),
    ],
)
def test_anything_else_is_a_render_error(
    caplog: pytest.LogCaptureFixture,
    status: int,
    body: bytes | dict[str, Any] | list[Any],
    message: str,
) -> None:
    with caplog.at_level(logging.DEBUG), pytest.raises(PDFRenderError) as raised:
        pdf._pdf_from_desktop_app(_answer(status, body), SHOWN_URL)

    assert str(raised.value).startswith(message)
    assert not isinstance(raised.value, pdf.PDFRenderTimeoutError)
    # The reason goes to the log, with the page it was for.
    assert SHOWN_URL in caplog.text
