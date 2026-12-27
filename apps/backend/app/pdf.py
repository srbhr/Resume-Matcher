"""PDF rendering utilities using headless Chromium."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, Awaitable, Callable, NoReturn, Optional, TypeVar
from urllib.parse import urljoin, urlsplit

import httpx
from playwright.async_api import (
    Browser,
    Page,
    PdfMargins,
    Playwright,
    Route,
    WebSocketRoute,
    async_playwright,
)
from playwright.async_api import (
    Error as PlaywrightError,
)
from playwright.async_api import (
    TimeoutError as PlaywrightTimeoutError,
)

from app.config import settings

logger = logging.getLogger(__name__)

_T = TypeVar("_T")

# Explicit, bounded navigation/selector timeout. Chosen over Playwright's
# implicit 30s default so a slow-but-working render (large resume, cold cache,
# modest hardware) still completes, while a genuinely stuck page still fails
# in finite time rather than hanging.
_NAV_TIMEOUT_MS = 60_000
# Rendered by a print page that could not load its data (e.g. an expired draft).
PRINT_ERROR_ATTRIBUTE = "data-print-error"
PRINT_ERROR_SELECTOR = f"[{PRINT_ERROR_ATTRIBUTE}]"
# What a render waits for: the page's content, or the marker above. The desktop
# app prints a page only for a selector in PRINT_SELECTORS; a test in
# apps/desktop/tests/backend-contract.test.mjs compares the two lists.
RESUME_PRINT_SELECTOR = f".resume-print, {PRINT_ERROR_SELECTOR}"
COVER_LETTER_PRINT_SELECTOR = f".cover-letter-print, {PRINT_ERROR_SELECTOR}"
PRINT_SELECTORS = (RESUME_PRINT_SELECTOR, COVER_LETTER_PRINT_SELECTOR)
_PRINT_PAGE_ERROR_MESSAGE = "The print page could not load the resume."
# Says nothing about the cause: the details are logged, not shown.
_RENDER_FAILED_MESSAGE = (
    "PDF rendering failed. Please try again, or try a simpler resume or a "
    "different template."
)


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    """Read an integer operational limit without allowing unsafe extremes."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("Invalid %s; using default %d", name, default)
        return default
    if not minimum <= value <= maximum:
        logger.warning(
            "%s outside supported range [%d, %d]; using default %d",
            name,
            minimum,
            maximum,
            default,
        )
        return default
    return value


def _bounded_env_float(
    name: str,
    default: float,
    minimum: float,
    maximum: float,
) -> float:
    """Read a finite floating-point operational limit within fixed bounds."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.warning("Invalid %s; using default %.1f", name, default)
        return default
    if not minimum <= value <= maximum:
        logger.warning(
            "%s outside supported range [%.1f, %.1f]; using default %.1f",
            name,
            minimum,
            maximum,
            default,
        )
        return default
    return value


# Real Chromium measurement on a representative synthetic resume showed most
# throughput at four pages (18.73/s) with little gain at eight (20.14/s).
_PDF_MAX_CONCURRENCY = _bounded_env_int("PDF_MAX_CONCURRENCY", 4, 1, 16)
# The longest deadline that can be set. The desktop app accepts a print job
# that asks for up to this long (the same contract test checks it).
PDF_RENDER_TIMEOUT_MAX_SECONDS = 600.0
_PDF_RENDER_TIMEOUT_SECONDS = _bounded_env_float(
    "PDF_RENDER_TIMEOUT_SECONDS", 75.0, 1.0, PDF_RENDER_TIMEOUT_MAX_SECONDS
)
_PDF_CLEANUP_RESERVE_SECONDS = _bounded_env_float(
    "PDF_CLEANUP_RESERVE_SECONDS", 5.0, 0.1, 30.0
)
# Close the shared browser after this long without an export. An idle Chromium
# holds hundreds of MB; relaunching it adds about 0.4 s to the next export.
_PDF_BROWSER_IDLE_SECONDS = _bounded_env_float(
    "PDF_BROWSER_IDLE_SECONDS", 300.0, 10.0, 86400.0
)


class PDFRenderError(Exception):
    """Custom exception for PDF rendering errors with helpful messages."""


class PDFRenderOverloadedError(PDFRenderError):
    """Raised when all renderer slots are active; exports are never queued."""


class PDFRenderTimeoutError(PDFRenderError):
    """Raised when the shared export lifecycle deadline expires."""


class _PDFDeadlineExceeded(TimeoutError):
    """Internal timeout carrying the stage that exhausted the shared budget."""

    def __init__(self, stage: str) -> None:
        self.stage = stage
        super().__init__(stage)


_playwright: Playwright | None = None
_browser: Optional[Browser] = None
_init_lock = asyncio.Lock()  # Lock to prevent race condition during initialization
_subprocess_lock = threading.Lock()
_subprocess_supported = True
_admission_lock = threading.Lock()
_active_renders = 0
_background_owners: set[asyncio.Task[None]] = set()
_idle_close: asyncio.TimerHandle | None = None


@dataclass
class _BrowserUsers:
    """Track only render scopes currently using one browser generation."""

    active: int = 0
    drained: asyncio.Event = field(default_factory=asyncio.Event)


_browser_users: dict[Browser, _BrowserUsers] = {}
# A failed one-shot driver stop has no public retry/health acknowledgement.
# Retain its objects and admission slot until the process is restarted.
_quarantined_browsers: dict[Browser, Playwright | None] = {}


def _acquire_browser_user(browser: Browser) -> _BrowserUsers:
    users = _browser_users.setdefault(browser, _BrowserUsers())
    users.active += 1
    return users


def _release_browser_user(browser: Browser, users: _BrowserUsers) -> None:
    users.active -= 1
    if users.active == 0:
        _browser_users.pop(browser)
        users.drained.set()


def _browser_is_connected(browser: Browser | None) -> bool:
    """Return browser health without allowing a stale object to look usable."""
    if browser is None:
        return False
    try:
        return browser.is_connected()
    except Exception:
        logger.exception("Failed to inspect cached PDF browser connection state")
        return False


def _render_deadlines() -> tuple[float, float]:
    """Return absolute work and total deadlines with cleanup time reserved."""
    loop = asyncio.get_running_loop()
    total_deadline = loop.time() + _PDF_RENDER_TIMEOUT_SECONDS
    cleanup_reserve = min(
        _PDF_CLEANUP_RESERVE_SECONDS,
        _PDF_RENDER_TIMEOUT_SECONDS / 2,
    )
    return total_deadline - cleanup_reserve, total_deadline


async def _await_before_deadline(
    awaitable: Awaitable[_T],
    deadline: float,
    stage: str,
) -> _T:
    """Await one stage against an absolute shared deadline."""
    remaining = deadline - asyncio.get_running_loop().time()
    try:
        return await asyncio.wait_for(awaitable, timeout=max(0.0, remaining))
    except _PDFDeadlineExceeded:
        # Already tagged by the inner stage that ran out (e.g. the threaded
        # worker's "resume readiness"); it is a TimeoutError, so keep it as is.
        raise
    except (TimeoutError, PlaywrightTimeoutError) as error:
        raise _PDFDeadlineExceeded(stage) from error


def _stage_timeout_ms(deadline: float) -> int:
    """Return Playwright's per-call timeout clipped to the shared deadline."""
    remaining_ms = int(max(0.0, deadline - asyncio.get_running_loop().time()) * 1000)
    return max(1, min(_NAV_TIMEOUT_MS, remaining_ms))


