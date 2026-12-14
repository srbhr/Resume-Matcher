"""The sweep's tailor call, with the HTTP boundary replaced: no server, no model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from e2e_monitor import flow

_MASTER = json.loads(
    (Path(flow.__file__).parent / "fixtures" / "master.json").read_text()
)


def _record_posts(monkeypatch: pytest.MonkeyPatch) -> dict[str, dict[str, Any]]:
    """Answer the three calls ``tailor`` makes and keep each request body."""
    bodies: dict[str, dict[str, Any]] = {}
    answers = {
        "/jobs/upload": {"job_id": ["job-1"]},
        "/resumes/improve/preview": {
            "data": {
                "resume_preview": _MASTER,
                "improvements": [],
                "preview_id": "preview-1",
            }
        },
        "/resumes/improve/confirm": {"data": {"resume_id": "tailored-1"}},
    }

    def post(url: str, *, json: dict[str, Any], timeout: float) -> httpx.Response:
        del timeout
        path = url.removeprefix("http://monitor.test")
        bodies[path] = json
        return httpx.Response(
            200, json=answers[path], request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(flow.httpx, "post", post)
    return bodies


def test_tailor_asks_for_the_intensity_the_sweep_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bodies = _record_posts(monkeypatch)

    flow.tailor(
        "res-1",
        "Python backend engineer",
        ["python"],
        _MASTER,
        api_base="http://monitor.test",
        prompt_id="keywords",
    )

    assert bodies["/resumes/improve/preview"] == {
        "resume_id": "res-1",
        "job_id": "job-1",
        "prompt_id": "keywords",
    }


def test_tailor_leaves_the_intensity_to_the_app_when_none_is_named(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bodies = _record_posts(monkeypatch)

    flow.tailor(
        "res-1",
        "Python backend engineer",
        ["python"],
        _MASTER,
        api_base="http://monitor.test",
    )

    assert "prompt_id" not in bodies["/resumes/improve/preview"]
