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


def _unwarmed_calls(source: str) -> list[int]:
    """Line numbers of ``get_safe_max_tokens`` calls with no warm-up before them."""
    unwarmed: list[int] = []
    tree = ast.parse(source)
    functions = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    for function in functions:
        calls = [node for node in ast.walk(function) if isinstance(node, ast.Call)]
        asks = [call.lineno for call in calls if _name(call) == "get_safe_max_tokens"]
        warmed = [
            node.lineno
            for node in ast.walk(function)
            if isinstance(node, ast.Await)
            and isinstance(node.value, ast.Call)
            and _name(node.value) == "warm_model_limits"
        ]
        unwarmed.extend(line for line in asks if not any(w < line for w in warmed))
    return unwarmed


def test_every_step_that_asks_for_the_limit_warms_it_first() -> None:
    asked = 0
    for path in sorted(APP.rglob("*.py")):
        if path.name == "llm.py":
            continue
        source = path.read_text()
        asked += source.count("get_safe_max_tokens(")
        assert _unwarmed_calls(source) == [], path.relative_to(APP)
    # The check is looking at real call sites.
    assert asked >= 6


def test_the_check_sees_a_call_with_no_warm_up_or_one_that_comes_after() -> None:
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

    assert _unwarmed_calls(forgot) == [2]
    assert _unwarmed_calls(late) == [2]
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