async def _close_before_deadline(
    awaitable: Awaitable[Any],
    deadline: float,
    resource: str,
    *,
    strict_timeout: bool = False,
) -> None:
    """Close one renderer resource within the cleanup budget."""
    try:
        await _await_before_deadline(awaitable, deadline, f"{resource} cleanup")
    except _PDFDeadlineExceeded:
        if strict_timeout:
            raise
        logger.exception("Failed to close %s within PDF cleanup budget", resource)
    except PlaywrightError:
        if strict_timeout:
            raise
        logger.exception("Failed to close %s within PDF cleanup budget", resource)


async def _replace_disconnected_browser(
    work_deadline: float,
    total_deadline: float,
) -> Browser:
    """Return one connected shared browser, replacing stale ownership once."""
    global _playwright, _browser

    if _browser_is_connected(_browser):
        assert _browser is not None
        return _browser

    await _await_before_deadline(
        _init_lock.acquire(), work_deadline, "browser ownership"
    )
    try:
        if _browser_is_connected(_browser):
            assert _browser is not None
            return _browser

        stale_browser = _browser
        stale_playwright = _playwright
        if stale_browser is not None:
            # Transfer ownership before awaiting cleanup. Caller cancellation
            # cannot detach an unowned Chromium process or free its capacity.
            owner = _retire_shared_browser(stale_browser, retain_slot=False)
            if owner is not None:
                try:
                    await _await_before_deadline(
                        asyncio.shield(owner), work_deadline, "stale browser retirement"
                    )
                except BaseException:
                    if not owner.done():
                        _retain_render_slot_for_cleanup()
                        owner.add_done_callback(lambda _done: _release_render_slot())
                    raise
        elif stale_playwright is not None:
            await _close_before_deadline(
                stale_playwright.stop(), work_deadline, "stale Playwright"
            )
            _playwright = None

        new_playwright = await _await_before_deadline(
            async_playwright().start(), work_deadline, "Playwright startup"
        )
        try:
            new_browser = await _await_before_deadline(
                _launch_browser(new_playwright), work_deadline, "browser launch"
            )
        except BaseException:
            await _close_before_deadline(
                new_playwright.stop(), total_deadline, "failed Playwright startup"
            )
            raise

        _playwright = new_playwright
        _browser = new_browser
        return new_browser
    finally:
        _init_lock.release()


async def init_pdf_renderer() -> None:
    """Initialize or replace the shared Playwright browser within one budget."""
    work_deadline, total_deadline = _render_deadlines()
    await _replace_disconnected_browser(work_deadline, total_deadline)


def _resolve_pdf_format(page_size: str) -> str:
    format_map = {
        "A4": "A4",
        "LETTER": "Letter",
    }
    return format_map.get(page_size, "A4")


def _margins_mm(margins: Optional[dict]) -> dict[str, float]:
    """Each side's margin in millimetres; a side that is not given gets 10."""
    given = margins or {}
    return {side: given.get(side, 10) for side in ("top", "right", "bottom", "left")}


