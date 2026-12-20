"""One sweep owns one bundle directory, even when two start in the same second."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from e2e_monitor import __main__ as cli
from e2e_monitor.bundle import Bundle

_FROZEN = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)


def _freeze_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz: object = None) -> datetime:  # type: ignore[override]
            return _FROZEN

    monkeypatch.setattr(cli, "datetime", FrozenDatetime)


def test_two_runs_started_in_the_same_second_get_different_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _freeze_clock(monkeypatch)

    first = cli._run_id()
    second = cli._run_id()

    assert len(first.split("-")[-1]) == 32
    assert first != second
    assert first.startswith("20260601-120000")
    assert second.startswith("20260601-120000")


def test_two_runs_started_in_the_same_second_get_different_bundles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_clock(monkeypatch)

    first = Bundle(root=tmp_path, run_id=cli._run_id())
    second = Bundle(root=tmp_path, run_id=cli._run_id())
    first.ensure()
    second.ensure()

    assert first.dir != second.dir
