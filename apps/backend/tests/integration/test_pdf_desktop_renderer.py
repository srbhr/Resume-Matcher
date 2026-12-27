"""PDF export through the desktop app's renderer (``PDF_RENDER_URL``).

The desktop app prints with its own browser, so the backend sends each export
to an address the app names instead of starting Playwright. These tests drive
the real PDF routes against a stand-in for that address.
"""

import asyncio
import json
import logging
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app import pdf
from app.config import settings
from app.database import Database
from app.main import app
from app.pdf import (
    PDFRenderError,
    PDFRenderOverloadedError,
    PDFRenderTimeoutError,
    render_resume_pdf,
)

TOKEN = "synthetic-launch-token"
FAKE_PDF = b"%PDF-1.7 printed by the desktop app"
PRINT_URL = "http://127.0.0.1:3000/print/resumes/abc?draft=synthetic-draft-token"

_CONNECT = socket.socket.connect


class _Renderer:
    """A stand-in for the desktop app's render address."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.status = 200
        self.body = FAKE_PDF
        self.hold = threading.Event()
        self.hold.set()
        self.started = threading.Semaphore(0)
        renderer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                renderer.requests.append(
                    {
                        "path": self.path,
                        "authorization": self.headers.get("Authorization"),
                        "json": json.loads(self.rfile.read(length)),
                    }
                )
                renderer.started.release()
                renderer.hold.wait(timeout=30)
                try:
                    self.send_response(renderer.status)
                    self.send_header("Content-Length", str(len(renderer.body)))
                    self.end_headers()
                    self.wfile.write(renderer.body)
                except OSError:
                    # The backend gave up on this render and closed the connection.
                    pass

            def log_message(self, format: str, *args: object) -> None:
                del format, args

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/render"
        self.thread = threading.Thread(
            target=self.server.serve_forever, args=(0.02,), daemon=True
        )
        self.thread.start()

    def fail(self, status: int, error: dict[str, Any] | bytes) -> None:
        self.status = status
        self.body = error if isinstance(error, bytes) else json.dumps(error).encode()

    def close(self) -> None:
        self.hold.set()
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def renderer(
    monkeypatch: pytest.MonkeyPatch, deny_external_network: None
) -> Iterator[_Renderer]:
    del deny_external_network

    def connect(sock: socket.socket, address: Any) -> Any:
        assert isinstance(address, tuple) and address[0] == "127.0.0.1"
        return _CONNECT(sock, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    stand_in = _Renderer()
    monkeypatch.setattr(settings, "pdf_render_url", stand_in.url)
    monkeypatch.setattr(settings, "pdf_render_token", TOKEN)

    async def no_browser(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise AssertionError("Playwright was started although the app renders")

    monkeypatch.setattr(pdf, "_render_on_shared_browser", no_browser)
    yield stand_in
    stand_in.close()


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_the_resume_route_returns_the_pdf_the_app_printed(
    isolated_db: Database, sample_resume: dict[str, Any], renderer: _Renderer
) -> None:
    resume = await isolated_db.create_resume(
        content=json.dumps(sample_resume), content_type="json"
    )
    resume_id = resume["resume_id"]
    async with _client() as client:
        response = await client.get(
            f"/api/v1/resumes/{resume_id}/pdf",
            params={
                "pageSize": "LETTER",
                "marginTop": 12,
                "marginRight": 14,
                "marginBottom": 16,
                "marginLeft": 18,
            },
        )

    assert response.status_code == 200
    assert response.content == FAKE_PDF
    assert response.headers["content-type"] == "application/pdf"
    [request] = renderer.requests
    assert request["path"] == "/render"
    assert request["authorization"] == f"Bearer {TOKEN}"
    sent = request["json"]
    assert sent["url"].startswith(
        f"{settings.frontend_base_url}/print/resumes/{resume_id}?"
    )
    assert sent["pageSize"] == "Letter"
    assert sent["selector"] == ".resume-print, [data-print-error]"
    assert sent["marginsMm"] == {"top": 12, "right": 14, "bottom": 16, "left": 18}
    assert 0 < sent["timeoutMs"] <= pdf._PDF_RENDER_TIMEOUT_SECONDS * 1000
    assert pdf._active_renders == 0


async def test_the_cover_letter_route_waits_for_the_cover_letter(
    isolated_db: Database, sample_resume: dict[str, Any], renderer: _Renderer
) -> None:
    resume = await isolated_db.create_resume(
        content="# Resume",
        processed_data=sample_resume,
        processing_status="ready",
        cover_letter="Dear team, a synthetic letter.",
    )
    async with _client() as client:
        response = await client.get(
            f"/api/v1/resumes/{resume['resume_id']}/cover-letter/pdf"
        )

    assert response.status_code == 200
    assert response.content == FAKE_PDF
    [request] = renderer.requests
    assert request["json"]["selector"] == ".cover-letter-print, [data-print-error]"
    assert request["json"]["marginsMm"] == {
        "top": 10,
        "right": 10,
        "bottom": 10,
        "left": 10,
    }


async def test_a_renderer_that_is_gone_is_a_503_that_names_nothing_internal(
    isolated_db: Database,
    sample_resume: dict[str, Any],
    renderer: _Renderer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    resume = await isolated_db.create_resume(
        content=json.dumps(sample_resume), content_type="json"
    )
    renderer.close()
    with caplog.at_level(logging.DEBUG):
        async with _client() as client:
            response = await client.get(f"/api/v1/resumes/{resume['resume_id']}/pdf")

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail.startswith("PDF rendering failed.")
    assert renderer.url not in detail
    assert TOKEN not in caplog.text
    assert pdf._active_renders == 0


async def test_an_address_the_client_refuses_is_a_503_too(
    isolated_db: Database,
    sample_resume: dict[str, Any],
    renderer: _Renderer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resume = await isolated_db.create_resume(
        content=json.dumps(sample_resume), content_type="json"
    )
    # httpx refuses this when it builds the request, with an error that is not
    # one of its transport errors.
    monkeypatch.setattr(settings, "pdf_render_url", "http://127.0.0.1:1/ren\x00der")
    async with _client() as client:
        response = await client.get(f"/api/v1/resumes/{resume['resume_id']}/pdf")

    assert response.status_code == 503
    assert response.json()["detail"].startswith("PDF rendering failed.")
    assert renderer.requests == []
    assert pdf._active_renders == 0


@pytest.mark.parametrize(
    ("status", "error", "message"),
    [
        (
            502,
            {"error": "page_status", "status": 404},
            "The print page failed to load (HTTP 404).",
        ),
        (
            502,
            {"error": "print_error"},
            "The print page could not load the resume.",
        ),
        (502, {"error": "navigation_failed"}, "PDF rendering failed."),
        (401, {"error": "unauthorized"}, "PDF rendering failed."),
        (500, b"<html>not json</html>", "PDF rendering failed."),
        (200, b"<html>not a PDF</html>", "PDF rendering failed."),
    ],
)
async def test_what_the_app_reports_becomes_a_render_error(
    renderer: _Renderer,
    caplog: pytest.LogCaptureFixture,
    status: int,
    error: dict[str, Any] | bytes,
    message: str,
) -> None:
    renderer.fail(status, error)
    with caplog.at_level(logging.DEBUG), pytest.raises(PDFRenderError) as raised:
        await render_resume_pdf(PRINT_URL)

    assert str(raised.value).startswith(message)
    assert not isinstance(raised.value, PDFRenderTimeoutError)
    # A page-fit draft token can fetch the unsaved resume it names.
    assert "synthetic-draft-token" not in caplog.text
    assert TOKEN not in caplog.text
    assert pdf._active_renders == 0


async def test_an_answer_longer_than_the_limit_is_refused(
    renderer: _Renderer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf, "_DESKTOP_ANSWER_MAX_BYTES", 1024, raising=False)
    at_the_limit = b"%PDF" + b"x" * 1020
    renderer.body = at_the_limit
    assert await render_resume_pdf(PRINT_URL) == at_the_limit

    renderer.body = at_the_limit + b"x"
    with pytest.raises(PDFRenderError) as raised:
        await render_resume_pdf(PRINT_URL)

    assert str(raised.value).startswith("PDF rendering failed.")
    assert pdf._active_renders == 0


async def test_a_render_the_app_gave_up_on_is_a_timeout(renderer: _Renderer) -> None:
    renderer.fail(504, {"error": "timeout"})
    with pytest.raises(PDFRenderTimeoutError):
        await render_resume_pdf(PRINT_URL)
    assert pdf._active_renders == 0


async def test_a_render_that_never_answers_ends_at_the_deadline(
    renderer: _Renderer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf, "_PDF_RENDER_TIMEOUT_SECONDS", 0.6)
    monkeypatch.setattr(pdf, "_PDF_CLEANUP_RESERVE_SECONDS", 0.1)
    renderer.hold.clear()
    started = asyncio.get_running_loop().time()
    with pytest.raises(PDFRenderTimeoutError):
        await render_resume_pdf(PRINT_URL)

    assert asyncio.get_running_loop().time() - started < 3
    assert renderer.requests[0]["json"]["timeoutMs"] <= 600
    assert pdf._active_renders == 0


async def test_after_a_timeout_four_renders_run_at_once_again(
    renderer: _Renderer, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as short:
        short.setattr(pdf, "_PDF_RENDER_TIMEOUT_SECONDS", 0.6)
        short.setattr(pdf, "_PDF_CLEANUP_RESERVE_SECONDS", 0.1)
        renderer.hold.clear()
        with pytest.raises(PDFRenderTimeoutError):
            await render_resume_pdf(PRINT_URL)
    assert await asyncio.to_thread(renderer.started.acquire, timeout=10)

    # Four is the documented default, written out: a test sized from
    # _PDF_MAX_CONCURRENCY would follow a changed limit without failing.
    running = [asyncio.create_task(render_resume_pdf(PRINT_URL)) for _ in range(4)]
    for _ in running:
        assert await asyncio.to_thread(renderer.started.acquire, timeout=10)
    renderer.hold.set()

    assert await asyncio.gather(*running) == [FAKE_PDF] * 4


async def test_no_more_renders_run_at_once_than_the_limit(
    renderer: _Renderer,
) -> None:
    renderer.hold.clear()
    running = [
        asyncio.create_task(render_resume_pdf(PRINT_URL))
        for _ in range(pdf._PDF_MAX_CONCURRENCY)
    ]
    for _ in running:
        assert await asyncio.to_thread(renderer.started.acquire, timeout=10)

    with pytest.raises(PDFRenderOverloadedError):
        await render_resume_pdf(PRINT_URL)

    renderer.hold.set()
    assert await asyncio.gather(*running) == [FAKE_PDF] * len(running)
    assert len(renderer.requests) == pdf._PDF_MAX_CONCURRENCY
    assert pdf._active_renders == 0