def _resolve_pdf_margins(margins: Optional[dict]) -> PdfMargins:
    mm = _margins_mm(margins)
    return {
        "top": f"{mm['top']}mm",
        "right": f"{mm['right']}mm",
        "bottom": f"{mm['bottom']}mm",
        "left": f"{mm['left']}mm",
    }


def _find_chromium_executable() -> Optional[str]:
    """Find system Chrome/Chromium/Edge executable across platforms."""
    if sys.platform == "win32":
        candidates = [
            Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
            / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)"))
            / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
            / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)"))
            / "Microsoft/Edge/Application/msedge.exe",
        ]
    elif sys.platform == "darwin":
        # macOS application paths
        candidates = [
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ]
    else:
        # Linux paths: standard locations, Snap, and Flatpak
        candidates = [
            Path("/usr/bin/google-chrome"),
            Path("/usr/bin/google-chrome-stable"),
            Path("/usr/bin/chromium"),
            Path("/usr/bin/chromium-browser"),
            Path("/usr/bin/microsoft-edge"),
            Path("/snap/bin/chromium"),
            Path("/var/lib/flatpak/exports/bin/com.google.Chrome"),
            Path("/var/lib/flatpak/exports/bin/org.chromium.Chromium"),
            Path(
                os.path.expanduser(
                    "~/.local/share/flatpak/exports/bin/com.google.Chrome"
                )
            ),
            Path(
                os.path.expanduser(
                    "~/.local/share/flatpak/exports/bin/org.chromium.Chromium"
                )
            ),
        ]

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


async def _launch_browser(playwright: Playwright) -> Browser:
    # Prefer the installed, auto-updated Chrome with its sandbox on: Playwright's
    # pinned Chromium can lag Chrome's security fixes and runs unsandboxed by
    # default (CVE-2026-118306). Without system Chrome (e.g. Docker), or where its
    # sandbox cannot start, fall back to the pinned build.
    try:
        return await playwright.chromium.launch(channel="chrome", chromium_sandbox=True)
    except PlaywrightError as error:
        logger.info(
            "System Chrome unavailable for PDF rendering, using Playwright's Chromium: %s",
            str(error).splitlines()[0] if str(error) else type(error).__name__,
        )
    try:
        return await playwright.chromium.launch()
    except PlaywrightError as e:
        if "Executable doesn't exist" not in str(e):
            raise
        fallback_executable = _find_chromium_executable()
        if not fallback_executable:
            raise PDFRenderError(
                "Playwright browser executable is missing, and no system Chrome/Edge "
                "installation was found. Install Playwright browsers or install Chrome/Edge."
            ) from e
        try:
            return await playwright.chromium.launch(
                executable_path=fallback_executable, chromium_sandbox=True
            )
        except PlaywrightError as error:
            # Containers often can't start Chromium's sandbox (no user namespaces).
            # The Docker image's Chromium comes from Debian's security updates, so
            # it stays patched even without it.
            logger.warning(
                "Chromium sandbox unavailable for %s, rendering without it: %s",
                fallback_executable,
                str(error).splitlines()[0] if str(error) else type(error).__name__,
            )
            return await playwright.chromium.launch(executable_path=fallback_executable)


async def _render_page_to_pdf(
    page: Page,
    url: str,
    selector: str,
    pdf_format: str,
    pdf_margins: PdfMargins,
    work_deadline: float | None = None,
) -> bytes:
    # NOTE: do NOT use wait_until="networkidle" here. The Next.js dev server
    # (HMR/Turbopack + RSC streaming) keeps the network busy, so "idle" may
    # never arrive and goto silently hangs until timeout → 503 (issues
    # #799/#808), with the failure depending on environment/network noise.
    # Wait on the real readiness condition instead — document "load", the
    # resume content selector, and fonts — all bounded by an explicit timeout
    # so the outcome is deterministic.
    if work_deadline is None:
        work_deadline = asyncio.get_running_loop().time() + (_NAV_TIMEOUT_MS / 1000)

    response = await _await_before_deadline(
        page.goto(
            url,
            wait_until="load",
            timeout=_stage_timeout_ms(work_deadline),
        ),
        work_deadline,
        "navigation",
    )
    # goto does not raise on an HTTP error, and an error page never shows the
    # resume, so waiting for it would only end in a misleading timeout. A 404
    # usually means another app holds the frontend's port (e.g. Next.js moved
    # to 3001 because 3000 was taken); a 500 means the print page crashed.
    if response is not None and not response.ok:
        logger.warning(
            "Print page returned HTTP %d for %s; check that FRONTEND_BASE_URL "
            "points at the running Resume Matcher frontend",
            response.status,
            _redact_draft_token(url),
        )
        raise PDFRenderError(
            f"The print page failed to load (HTTP {response.status}). "
            "Check that FRONTEND_BASE_URL points at the running Resume Matcher frontend."
        )
    ready = await _await_before_deadline(
        page.wait_for_selector(
            selector,
            timeout=_stage_timeout_ms(work_deadline),
        ),
        work_deadline,
        "resume readiness",
    )
    # A print page that could not load its data says so instead of hanging;
    # only callers whose selector includes PRINT_ERROR_SELECTOR can match it.
    if ready is not None:
        print_error = await _await_before_deadline(
            ready.get_attribute(PRINT_ERROR_ATTRIBUTE),
            work_deadline,
            "resume readiness",
        )
        if isinstance(print_error, str):
            logger.warning(
                "Print page reported %r for %s", print_error, _redact_draft_token(url)
            )
            raise PDFRenderError(_PRINT_PAGE_ERROR_MESSAGE)
    # Bound the fonts wait too — plain page.evaluate has no timeout, so a stuck
    # font load could otherwise hang the render past _NAV_TIMEOUT_MS.
    await _await_before_deadline(
        page.wait_for_function(
            "() => document.fonts.ready.then(() => true)",
            timeout=_stage_timeout_ms(work_deadline),
        ),
        work_deadline,
        "font readiness",
    )
    return await _await_before_deadline(
        page.pdf(
            format=pdf_format,
            print_background=True,
            margin=pdf_margins,
        ),
        work_deadline,
        "PDF generation",
    )


