"""SQLite connection setup retries only transient failures within one deadline."""

import asyncio
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import aiosqlite
import pytest
from sqlalchemy import create_engine, event, exc

from app import db_engine


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []
        self.oversleep = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, delay: float) -> None:
        self.sleeps.append(delay)
        self.now += delay + self.oversleep


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(db_engine, "time", clock)
    return clock


def test_wal_backs_off_across_transient_failures(clock: Clock) -> None:
    cursor = Mock()
    errors = [
        "disk I/O error",
        "database is locked",
        "database table is locked: resumes",
        "database schema is locked: main",
        "disk I/O error",
        "database is locked",
        "disk I/O error",
    ]
    cursor.execute.side_effect = [sqlite3.OperationalError(e) for e in errors] + [None]

    db_engine._enable_wal(cursor)

    assert cursor.execute.call_count == len(errors) + 1
    assert clock.sleeps == [0.01, 0.02, 0.04, 0.08, 0.16, 0.2, 0.2]


@pytest.mark.parametrize(
    "message", ["attempt to write a readonly database", "database is blocked"]
)
def test_other_errors_fail_immediately(clock: Clock, message: str) -> None:
    cursor = Mock()
    cursor.execute.side_effect = sqlite3.OperationalError(message)
    with pytest.raises(sqlite3.OperationalError):
        db_engine._enable_wal(cursor)
    cursor.execute.assert_called_once()
    assert not clock.sleeps


@pytest.mark.parametrize("call_time,oversleep", [(0, 0), (0, 5), (5.1, 0)])
def test_wal_never_retries_after_deadline(
    clock: Clock, call_time: float, oversleep: float
) -> None:
    starts: list[float] = []
    clock.oversleep = oversleep

    def fail(statement: str) -> None:
        starts.append(clock.now)
        assert clock.now < 5
        clock.now += call_time
        raise sqlite3.OperationalError("disk I/O error")

    cursor = Mock()
    cursor.execute.side_effect = fail
    with pytest.raises(sqlite3.OperationalError, match="disk I/O error"):
        db_engine._enable_wal(cursor)
    assert starts[0] == 0
    assert clock.now == pytest.approx(max(5, call_time, 0.01 + oversleep))


@pytest.mark.parametrize("persistent", [True, False])
def test_wal_on_connect(clock: Clock, persistent: bool) -> None:
    wal = "PRAGMA journal_mode=WAL"
    statements: list[str] = []
    errors: list[sqlite3.OperationalError] = []
    cursors: list[sqlite3.Cursor] = []

    class Cursor(sqlite3.Cursor):
        def execute(self, sql: str, *args: object) -> sqlite3.Cursor:
            if sql == wal:
                cursors.append(self)
                if persistent or not errors:
                    errors.append(sqlite3.OperationalError("disk I/O error"))
                    raise errors[-1]
            return super().execute(sql, *args)

    class Connection(sqlite3.Connection):
        def cursor(self) -> sqlite3.Cursor:
            return super().cursor(factory=Cursor)

    connection = Connection(":memory:")
    connection.set_trace_callback(statements.append)
    engine = create_engine("sqlite://", creator=lambda: connection)
    event.listen(engine, "connect", db_engine._apply_sqlite_pragmas)
    try:
        if persistent:
            with pytest.raises(exc.OperationalError, match="disk I/O error") as caught:
                engine.connect()
            assert caught.value.orig is errors[-1]
            assert clock.now == pytest.approx(5)
            assert "PRAGMA foreign_keys=ON" not in statements
            assert "PRAGMA busy_timeout=5000" not in statements
        else:
            with engine.connect():
                assert clock.sleeps == [0.01]
                assert statements[-3:] == [
                    wal,
                    "PRAGMA foreign_keys=ON",
                    "PRAGMA busy_timeout=5000",
                ]
        with pytest.raises(sqlite3.ProgrammingError, match="closed cursor"):
            cursors[-1].fetchone()
    finally:
        engine.dispose()
        connection.close()


@pytest.mark.parametrize("message", ["disk I/O error", "database is locked"])
async def test_async_wal_backoff_yields_to_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clock: Clock, message: str
) -> None:
    progress = asyncio.Event()
    attempts = 0
    execute = aiosqlite.Cursor.execute

    async def transient_failure(
        cursor: aiosqlite.Cursor, sql: str, parameters: Iterable[Any] | None = None
    ) -> aiosqlite.Cursor:
        nonlocal attempts
        if sql == "PRAGMA journal_mode=WAL":
            attempts += 1
            if attempts == 1:
                asyncio.get_running_loop().call_soon(progress.set)
                raise sqlite3.OperationalError(message)
            # Check before the real driver can yield on the second attempt.
            assert progress.is_set()
        return await execute(cursor, sql, parameters)

    monkeypatch.setattr(aiosqlite.Cursor, "execute", transient_failure)
    engine = db_engine.make_async_engine(tmp_path / "test.db")
    try:
        async with engine.connect():
            assert attempts == 2
            assert not clock.sleeps
    finally:
        await engine.dispose()
