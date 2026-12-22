"""Live stage of long AI operations, readable by a client-chosen id.

The tailoring flow already records its stage in a plain dict; registering that
dict under the request's ``progress_id`` lets GET /resumes/improve/progress/{id}
stream the real stages while the POST is still running. Single-process state,
like the rest of the app's caches (one uvicorn worker).
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Any

#: What one operation has reported: its ``stage``, its ``details`` by key, ``done``.
Progress = dict[str, Any]

_REGISTRY: dict[str, Progress] = {}
_MAX_ENTRIES = 256
# A finished entry stays readable this long so a late subscriber sees "done".
_DONE_RETENTION_SECONDS = 30.0
# How long a subscriber waits for the POST to register its id.
_REGISTRATION_WAIT_SECONDS = 15.0
_POLL_SECONDS = 0.25


def enter(progress: Progress | None, stage: str) -> None:
    """The operation moved on to ``stage``."""
    if progress is not None:
        progress["stage"] = stage


def note(progress: Progress | None, key: str, **values: int | str) -> None:
    """Report something real a step found or finished, such as a count.

    Noted again, a key replaces its values and keeps its place in the list.
    """
    if progress is not None:
        progress.setdefault("details", {})[key] = values


@contextmanager
def tracked_progress(progress_id: str | None, stage: str) -> Iterator[Progress]:
    """Yield the stage dict for one operation, registered when an id is given."""
    progress: Progress = {"stage": stage}
    if progress_id:
        while len(_REGISTRY) >= _MAX_ENTRIES:
            _REGISTRY.pop(next(iter(_REGISTRY)))
        _REGISTRY[progress_id] = progress
    try:
        yield progress
    finally:
        progress["done"] = "1"
        if progress_id:
            try:
                asyncio.get_running_loop().call_later(
                    _DONE_RETENTION_SECONDS, _forget, progress_id, progress
                )
            except RuntimeError:
                _forget(progress_id, progress)


def _forget(progress_id: str, progress: Progress) -> None:
    if _REGISTRY.get(progress_id) is progress:
        del _REGISTRY[progress_id]


async def progress_events(progress_id: str, max_seconds: float) -> AsyncIterator[str]:
    """Server-sent events: a ``data`` line per new stage or detail, then ``done``."""
    deadline = time.monotonic() + max_seconds
    registration_deadline = time.monotonic() + _REGISTRATION_WAIT_SECONDS
    last_update: str | None = None
    seen = False
    while time.monotonic() < deadline:
        entry = _REGISTRY.get(progress_id)
        if entry is None:
            if seen or time.monotonic() > registration_deadline:
                break
        else:
            seen = True
            # Read before the snapshot: an update that lands while a chunk is
            # being sent is then picked up by one more pass, not lost.
            done = bool(entry.get("done"))
            update = json.dumps(
                {
                    "stage": entry.get("stage", ""),
                    "details": [
                        {"key": key, **values}
                        for key, values in entry.get("details", {}).items()
                    ],
                }
            )
            if update != last_update:
                last_update = update
                yield f"data: {update}\n\n"
            if done:
                break
        await asyncio.sleep(_POLL_SECONDS)
    yield "event: done\ndata: {}\n\n"