_DEFAULT_PORTS = {"http": 80, "https": 443}
_DRAFT_TOKEN_RE = re.compile(r"([?&]draft=)[^&#\s\"']*")


def _redact_draft_token(text: str) -> str:
    """Hide a page-fit draft token: it can fetch the unsaved resume it names."""
    return _DRAFT_TOKEN_RE.sub(r"\1<redacted>", text)


# A WebSocket belongs to the origin of the page that opens it.
_SOCKET_SCHEMES = {"ws": "http", "wss": "https"}


def _url_origin(url: str) -> tuple[str, str | None, int | None]:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        # urllib rejects it (e.g. port 99999), so it matches no origin. A bad
        # FRONTEND_BASE_URL then fails at navigation, as a PDFRenderError.
        return "", None, -1
    scheme = parts.scheme.lower()
    scheme = _SOCKET_SCHEMES.get(scheme, scheme)
    return scheme, parts.hostname, port or _DEFAULT_PORTS.get(scheme)


def _same_origin_only(
    url: str, page: Page, deadline: float
) -> Callable[[Route], Awaitable[None]]:
    """Route handler that lets the print page load only from its own origin.

    Chromium follows a redirect without asking the route handler again, so each
    request is fetched here with redirects off: a redirect reaches the page only
    when it points back to the same origin, and the browser's follow-up request
    comes through this handler again. Each fetch ends by the render deadline.
    """
    allowed = _url_origin(url)

    async def handle(route: Route) -> None:
        request_url = route.request.url
        shown_url = _redact_draft_token(request_url)
        try:
            if _url_origin(request_url) != allowed:
                logger.warning(
                    "Blocked off-origin request during PDF render: %s", shown_url
                )
                await route.abort()
                return
            try:
                response = await route.fetch(
                    max_redirects=0, timeout=_stage_timeout_ms(deadline)
                )
            except PlaywrightError as error:
                if not page.is_closed():
                    logger.warning(
                        "PDF render request failed for %s: %s",
                        shown_url,
                        _redact_draft_token(
                            str(error).splitlines()[0]
                            if str(error)
                            else type(error).__name__
                        ),
                    )
                # Keep the browser's own error so a down frontend still reads
                # as net::ERR_CONNECTION_REFUSED (see _raise_playwright_error).
                refused = "ECONNREFUSED" in str(error)
                await route.abort("connectionrefused" if refused else "failed")
                return
            location = response.headers.get("location")
            if 300 <= response.status < 400 and location:
                try:
                    target = urljoin(request_url, location)
                    same_origin = _url_origin(target) == allowed
                except ValueError:
                    # urljoin rejects a malformed host, e.g. "http://[::1".
                    target, same_origin = location, False
                if not same_origin:
                    logger.warning(
                        "Blocked off-origin redirect during PDF render: %s -> %s",
                        shown_url,
                        _redact_draft_token(target),
                    )
                    await route.abort()
                    return
            await route.fulfill(response=response)
        except PlaywrightError as error:
            if page.is_closed():
                # The render ended while this request was in flight.
                logger.debug("PDF render request ended with its page: %s", shown_url)
            else:
                logger.warning(
                    "PDF render request failed for %s: %s",
                    shown_url,
                    _redact_draft_token(str(error)),
                )

    return handle


def _close_all_sockets(url: str) -> Callable[[WebSocketRoute], Awaitable[None]]:
    """WebSocket handler: page.route() never sees sockets, so close them all here.

    Print pages open no sockets. A same-origin one could not connect anyway: the
    route handler serves the page itself, and Chrome's Local Network Access check
    then refuses its loopback sockets (net::ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS).
    """
    page_origin = _url_origin(url)

    async def handle(socket: WebSocketRoute) -> None:
        shown_url = _redact_draft_token(socket.url)
        if _url_origin(socket.url) == page_origin:
            # e.g. the Next.js dev server's hot-reload socket.
            logger.debug("Closed WebSocket during PDF render: %s", shown_url)
        else:
            logger.warning(
                "Blocked off-origin WebSocket during PDF render: %s", shown_url
            )
        await socket.close()

    return handle


