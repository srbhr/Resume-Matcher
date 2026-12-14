"""A config that names a model OpenAI has shut down runs its replacement.

OpenAI shut down gpt-5-nano on 2026-12-11 and names gpt-6-luna as the
replacement. gpt-5-nano-2025-08-07 was this app's default, so it sits in
saved settings and in .env files copied from .env.example. Left alone, every
AI call for those users fails with a model-not-found error after upgrading.
"""

from typing import Any

import pytest

from app.config import Settings, successor_of_retired_model


class _EnvSettings:
    llm_provider = "openai"
    llm_model = "gpt-6-luna"
    llm_api_key = "env-key"
    llm_api_base = None
    reasoning_effort = None


def _use_saved_config(
    monkeypatch: pytest.MonkeyPatch, stored: dict[str, Any]
) -> list[dict[str, Any]]:
    saved: list[dict[str, Any]] = []
    monkeypatch.setattr("app.llm.load_config_file", lambda: dict(stored))
    monkeypatch.setattr("app.llm.save_config_file", lambda cfg: saved.append(dict(cfg)))
    monkeypatch.setattr("app.llm.settings", _EnvSettings())
    return saved


@pytest.mark.parametrize("retired", ["gpt-5-nano-2025-08-07", "gpt-5-nano"])
def test_a_saved_retired_model_is_replaced_and_saved(
    monkeypatch: pytest.MonkeyPatch, retired: str
) -> None:
    from app.llm import get_llm_config

    saved = _use_saved_config(monkeypatch, {"provider": "openai", "model": retired})

    config = get_llm_config()

    assert config.model == "gpt-6-luna"
    assert saved[-1]["model"] == "gpt-6-luna"
    # gpt-6-luna has no "minimal" effort: the gpt-5 migration must not add it.
    assert "reasoning_effort" not in saved[-1]
    assert config.reasoning_effort is None


def test_openai_named_by_its_own_base_url_is_replaced_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.llm import get_llm_config

    _use_saved_config(
        monkeypatch,
        {
            "provider": "openai",
            "model": "gpt-5-nano",
            "api_base": "https://api.openai.com/v1",
        },
    )

    assert get_llm_config().model == "gpt-6-luna"


@pytest.mark.parametrize(
    "stored",
    [
        # The user's own server names its own models.
        {
            "provider": "openai",
            "model": "gpt-5-nano",
            "api_base": "http://localhost:8080/v1",
            "reasoning_effort": "",
        },
        {"provider": "openai_compatible", "model": "gpt-5-nano"},
        # Another provider's catalogue is not OpenAI's to retire.
        {"provider": "openrouter", "model": "openai/gpt-5-nano"},
        # Not retired by this rule: its replacement costs ten times as much.
        {"provider": "openai", "model": "gpt-5-mini", "reasoning_effort": ""},
    ],
)
def test_other_configs_keep_their_model(
    monkeypatch: pytest.MonkeyPatch, stored: dict[str, Any]
) -> None:
    from app.llm import get_llm_config

    saved = _use_saved_config(monkeypatch, stored)

    assert get_llm_config().model == stored["model"]
    assert saved == []


def test_a_retired_model_from_the_environment_is_replaced() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_model="gpt-5-nano-2025-08-07",
        llm_api_base=None,
    )

    assert settings.llm_model == "gpt-6-luna"


def test_the_environment_model_for_another_server_is_kept() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_model="gpt-5-nano",
        llm_api_base="http://localhost:8080/v1",
    )

    assert settings.llm_model == "gpt-5-nano"


def test_a_base_url_that_cannot_be_parsed_is_not_openai() -> None:
    """``urlsplit`` raises on a broken IPv6 literal; that must not stop the
    settings from loading or ``GET /status`` from answering."""
    assert successor_of_retired_model("openai", "gpt-5-nano", "http://[::1") is None
