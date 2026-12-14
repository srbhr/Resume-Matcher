"""A model on the user's own server gets a longer, configurable time budget.

Local models (Ollama, LM Studio, llama.cpp, vLLM) are slow: the 240s budget
that suits a hosted API cuts them off mid-answer. ``LOCAL_LLM_TIMEOUT_SECONDS``
(default 300) is the budget for such a server, and one model call there is cut
short only by that budget, never by a shorter per-call allowance.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ai_budget import operation_budget, remaining_timeout
from app.config import Settings, settings
from app.llm import LLMConfig, complete, complete_json, operation_timeout_seconds

HOSTED = LLMConfig(provider="openai", model="gpt-6-luna", api_key="sk-test")
OLLAMA = LLMConfig(provider="ollama", model="llama3.2", api_key="")
LM_STUDIO = LLMConfig(
    provider="openai_compatible",
    model="qwen/qwen3-8b",
    api_key="",
    api_base="http://localhost:1234/v1",
)
OPENAI_WITH_BASE_URL = LLMConfig(
    provider="openai",
    model="local-model",
    api_key="",
    api_base="http://localhost:8080/v1",
)


def _text_response(text: str) -> MagicMock:
    choice = MagicMock()
    choice.message.content = text
    choice.finish_reason = "stop"
    response = MagicMock()
    response.choices = [choice]
    return response


class TestLocalLlmTimeoutSetting:
    def test_default_is_300(self) -> None:
        assert Settings.model_fields["local_llm_timeout_seconds"].default == 300

    def test_clamped_to_the_request_timeout_bounds(self) -> None:
        assert Settings(local_llm_timeout_seconds=5).local_llm_timeout_seconds == 30
        assert (
            Settings(local_llm_timeout_seconds=99999).local_llm_timeout_seconds == 1800
        )

    def test_blank_or_garbage_falls_back_to_300(self) -> None:
        assert Settings(local_llm_timeout_seconds="").local_llm_timeout_seconds == 300
        assert (
            Settings(local_llm_timeout_seconds="abc").local_llm_timeout_seconds == 300
        )

    def test_blank_request_timeout_still_falls_back_to_240(self) -> None:
        assert Settings(request_timeout_seconds="").request_timeout_seconds == 240


class TestOperationTimeout:
    def test_hosted_provider_keeps_the_request_timeout(self) -> None:
        assert operation_timeout_seconds(HOSTED) == 240

    @pytest.mark.parametrize("config", [OLLAMA, LM_STUDIO, OPENAI_WITH_BASE_URL])
    def test_own_server_gets_the_local_timeout(self, config: LLMConfig) -> None:
        assert operation_timeout_seconds(config) == 300

    def test_local_timeout_is_configurable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(settings, "local_llm_timeout_seconds", 600)
        assert operation_timeout_seconds(OLLAMA) == 600
        assert operation_timeout_seconds(HOSTED) == 240

    def test_a_longer_request_timeout_is_not_shortened(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Users who already raised REQUEST_TIMEOUT_SECONDS for a local model
        # keep that budget.
        monkeypatch.setattr(settings, "request_timeout_seconds", 900)
        assert operation_timeout_seconds(OLLAMA) == 900

    def test_reads_the_saved_config_when_none_is_given(self) -> None:
        with patch("app.llm.get_llm_config", return_value=OLLAMA):
            assert operation_timeout_seconds() == 300
        with patch("app.llm.get_llm_config", return_value=HOSTED):
            assert operation_timeout_seconds() == 240


class TestBudgetFollowsTheProvider:
    def test_stage_default_outside_a_budget(self) -> None:
        with patch("app.llm.get_llm_config", return_value=OLLAMA):
            assert remaining_timeout() == 300
        with patch("app.llm.get_llm_config", return_value=HOSTED):
            assert remaining_timeout() == 240

    @pytest.mark.asyncio
    async def test_stage_default_inside_a_budget_is_what_remains(self) -> None:
        with patch("app.llm.get_llm_config", return_value=OLLAMA):
            async with operation_budget(operation_timeout_seconds()):
                assert 299 < remaining_timeout() <= 300


class TestModelCallTimeout:
    """One call to a local server may use the whole budget."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("config", [OLLAMA, LM_STUDIO, OPENAI_WITH_BASE_URL])
    async def test_text_call_is_not_cut_before_the_budget(
        self, config: LLMConfig
    ) -> None:
        # The adaptive allowance is 240s for Ollama and 120s for a compatible
        # server: both would end a call the 300s budget still has room for.
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response("Hello"))
        with patch("app.llm.get_router", return_value=(router, config)):
            await complete(prompt="Hi", max_tokens=4096)
        assert router.acompletion.call_args.kwargs["timeout"] == 300

    @pytest.mark.asyncio
    async def test_json_call_follows_a_raised_request_timeout(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(settings, "request_timeout_seconds", 900)
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response('{"a": 1}'))
        with patch("app.llm.get_router", return_value=(router, LM_STUDIO)):
            await complete_json(prompt="Hi", max_tokens=4096, schema_type="keywords")
        assert router.acompletion.call_args.kwargs["timeout"] == 900

    @pytest.mark.asyncio
    async def test_hosted_call_keeps_the_adaptive_allowance(self) -> None:
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response("Hello"))
        with (
            patch("app.llm.get_router", return_value=(router, HOSTED)),
            patch("app.llm._supports_temperature", return_value=True),
        ):
            await complete(prompt="Hi", max_tokens=4096)
        assert router.acompletion.call_args.kwargs["timeout"] == 120

    @pytest.mark.asyncio
    async def test_local_call_inside_a_budget_gets_what_remains(self) -> None:
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response("Hello"))
        with patch("app.llm.get_router", return_value=(router, OLLAMA)):
            async with operation_budget(50):
                await complete(prompt="Hi", max_tokens=4096)
        assert 49 < router.acompletion.call_args.kwargs["timeout"] <= 50