async def _render_with_browser(
    browser: Browser,
    url: str,
    selector: str,
    pdf_format: str,
    pdf_margins: PdfMargins,
    work_deadline: float | None = None,
    total_deadline: float | None = None,
) -> bytes:
    if work_deadline is None or total_deadline is None:
        work_deadline, total_deadline = _render_deadlines()

    page: Page = await _await_before_deadline(
        browser.new_page(), work_deadline, "page creation"
    )
    render_error: BaseException | None = None
    try:
        await _await_before_deadline(
            page.route("**/*", _same_origin_only(url, page, work_deadline)),
            work_deadline,
            "request filter",
        )
        await _await_before_deadline(
            page.route_web_socket(lambda _url: True, _close_all_sockets(url)),
            work_deadline,
            "request filter",
        )
        return await _render_page_to_pdf(
            page,
            url,
            selector,
            pdf_format,
            pdf_margins,
            work_deadline,
        )
    except BaseException as error:
        render_error = error
        raise
    finally:
        cleanup_deadline = min(
            total_deadline,
            asyncio.get_running_loop().time() + _PDF_CLEANUP_RESERVE_SECONDS,
        )
        try:
            await _close_before_deadline(
                page.close(),
                cleanup_deadline,
                "PDF page",
                strict_timeout=True,
            )
        except asyncio.CancelledError:
            # Cancellation can arrive during cleanup after rendering settled.
            # Transfer browser ownership synchronously before propagating it.
            _retire_shared_browser(browser)
            raise
        except _PDFDeadlineExceeded:
            _retire_shared_browser(browser)
            if render_error is None:
                raise
            logger.exception(
                "PDF page cleanup exceeded its reserve after render failure"
            )
        except PlaywrightError:
            # A completed PDF remains usable when only page disposal fails.
            # Retire the browser while preserving the original render outcome.
            _retire_shared_browser(browser)
            logger.exception("Failed to close PDF page; retiring its browser")


def _run_in_new_loop(coro: Awaitable[bytes]) -> bytes:
    if sys.platform == "win32":
        from asyncio.windows_events import ProactorEventLoop

        loop = ProactorEventLoop()
    else:
        loop = asyncio.new_event_loop()

    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        finally:
            loop.close()
            asyncio.set_event_loop(None)


def _render_resume_pdf_sync(
    url: str,
    selector: str,
    pdf_format: str,
    pdf_margins: PdfMargins,
    monotonic_deadline: float,
) -> bytes:
    async def _run() -> bytes:
        remaining = max(0.0, monotonic_deadline - time.monotonic())
        total_deadline = asyncio.get_running_loop().time() + remaining
        cleanup_reserve = min(_PDF_CLEANUP_RESERVE_SECONDS, remaining / 2)
        work_deadline = total_deadline - cleanup_reserve
        playwright = await _await_before_deadline(
            async_playwright().start(), work_deadline, "threaded Playwright startup"
        )
        browser: Browser | None = None
        try:
            browser = await _await_before_deadline(
                _launch_browser(playwright), work_deadline, "threaded browser launch"
            )
            return await _render_with_browser(
                browser,
                url,
                selector,
                pdf_format,
                pdf_margins,
                work_deadline,
                total_deadline,
            )
        finally:
            if browser is not None:
                await _close_before_deadline(
                    browser.close(), total_deadline, "threaded browser"
                )
            await _close_before_deadline(
                playwright.stop(), total_deadline, "threaded Playwright"
            )

    return _run_in_new_loop(_run())


async def _render_resume_pdf_in_thread(
    url: str,
    selector: str,
    pdf_format: str,
    pdf_margins: PdfMargins,
    total_deadline: float,
) -> asyncio.Task[bytes]:
    """Start a fallback worker whose lifetime can outlast its awaiting request."""
    monotonic_deadline = time.monotonic() + max(
        0.0, total_deadline - asyncio.get_running_loop().time()
    )
    return asyncio.create_task(
        asyncio.to_thread(
            _render_resume_pdf_sync,
            url,
            selector,
            pdf_format,
            pdf_margins,
            monotonic_deadline,
        )
    )


def _raise_playwright_error(error: PlaywrightError, url: str) -> NoReturn:
    error_msg = str(error)
    if "Executable doesn't exist" in error_msg:
        exe = sys.executable.replace("\\", "/")
        command = f"{exe} -m playwright install chromium"
        raise PDFRenderError(
            "Playwright browser executable is missing or out of date. "
            "Command shown for reference; quote the path if it contains spaces: "
            f"{command}"
        ) from error
    if "Host system is missing dependencies" in error_msg:
        logger.error("Chromium system dependencies are missing: %s", error_msg)
        raise PDFRenderError(
            "Chromium cannot start because system libraries are missing. Run "
            "`playwright install-deps chromium` (Linux, may need sudo), then retry."
        ) from error
    if "net::ERR_CONNECTION_REFUSED" in error_msg:
        raise PDFRenderError(
            f"Cannot connect to frontend for PDF generation. "
            f"Attempted URL: {_redact_draft_token(url)}. "
            f"Please ensure: 1) The frontend is running, "
            f"2) The FRONTEND_BASE_URL environment variable in the backend .env file "
            f"matches the URL where your frontend is accessible."
        ) from error
    # Catch-all: the raw Playwright message can carry internal navigation URLs
    # and a full call log. Log it server-side; return a generic message to the
    # client (AGENTS.md rule 5 — and it stops the verbose trace from overflowing
    # the client error modal, #811).
    logger.error(
        "PDF rendering failed for %s: %s",
        _redact_draft_token(url),
        _redact_draft_token(error_msg),
    )
    raise PDFRenderError(_RENDER_FAILED_MESSAGE) from error


