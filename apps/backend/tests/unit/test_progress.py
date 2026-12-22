"""Live progress: what a step found reaches the client, not only the step's name."""

import asyncio
import json
from typing import Any

from app.services.progress import enter, note, progress_events, tracked_progress


def _payloads(events: list[str]) -> list[dict[str, Any]]:
    return [
        json.loads(event.split("data: ", 1)[1])
        for event in events
        if event.startswith("data: ")
    ]


async def test_a_new_detail_is_sent_without_a_new_stage() -> None:
    events: list[str] = []

    async def consume() -> None:
        async for event in progress_events("detail-1", max_seconds=5):
            events.append(event)

    with tracked_progress("detail-1", "load_job_keywords") as progress:
        task = asyncio.create_task(consume())
        await asyncio.sleep(0.3)
        note(progress, "keywords_found", count=24)
        await asyncio.sleep(0.3)
        note(progress, "cover_letter", state="running")
        enter(progress, "select_bullets")
        await asyncio.sleep(0.3)
        note(progress, "cover_letter", state="done")
        await asyncio.sleep(0.3)
    await asyncio.wait_for(task, timeout=3)

    found = {"key": "keywords_found", "count": 24}
    assert _payloads(events[:-1]) == [
        {"stage": "load_job_keywords", "details": []},
        {"stage": "load_job_keywords", "details": [found]},
        {
            "stage": "select_bullets",
            "details": [found, {"key": "cover_letter", "state": "running"}],
        },
        # A detail noted again replaces its row and keeps its place.
        {
            "stage": "select_bullets",
            "details": [found, {"key": "cover_letter", "state": "done"}],
        },
    ]


def test_work_nobody_follows_records_nothing() -> None:
    enter(None, "select_bullets")
    note(None, "keywords_found", count=3)
