"""A step that asks for the model's output limit reads the published limits first.

``get_safe_max_tokens`` is synchronous and runs on the event loop, so it never
fetches. Whoever calls it awaits ``warm_model_limits`` first, in the same
function; a new call site that forgets would cap an unlisted OpenRouter model
at the fallback on a cold start.
"""

import ast
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

from app.services.interview_prep import generate_interview_prep

APP = Path(__file__).resolve().parents[2] / "app"


def _name(call: ast.Call) -> str:
    target = call.func
    return (
        target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
    )


def _is_warm_up(statement: ast.stmt) -> bool:
    """``await warm_model_limits(...)`` as a statement of its own."""
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Await)
        and isinstance(statement.value.value, ast.Call)
        and _name(statement.value.value) == "warm_model_limits"
    )


def _unwarmed_calls(source: str) -> list[int]:
    """Line numbers of ``get_safe_max_tokens`` calls the warm-up may not precede.

    The warm-up counts only as a statement of the function's own body, before
    the statement that asks: one inside an ``if``, a loop or a ``try`` might
    not run, so it does not count.
    """
    unwarmed: list[int] = []
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        warmed = False
        for statement in function.body:
            if _is_warm_up(statement):
                warmed = True
            elif not warmed:
                unwarmed.extend(
                    node.lineno
                    for node in ast.walk(statement)
                    if isinstance(node, ast.Call)
                    and _name(node) == "get_safe_max_tokens"
                )
    return sorted(set(unwarmed))


def test_every_step_that_asks_for_the_limit_warms_it_first() -> None:
    asked = 0
    for path in sorted(APP.rglob("*.py")):
        if path.name == "llm.py":
            continue
        # The sources contain CJK text; the default encoding is cp1252 on
        # Windows and cannot decode them.
        source = path.read_text(encoding="utf-8")
        asked += source.count("get_safe_max_tokens(")
        assert _unwarmed_calls(source) == [], path.relative_to(APP)
    # The check is looking at real call sites.
    assert asked >= 6


def test_the_check_sees_a_warm_up_that_is_missing_late_or_conditional() -> None:
    forgot = "async def step():\n    return get_safe_max_tokens('m')\n"
    late = (
        "async def step(config):\n"
        "    limit = get_safe_max_tokens('m')\n"
        "    await warm_model_limits(config)\n"
        "    return limit\n"
    )
    good = (
        "async def step(config):\n"
        "    await warm_model_limits(config)\n"
        "    return get_safe_max_tokens('m')\n"
    )

    sometimes = (
        "async def step(config, cold):\n"
        "    if cold:\n"
        "        await warm_model_limits(config)\n"
        "    return get_safe_max_tokens('m')\n"
    )

    assert _unwarmed_calls(forgot) == [2]
    assert _unwarmed_calls(late) == [2]
    assert _unwarmed_calls(sometimes) == [4]
    assert _unwarmed_calls(good) == []


async def test_a_running_step_reads_the_limits_before_it_asks_for_one() -> None:
    """The same order, observed in a real call rather than read from the source."""
    order: list[str] = []
    config = object()

    async def warm(seen: Any) -> None:
        assert seen is config
        order.append("warm")

    def limit(*_: Any, **__: Any) -> int:
        order.append("ask")
        return 4096

    with (
        patch("app.services.interview_prep.get_llm_config", return_value=config),
        patch("app.services.interview_prep.get_model_name", return_value="m"),
        patch("app.services.interview_prep.warm_model_limits", side_effect=warm),
        patch("app.services.interview_prep.get_safe_max_tokens", side_effect=limit),
        patch(
            "app.services.interview_prep.complete_json",
            new_callable=AsyncMock,
            side_effect=RuntimeError("stop here"),
        ),
    ):
        try:
            await generate_interview_prep({"summary": "x"}, "Need FastAPI", "en")
        except RuntimeError:
            pass

    assert order == ["warm", "ask"]