def _loop_supports_subprocess() -> bool:
    if sys.platform != "win32":
        return True
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return True
    return loop.__class__.__name__ == "ProactorEventLoop"


async def close_pdf_renderer() -> None:
    """Retire cached ownership and give active teardown a bounded drain window."""
    global _playwright, _idle_close
    if _idle_close is not None:
        _idle_close.cancel()
        _idle_close = None
    await _init_lock.acquire()
    try:
        if _browser is not None:
            _retire_shared_browser(_browser)
        elif _playwright is not None:
            playwright = _playwright
            _playwright = None
            try:
                await playwright.stop()
            except PlaywrightError:
                logger.exception("Failed to stop Playwright during shutdown")
    finally:
        _init_lock.release()

    owners = set(_background_owners)
    if owners:
        _, pending = await asyncio.wait(owners, timeout=_PDF_CLEANUP_RESERVE_SECONDS)
        if pending:
            logger.warning(
                "PDF shutdown cleanup continues for %d owned resources", len(pending)
            )
        # Do not cancel pending owners: they retain capacity until the driver
        # or fallback worker has actually stopped.
    if _quarantined_browsers:
        logger.error(
            "PDF shutdown has %d quarantined browser generations; "
            "capacity remains reserved until application restart",
            len(_quarantined_browsers),
        )


def _acquire_render_slot() -> None:
    """Acquire fail-fast renderer capacity without creating an implicit queue."""
    global _active_renders
    with _admission_lock:
        if _active_renders >= _PDF_MAX_CONCURRENCY:
            raise PDFRenderOverloadedError(
                "PDF renderer is busy. Please try again shortly."
            )
        _active_renders += 1


def _release_render_slot() -> None:
    """Release one renderer slot, including slots owned by fallback workers."""
    global _active_renders
    with _admission_lock:
        if _active_renders <= 0:
            logger.error("PDF renderer admission counter underflow")
            return
        _active_renders -= 1


def _retain_render_slot_for_cleanup() -> None:
    """Transfer bounded capacity to cleanup before its request slot releases."""
    global _active_renders
    with _admission_lock:
        _active_renders += 1


def _quarantine_browser(
    browser: Browser,
    playwright: Playwright | None,
    *,
    retains_slot: bool,
) -> None:
    """Keep terminal cleanup ownership without acknowledging an unproven stop."""
    if browser in _quarantined_browsers:
        return
    _quarantined_browsers[browser] = playwright
    if not retains_slot:
        _retain_render_slot_for_cleanup()
    logger.error(
        "PDF browser cleanup is quarantined; capacity remains reserved "
        "until application restart"
    )


async def _close_retired_browser(
    browser: Browser,
    playwright: Playwright | None,
    release_slot: bool = True,
    *,
    users_drained: asyncio.Event | None = None,
) -> None:
    """Drain the retired generation, then own capacity through driver teardown."""
    teardown_confirmed = False
    try:
        if users_drained is not None:
            await users_drained.wait()
        try:
            await browser.close()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Failed to close retired PDF browser")
        teardown_confirmed = not _browser_is_connected(browser)
        if playwright is not None:
            teardown_confirmed = False
            try:
                await playwright.stop()
                # Owned Playwright.stop waits for its driver to exit. A
                # Browser object can retain a stale connected flag after
                # that transport closes, although Chromium was reaped.
                teardown_confirmed = True
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Failed to stop retired PDF Playwright instance")
        if not teardown_confirmed:
            # Playwright.stop is one-shot: a subsequent call after failure can
            # be a no-op. Never treat that as proof the driver has terminated.
            raise PDFRenderError(
                "PDF renderer cleanup failed. Please restart the application."
            )
    finally:
        if not teardown_confirmed:
            # Cancellation during the drain or teardown is not a stop receipt.
            _quarantine_browser(browser, playwright, retains_slot=release_slot)
        elif release_slot:
            _release_render_slot()


def _retired_browser_finished(
    owner: asyncio.Task[None],
    *,
    browser: Browser,
    playwright: Playwright | None,
    retains_slot: bool,
) -> None:
    """Observe retirement errors; terminal failures retain explicit ownership."""
    _background_owners.discard(owner)
    if owner.cancelled():
        # A task cancelled before its first step never executes its finally.
        # Idempotent quarantine also covers cancellation handled there.
        _quarantine_browser(browser, playwright, retains_slot=retains_slot)
    else:
        error = owner.exception()
        if error is not None:
            logger.error(
                "Retired PDF browser teardown failed",
                exc_info=(type(error), error, error.__traceback__),
            )


def _retire_shared_browser(
    browser: Browser, *, retain_slot: bool = True
) -> asyncio.Task[None] | None:
    """Detach a browser with an unclosed page and retain capacity for teardown."""
    global _browser, _playwright
    if _browser is not browser:
        return None

    playwright = _playwright
    _browser = None
    _playwright = None
    if retain_slot:
        _retain_render_slot_for_cleanup()
    users = _browser_users.get(browser)
    owner = asyncio.create_task(
        _close_retired_browser(
            browser,
            playwright,
            retain_slot,
            users_drained=users.drained if users is not None else None,
        )
    )
    _background_owners.add(owner)
    owner.add_done_callback(
        partial(
            _retired_browser_finished,
            browser=browser,
            playwright=playwright,
            retains_slot=retain_slot,
        )
    )
    return owner


def _restart_idle_countdown() -> None:
    """Retire the shared browser if no export uses it for the idle period."""
    global _idle_close
    if _idle_close is not None:
        _idle_close.cancel()
    _idle_close = asyncio.get_running_loop().call_later(
        _PDF_BROWSER_IDLE_SECONDS, _retire_idle_browser
    )


def _retire_idle_browser() -> None:
    """Idle-countdown callback: retire the browser unless an export holds it."""
    global _idle_close
    _idle_close = None
    # An export still using or launching the browser restarts the countdown
    # when it finishes.
    if _browser is None or _browser in _browser_users or _init_lock.locked():
        return
    logger.info("Closing the idle PDF browser")
    # No export owns this teardown, so a normal close takes no export slot. One
    # that overruns the cleanup reserve takes a slot until it ends, as stale-browser
    # retirement does, so hung closes stay bounded. A failed teardown keeps one
    # through quarantine.
    owner = _retire_shared_browser(_browser, retain_slot=False)
    if owner is not None:
        asyncio.get_running_loop().call_later(
            _PDF_CLEANUP_RESERVE_SECONDS, _hold_slot_while_unfinished, owner
        )


def _hold_slot_while_unfinished(owner: asyncio.Task[None]) -> None:
    """Hold a render slot for a teardown still running past its reserve."""
    if owner.done():
        return
    _retain_render_slot_for_cleanup()
    owner.add_done_callback(lambda _done: _release_render_slot())


def _release_slot_when_worker_exits(worker: asyncio.Task[bytes]) -> None:
    """Done callback: free a detached worker's slot and keep its failure visible."""
    if not worker.cancelled() and worker.exception() is not None:
        logger.error("Detached PDF fallback worker failed", exc_info=worker.exception())
    _release_render_slot()


async def _release_slot_after_worker(worker: asyncio.Task[bytes]) -> None:
    """Retain capacity until a non-cancellable thread worker actually exits."""
    release_now = True
    try:
        # shield: cancelling this owner must not cancel the worker task, which
        # would mark it done while its thread keeps rendering.
        await asyncio.shield(worker)
    except asyncio.CancelledError:
        if not worker.done():
            # The thread is still running: its exit releases the slot.
            worker.add_done_callback(_release_slot_when_worker_exits)
            release_now = False
        raise
    except Exception:
        logger.exception("Detached PDF fallback worker failed")
    finally:
        if release_now:
            _release_render_slot()


def _transfer_slot_to_worker(worker: asyncio.Task[bytes]) -> None:
    """Give admission ownership to a background task until ``worker`` exits."""
    owner = asyncio.create_task(_release_slot_after_worker(worker))
    _background_owners.add(owner)
    owner.add_done_callback(_background_owners.discard)


async def _render_on_shared_browser(
    url: str,
    selector: str,
    pdf_format: str,
    pdf_margins: PdfMargins,
    work_deadline: float,
    total_deadline: float,
) -> bytes:
    """Render once, retrying only when the owned browser disconnected."""
    try:
        browser = await _replace_disconnected_browser(work_deadline, total_deadline)
        for attempt in range(2):
            try:
                users = _acquire_browser_user(browser)
                try:
                    return await _render_with_browser(
                        browser,
                        url,
                        selector,
                        pdf_format,
                        pdf_margins,
                        work_deadline,
                        total_deadline,
                    )
                finally:
                    _release_browser_user(browser, users)
            except PlaywrightError:
                if attempt == 0 and not _browser_is_connected(browser):
                    browser = await _replace_disconnected_browser(
                        work_deadline,
                        total_deadline,
                    )
                    continue
                raise
        raise PDFRenderError("PDF renderer failed to recover.")
    finally:
        _restart_idle_countdown()


# The desktop app answers with a PDF or a short JSON object, and states the
# length. A longer answer is not read into memory. No resume comes near this.
_DESKTOP_ANSWER_MAX_BYTES = 64 * 1024 * 1024


def _pdf_from_desktop_app(response: httpx.Response, shown_url: str) -> bytes:
    """The PDF in the desktop app's answer, or the error the answer reports.

    ``shown_url`` is the print page's address with its draft token removed, for
    the log.
    """
    if response.status_code == 200 and response.content.startswith(b"%PDF"):
        return response.content
    try:
        reported = response.json()
    except ValueError:
        reported = None
    details: dict[str, Any] = reported if isinstance(reported, dict) else {}
    code = details.get("error")
    status = details.get("status")
    if code == "timeout":
        raise _PDFDeadlineExceeded("desktop renderer")
    if code == "page_status" and isinstance(status, int):
        logger.warning("Print page returned HTTP %d for %s", status, shown_url)
        raise PDFRenderError(f"The print page failed to load (HTTP {status}).")
    if code == "print_error":
        logger.warning("Print page reported an error for %s", shown_url)
        raise PDFRenderError(_PRINT_PAGE_ERROR_MESSAGE)
    logger.error(
        "The desktop app's PDF renderer answered HTTP %d (%s) for %s",
        response.status_code,
        code if isinstance(code, str) else "no error code",
        shown_url,
    )
    raise PDFRenderError(_RENDER_FAILED_MESSAGE)


async def _render_with_desktop_app(
    render_url: str,
    url: str,
    selector: str,
    pdf_format: str,
    margins_mm: dict[str, float],
    work_deadline: float,
) -> bytes:
    """Have the desktop app print ``url`` with its own browser.

    The app answers with the PDF, or with a JSON object whose ``error`` says why
    there is none. Its address and the token are neither logged nor shown.
    """
    remaining = max(0.0, work_deadline - asyncio.get_running_loop().time())
    shown_url = _redact_draft_token(url)
    try:
        # The caller's deadline bounds the whole exchange. No proxy settings:
        # the address is on this machine.
        async with (
            httpx.AsyncClient(timeout=None, trust_env=False) as client,
            client.stream(
                "POST",
                render_url,
                headers={"Authorization": f"Bearer {settings.pdf_render_token}"},
                json={
                    "url": url,
                    "pageSize": pdf_format,
                    "selector": selector,
                    "marginsMm": margins_mm,
                    # Lets the app free its window when this side stops waiting.
                    "timeoutMs": int(remaining * 1000),
                },
            ) as response,
        ):
            try:
                length = int(response.headers["content-length"])
            except (KeyError, ValueError):
                length = None
            if length is None or length > _DESKTOP_ANSWER_MAX_BYTES:
                logger.error(
                    "The desktop app's PDF renderer announced an answer of %s bytes for %s",
                    "unstated" if length is None else length,
                    shown_url,
                )
                raise PDFRenderError(_RENDER_FAILED_MESSAGE)
            await response.aread()
    # InvalidURL is not one of httpx's transport errors: an address it refuses
    # when it builds the request (PDF_RENDER_URL is checked when the backend
    # starts, but not by httpx).
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        logger.error(
            "The desktop app's PDF renderer did not answer for %s: %s",
            shown_url,
            type(error).__name__,
        )
        raise PDFRenderError(_RENDER_FAILED_MESSAGE) from error
    return _pdf_from_desktop_app(response, shown_url)


async def render_resume_pdf(
    url: str,
    page_size: str = "A4",
    selector: str = RESUME_PRINT_SELECTOR,
    margins: Optional[dict] = None,
) -> bytes:
    """Render a URL to PDF bytes.

    Args:
        url: The URL to render (print route)
        page_size: Page size format - "A4" or "LETTER"
        selector: CSS selector to wait for before rendering. Include
            PRINT_ERROR_SELECTOR so a page that cannot load its data fails fast.
        margins: Page margins dict with top/right/bottom/left in mm (applied to every page)

    Note:
        Margins are applied via Playwright's PDF margins, ensuring they appear
        on every page (not just the first page like HTML padding would).

        Under the desktop app (``PDF_RENDER_URL`` is set) the app prints the page
        and Playwright is not started. The limit on concurrent renders and the
        deadline apply to both.
    """
    global _subprocess_supported

    pdf_format = _resolve_pdf_format(page_size)
    pdf_margins = _resolve_pdf_margins(margins)
    _acquire_render_slot()
    release_slot = True
    work_deadline, total_deadline = _render_deadlines()
    try:
        if settings.pdf_render_url:
            return await _await_before_deadline(
                _render_with_desktop_app(
                    settings.pdf_render_url,
                    url,
                    selector,
                    pdf_format,
                    _margins_mm(margins),
                    work_deadline,
                ),
                work_deadline,
                "desktop renderer",
            )

        subprocess_supported = True
        if not _browser_is_connected(_browser):
            with _subprocess_lock:
                if _subprocess_supported and not _loop_supports_subprocess():
                    _subprocess_supported = False
                subprocess_supported = _subprocess_supported

        if _browser_is_connected(_browser) or subprocess_supported:
            try:
                return await _render_on_shared_browser(
                    url,
                    selector,
                    pdf_format,
                    pdf_margins,
                    work_deadline,
                    total_deadline,
                )
            except NotImplementedError:
                with _subprocess_lock:
                    _subprocess_supported = False
                subprocess_supported = False

        if not subprocess_supported:
            worker = await _render_resume_pdf_in_thread(
                url, selector, pdf_format, pdf_margins, total_deadline
            )
            try:
                return await _await_before_deadline(
                    asyncio.shield(worker), total_deadline, "threaded PDF render"
                )
            except asyncio.CancelledError:
                _transfer_slot_to_worker(worker)
                release_slot = False
                raise
            except _PDFDeadlineExceeded:
                if not worker.done():
                    _transfer_slot_to_worker(worker)
                    release_slot = False
                raise

        raise PDFRenderError("PDF renderer failed to initialize.")
    except _PDFDeadlineExceeded as error:
        logger.warning(
            "PDF rendering timed out during %s for %s",
            error.stage,
            _redact_draft_token(url),
        )
        if error.stage == "resume readiness":
            # The page loaded but never showed its content (a resume or a cover
            # letter): the URL most likely reaches another app, so a simpler
            # document would not help.
            raise PDFRenderTimeoutError(
                "PDF rendering timed out: the print page loaded but never showed "
                "its content. Check that FRONTEND_BASE_URL points at the running "
                "Resume Matcher frontend."
            ) from error
        raise PDFRenderTimeoutError(
            "PDF rendering timed out. Please try again, or try a simpler resume."
        ) from error
    except PlaywrightError as error:
        _raise_playwright_error(error, url)
    finally:
        if release_slot:
            _release_render_slot()
