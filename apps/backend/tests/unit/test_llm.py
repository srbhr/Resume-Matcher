"""Unit tests for LLM capability helpers in app.llm."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.llm import (
    JSON_MODE_VERIFIED_HOSTS,
    OPENCODE_ZEN_HY3_MODELS,
    LLMConfig,
    _appears_truncated,
    _azure_foundry_api_version,
    _extract_choice_primary_text,
    _get_retry_temperature,
    _normalize_api_base,
    _openai_compatible_supports_json_mode,
    _supports_temperature,
    _uses_opencode_zen_hy3,
    get_model_name,
    get_safe_max_tokens,
    resolve_api_key,
)

# ---------------------------------------------------------------------------
# Provider configuration helpers
# ---------------------------------------------------------------------------


class TestProviderConfiguration:
    """Tests for provider-specific model and key mapping."""

    def test_azure_foundry_model_uses_litellm_azure_ai_prefix(self):
        """Azure AI Foundry routes through LiteLLM's azure_ai provider."""
        config = LLMConfig(
            provider="azure_foundry",
            model="mistral-large-latest",
            api_key="foundry-key",
            api_base="https://example.services.ai.azure.com/models",
        )

        assert get_model_name(config) == "azure_ai/mistral-large-latest"

    def test_azure_foundry_model_preserves_existing_prefix(self):
        """Already-prefixed Azure AI models are not double-prefixed."""
        config = LLMConfig(
            provider="azure_foundry",
            model="azure_ai/command-r-plus",
            api_key="foundry-key",
        )

        assert get_model_name(config) == "azure_ai/command-r-plus"

    def test_azure_foundry_openai_endpoint_preserves_azure_ai_prefix(self):
        """Azure OpenAI-style Foundry endpoints do not rewrite azure_ai models."""
        config = LLMConfig(
            provider="azure_foundry",
            model="azure_ai/command-r-plus",
            api_key="foundry-key",
            api_base="https://example.services.ai.azure.com/openai/v1/responses",
        )

        assert get_model_name(config) == "azure_ai/command-r-plus"

    def test_azure_foundry_service_root_routes_gpt5_via_azure(self):
        """Foundry service-root GPT deployments route via the bare azure/ prefix.

        Previously this asserted an ``azure/gpt5_series/`` segment. That string
        is absent from LiteLLM's model registry, so every capability lookup in
        app.llm silently degraded (max_tokens 128k -> 4096, JSON mode off).
        LiteLLM already selects its GPT-5 config from the bare deployment name.
        """
        config = LLMConfig(
            provider="azure_foundry",
            model="gpt-5.4-mini",
            api_key="foundry-key",
            api_base="https://example.services.ai.azure.com",
        )

        assert get_model_name(config) == "azure/gpt-5.4-mini"
        assert _azure_foundry_api_version(config) == "v1"

    def test_azure_foundry_service_root_keeps_non_gpt_on_azure_ai(self):
        """Non-GPT Foundry service-root models keep Azure AI Inference routing."""
        config = LLMConfig(
            provider="azure_foundry",
            model="mistral-large-latest",
            api_key="foundry-key",
            api_base="https://example.services.ai.azure.com",
        )

        assert get_model_name(config) == "azure_ai/mistral-large-latest"

    def test_azure_foundry_openai_endpoint_routes_gpt5_via_azure(self):
        """Foundry Azure OpenAI endpoints route via the bare azure/ prefix.

        See the service-root test above for why the gpt5_series/ segment was
        removed.
        """
        config = LLMConfig(
            provider="azure_foundry",
            model="gpt-5.4-mini",
            api_key="foundry-key",
            api_base="https://example.services.ai.azure.com/openai/v1/responses",
        )

        assert get_model_name(config) == "azure/gpt-5.4-mini"

    def test_azure_foundry_openai_endpoint_normalizes_to_resource_root(self):
        """LiteLLM appends /openai/v1 itself for Azure v1 API calls."""
        assert (
            _normalize_api_base(
                "azure_foundry",
                "https://example.services.ai.azure.com/openai/v1/responses",
            )
            == "https://example.services.ai.azure.com"
        )

    def test_azure_foundry_key_resolves_from_provider_store(self):
        """Azure AI Foundry uses its own encrypted key-store slot."""
        stored = {"api_keys": {"azure_foundry": "foundry-key"}}

        assert resolve_api_key(stored, "azure_foundry") == "foundry-key"

    def test_recognizes_only_opencode_zen_hy3(self):
        assert _uses_opencode_zen_hy3(
            LLMConfig(
                provider="openai_compatible",
                model="hy3-free",
                api_key="",
                api_base="https://opencode.ai/zen/v1",
            )
        )
        assert not _uses_opencode_zen_hy3(
            LLMConfig(
                provider="openai_compatible",
                model="hy3-free",
                api_key="",
                api_base="https://example.com/v1",
            )
        )

    def test_recognizes_opencode_zen_without_a_trailing_path_segment(self):
        config = LLMConfig(
            provider="openai_compatible",
            model="hy3-free",
            api_key="",
            api_base="https://opencode.ai/zen",
        )
        assert _uses_opencode_zen_hy3(config)
        assert _openai_compatible_supports_json_mode(config)

    @patch("app.llm.litellm.get_model_info", side_effect=Exception("unknown model"))
    def test_unknown_models_keep_conservative_token_fallback(self, _mock_model_info):
        assert get_safe_max_tokens("openai/custom-model") == 4096

    @patch("app.llm.litellm.get_model_info", side_effect=Exception("unknown model"))
    def test_opencode_hy3_gets_full_json_budget_when_unknown(self, _mock_model_info):
        config = LLMConfig(
            provider="openai_compatible",
            model="hy3-free",
            api_key="",
            api_base="https://opencode.ai/zen/v1",
        )
        assert get_safe_max_tokens("openai/hy3-free", config=config) == 8192


def test_primary_text_reads_typed_block_value_attribute():
    choice = SimpleNamespace(
        message=SimpleNamespace(
            content=[
                SimpleNamespace(
                    type="output_text",
                    value='{"required_skills": ["Python"]}',
                )
            ]
        )
    )

    assert _extract_choice_primary_text(choice) == '{"required_skills": ["Python"]}'


# ---------------------------------------------------------------------------
# _supports_temperature
# ---------------------------------------------------------------------------


class TestSupportsTemperature:
    """Tests for _supports_temperature()."""

    def test_none_temperature_returns_true(self):
        """When temperature is None, the caller isn't setting a value — allow."""
        assert _supports_temperature("gpt-4", None) is True

    def test_ollama_always_true(self):
        """Ollama models support temperature even when not in registry."""
        assert _supports_temperature("ollama/llama3", 0.7) is True
        assert _supports_temperature("ollama_chat/llama3", 0.7) is True

    @patch("app.llm.litellm.get_model_info")
    def test_openai_gpt4_supports_temperature(self, mock_get_model_info):
        """GPT-4 has temperature in supported_openai_params."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens", "top_p"]
        }
        assert _supports_temperature("gpt-4", 0.7) is True

    @patch("app.llm.litellm.get_model_info")
    def test_model_without_temperature_param(self, mock_get_model_info):
        """Model registry omits temperature → not supported."""
        mock_get_model_info.return_value = {"supported_openai_params": ["max_tokens"]}
        assert _supports_temperature("some-model", 0.7) is False

    @patch("app.llm.litellm.get_model_info")
    def test_opus4_deprecated_temperature(self, mock_get_model_info):
        """Anthropic Opus 4.x deprecated temperature entirely."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"]
        }
        assert _supports_temperature("anthropic/claude-opus-4-7", 0.7) is False
        # Also check with temperature=1 — still deprecated
        assert _supports_temperature("anthropic/claude-opus-4-7", 1.0) is False

    @patch("app.llm.litellm.get_model_info")
    def test_kimi_k26_only_allows_one(self, mock_get_model_info):
        """Moonshot kimi-k2.6 only allows temperature=1."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"]
        }
        assert _supports_temperature("openai/kimi-k2.6", 0.7) is False
        assert _supports_temperature("openai/kimi-k2.6", 1.0) is True

    @patch("app.llm.litellm.get_model_info")
    def test_gpt5_only_allows_default(self, mock_get_model_info: MagicMock) -> None:
        """Reasoning models without a none mode accept only default temperature."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
            "supports_none_reasoning_effort": False,
        }
        assert _supports_temperature("gpt-5.6-terra", 0.1) is False
        assert _supports_temperature("openai/gpt-5-nano-2025-08-07", 0.7) is False
        assert _supports_temperature("azure/gpt-5.6-terra", 0.1) is False
        assert _supports_temperature("gpt-5.6-terra", 1.0) is True

    @patch("app.llm.litellm.get_model_info")
    def test_gpt51_and_gpt52_allow_sampling_with_reasoning_omitted(
        self, mock_get_model_info: MagicMock
    ) -> None:
        """Models defaulting to no reasoning preserve non-default sampling."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
            "supports_none_reasoning_effort": True,
            "default_reasoning_effort": "none",
        }

        assert _supports_temperature("gpt-5.1", 0.7) is True
        assert _supports_temperature("openai/gpt-5.2", 0.1) is True

    @patch("app.llm.litellm.get_model_info")
    def test_gpt51_and_gpt52_omit_sampling_with_reasoning_enabled(
        self, mock_get_model_info: MagicMock
    ) -> None:
        """Explicit reasoning keeps non-default sampling out of the request."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
            "supports_none_reasoning_effort": True,
            "default_reasoning_effort": "none",
        }

        assert _supports_temperature("gpt-5.1", 0.7, "medium") is False
        assert _supports_temperature("openai/gpt-5.2", 0.1, "minimal") is False
        assert _supports_temperature("gpt-5.1", 1.0, "medium") is True

    @patch("app.llm.litellm.get_model_info")
    def test_gpt5_supporting_none_but_defaulting_to_reasoning_omits_sampling(
        self, mock_get_model_info: MagicMock
    ) -> None:
        """Supporting a none mode is not defaulting to it (gpt-5.5 shape)."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
            "supports_none_reasoning_effort": True,
        }
        assert _supports_temperature("openai/gpt-5.5", 0.7) is False
        assert _supports_temperature("openai/gpt-5.5", 1.0) is True

        mock_get_model_info.return_value["default_reasoning_effort"] = "medium"
        assert _supports_temperature("openai/gpt-5.5", 0.7) is False

    @patch("app.llm.litellm.get_model_info")
    def test_gpt5_chat_latest_without_none_mode_omits_sampling(
        self, mock_get_model_info: MagicMock
    ) -> None:
        """Versioned chat aliases that declare no none mode stay restricted."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
        }
        assert _supports_temperature("openai/gpt-5.1-chat-latest", 0.7) is False
        assert _supports_temperature("openai/gpt-5.1-chat-latest", 1.0) is True

    def test_ollama_gpt5_name_unaffected(self) -> None:
        """An Ollama model merely named gpt-5-* is local, not real gpt-5.

        The ollama early return fires before the carve-out. Pinned so a
        reordering does not start stripping temperature from local models.
        """
        assert _supports_temperature("ollama_chat/gpt-5.6-terra", 0.1) is True
        assert _supports_temperature("ollama/gpt-5-whatever", 0.7) is True

    @patch("app.llm.litellm.get_model_info")
    def test_unregistered_gpt5_name_already_skipped(
        self, mock_get_model_info: MagicMock
    ) -> None:
        """A self-hosted server's own gpt-5-named model is not in the registry.

        It returns False from the registry-miss path above, before the
        carve-out, so the carve-out does not change behaviour for it.
        """
        mock_get_model_info.side_effect = Exception("model not found")
        assert _supports_temperature("openai/gpt-5-local-llama", 0.7) is False

    @patch("app.llm.litellm.get_model_info")
    def test_model_not_in_registry(self, mock_get_model_info):
        """Unknown model not in registry — be conservative, skip temperature."""
        mock_get_model_info.side_effect = Exception("model not found")
        assert _supports_temperature("unknown-vendor/model", 0.7) is False

    @patch("app.llm.litellm.get_model_info")
    def test_case_insensitive_model_name(self, mock_get_model_info: MagicMock) -> None:
        """Provider-specific checks are case-insensitive."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
            "supports_none_reasoning_effort": False,
        }
        assert _supports_temperature("Anthropic/Claude-Opus-4-7", 0.7) is False
        assert _supports_temperature("OPENAI/KIMI-K2.6", 0.7) is False
        assert _supports_temperature("openai/KIMI-K2.6", 1.0) is True
        assert _supports_temperature("OpenAI/GPT-5.6-Terra", 0.1) is False


# ---------------------------------------------------------------------------
# _get_retry_temperature
# ---------------------------------------------------------------------------


class TestGetRetryTemperature:
    """Tests for _get_retry_temperature()."""

    @patch("app.llm.litellm.get_model_info")
    def test_openai_progression(self, mock_get_model_info):
        """Standard retry temperature progression for supported models."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"]
        }
        assert _get_retry_temperature("gpt-4", 0) == 0.1
        assert _get_retry_temperature("gpt-4", 1) == 0.3
        assert _get_retry_temperature("gpt-4", 2) == 0.5
        assert _get_retry_temperature("gpt-4", 3) == 0.7
        assert _get_retry_temperature("gpt-4", 10) == 0.7  # clamped

    @patch("app.llm.litellm.get_model_info")
    def test_opus4_returns_none(self, mock_get_model_info):
        """Opus 4 doesn't support temperature → None on all retries."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"]
        }
        assert _get_retry_temperature("anthropic/claude-opus-4-7", 0) is None
        assert _get_retry_temperature("anthropic/claude-opus-4-7", 3) is None

    @patch("app.llm.litellm.get_model_info")
    def test_gpt5_returns_none(self, mock_get_model_info: MagicMock) -> None:
        """Restricted reasoning models omit non-default retry temperatures."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
            "supports_none_reasoning_effort": False,
        }
        assert _get_retry_temperature("openai/gpt-5-nano-2025-08-07", 0) is None
        assert _get_retry_temperature("gpt-5.6-terra", 2) is None

    @patch("app.llm.litellm.get_model_info")
    def test_gpt51_retry_sampling_depends_on_reasoning_mode(
        self, mock_get_model_info: MagicMock
    ) -> None:
        """Content retries vary sampling only when no reasoning is configured."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"],
            "supports_reasoning": True,
            "supports_none_reasoning_effort": True,
            "default_reasoning_effort": "none",
        }

        assert _get_retry_temperature("openai/gpt-5.1", 0) == 0.1
        assert _get_retry_temperature("openai/gpt-5.1", 1) == 0.3
        assert (
            _get_retry_temperature("openai/gpt-5.1", 0, reasoning_effort="medium")
            is None
        )

    @patch("app.llm.litellm.get_model_info")
    def test_kimi_k26_returns_one(self, mock_get_model_info):
        """Kimi K2.6 only allows temperature=1 → always 1.0."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"]
        }
        assert _get_retry_temperature("openai/kimi-k2.6", 0) == 1.0
        assert _get_retry_temperature("openai/kimi-k2.6", 1) == 1.0
        assert _get_retry_temperature("openai/kimi-k2.6", 5) == 1.0

    @patch("app.llm.litellm.get_model_info")
    def test_custom_base_temp(self, mock_get_model_info):
        """Custom base_temp is respected for supported models."""
        mock_get_model_info.return_value = {
            "supported_openai_params": ["temperature", "max_tokens"]
        }
        assert _get_retry_temperature("gpt-4", 0, base_temp=0.2) == 0.2
        assert _get_retry_temperature("gpt-4", 1, base_temp=0.2) == 0.3


# ---------------------------------------------------------------------------
# _appears_truncated
# ---------------------------------------------------------------------------


class TestAppearsTruncated:
    """Tests for _appears_truncated() with schema_type awareness."""

    # --- resume schema ---

    def test_resume_empty_work_experience(self) -> None:
        """A candidate can legitimately have no work experience."""
        data = {
            "personalInfo": {"name": "John"},
            "workExperience": [],
            "education": [{"degree": "BS"}],
            "skills": ["Python"],
        }
        assert _appears_truncated(data, schema_type="resume") is False

    def test_resume_empty_education(self) -> None:
        """A candidate can legitimately omit education entries."""
        data = {
            "personalInfo": {"name": "John"},
            "workExperience": [{"title": "Dev"}],
            "education": [],
            "skills": ["Python"],
        }
        assert _appears_truncated(data, schema_type="resume") is False

    def test_resume_empty_skills(self) -> None:
        """An empty optional skill list is schema-valid."""
        data = {
            "personalInfo": {"name": "John"},
            "workExperience": [{"title": "Dev"}],
            "education": [{"degree": "BS"}],
            "skills": [],
        }
        assert _appears_truncated(data, schema_type="resume") is False

    def test_resume_valid(self) -> None:
        """Well-formed resume with all sections present is not truncated."""
        data = {
            "personalInfo": {"name": "John"},
            "workExperience": [{"title": "Dev"}],
            "education": [{"degree": "BS"}],
            "skills": ["Python"],
        }
        assert _appears_truncated(data, schema_type="resume") is False

    def test_resume_missing_fields_not_empty(self) -> None:
        """Missing fields are not the same as empty arrays — not flagged."""
        data = {
            "personalInfo": {"name": "John"},
            "workExperience": [{"title": "Dev"}],
            # education and skills omitted
        }
        assert _appears_truncated(data, schema_type="resume") is False

    # --- enrichment schema ---

    def test_enrichment_missing_keys(self) -> None:
        """Missing required keys in enrichment output is suspicious."""
        data = {"analysis_summary": "Good resume"}
        assert _appears_truncated(data, schema_type="enrichment") is True

    def test_enrichment_empty_arrays(self) -> None:
        """Empty items_to_enrich and questions are valid (resume already strong)."""
        data = {
            "items_to_enrich": [],
            "questions": [],
            "analysis_summary": "Already strong",
        }
        assert _appears_truncated(data, schema_type="enrichment") is False

    def test_enrichment_populated(self) -> None:
        """Populated enrichment output is not truncated."""
        data = {
            "items_to_enrich": [{"item_id": "exp_0"}],
            "questions": [{"question_id": "q_0"}],
            "analysis_summary": "Needs work",
        }
        assert _appears_truncated(data, schema_type="enrichment") is False

    # --- diff schema ---

    def test_diff_empty_changes(self) -> None:
        """Empty changes array in diff output is valid (no changes needed)."""
        data = {"changes": [], "strategy_notes": "No changes needed"}
        assert _appears_truncated(data, schema_type="diff") is False

    def test_diff_populated(self) -> None:
        """Populated diff output is not truncated."""
        data = {"changes": [{"path": "summary", "action": "replace"}]}
        assert _appears_truncated(data, schema_type="diff") is False

    # --- keywords schema ---

    def test_keywords_empty(self) -> None:
        """Empty keyword lists are valid (sparse job description)."""
        data = {"required_skills": [], "preferred_skills": [], "keywords": []}
        assert _appears_truncated(data, schema_type="keywords") is False

    # --- default / unknown schema ---

    def test_default_schema_acts_like_resume(self) -> None:
        """Default resume handling leaves usefulness to its caller validator."""
        data = {"workExperience": [], "education": [{"degree": "BS"}]}
        assert _appears_truncated(data) is False

    def test_unknown_schema_no_heuristics(self) -> None:
        """Unknown schema types have no truncation heuristics."""
        data = {"anything": []}
        assert _appears_truncated(data, schema_type="custom") is False


# ---------------------------------------------------------------------------
# complete_json JSON mode fallback
# ---------------------------------------------------------------------------


class TestCompleteJsonFallback:
    """Tests for JSON mode fallback in complete_json()."""

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_known_compatible_endpoint_uses_json_mode(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """Verified compatible endpoints can opt into JSON mode."""
        mock_supports_json.return_value = False
        mock_get_name.return_value = "openai/hy3-free"

        choice = MagicMock()
        choice.message.content = '{"required_skills": ["Python"]}'
        response = MagicMock()
        response.choices = [choice]
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=response)
        config = LLMConfig(
            provider="openai_compatible",
            model="hy3-free",
            api_key="",
            api_base="https://opencode.ai/zen/v1",
        )
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json(prompt="Extract keywords", schema_type="keywords")

        assert result == {"required_skills": ["Python"]}
        assert router.acompletion.call_args.kwargs["response_format"] == {
            "type": "json_object"
        }

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_reasoning_only_response_is_not_parsed_as_json(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """A reasoning trace without final content must retry, not be parsed."""
        mock_supports_json.return_value = False
        mock_get_name.return_value = "openai/reasoning-model"

        reasoning_only = MagicMock()
        reasoning_only.message.content = None
        reasoning_only.message.reasoning_content = '{"required_skills": ["incorrect"]}'
        completed = MagicMock()
        completed.message.content = '{"required_skills": ["Python"]}'
        router = MagicMock()
        router.acompletion = AsyncMock(
            side_effect=[
                MagicMock(choices=[reasoning_only]),
                MagicMock(choices=[completed]),
            ]
        )
        config = MagicMock()
        config.provider = "openai_compatible"
        config.reasoning_effort = None
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json(
            "Extract keywords", retries=1, schema_type="keywords"
        )

        assert result == {"required_skills": ["Python"]}
        assert router.acompletion.await_count == 2

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_typed_reasoning_block_is_excluded_from_final_json(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        mock_supports_json.return_value = False
        mock_get_name.return_value = "openai/hy3-free"
        choice = MagicMock()
        choice.message.content = [
            {"type": "reasoning", "text": '{"required_skills": ["incorrect"]}'},
            {"type": "output_text", "text": '{"required_skills": ["Python"]}'},
        ]
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=MagicMock(choices=[choice]))
        config = LLMConfig(
            provider="openai_compatible",
            model="hy3-free",
            api_key="",
            api_base="https://opencode.ai/zen/v1",
        )
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json("Extract keywords", schema_type="keywords")

        assert result == {"required_skills": ["Python"]}

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_opencode_hy3_json_request_disables_reasoning(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        mock_supports_json.return_value = False
        mock_get_name.return_value = "openai/hy3-free"
        choice = MagicMock()
        choice.message.content = '{"required_skills": ["Python"]}'
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=MagicMock(choices=[choice]))
        config = LLMConfig(
            provider="openai_compatible",
            model="hy3-free",
            api_key="",
            api_base="https://opencode.ai/zen/v1",
        )
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        await complete_json("Extract keywords", schema_type="keywords")

        assert router.acompletion.call_args.kwargs["extra_body"] == {
            "reasoning_effort": "no_think"
        }

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_json_mode_fallback_on_parse_error(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """When JSON mode returns invalid JSON, fallback to prompt-only mode.

        First call: JSON mode enabled → returns malformed JSON (trailing comma)
          → _extract_json succeeds → json.loads fails → JSONDecodeError
        Second call: JSON mode disabled → returns valid JSON → success
        """
        mock_supports_json.return_value = True
        mock_get_name.return_value = "openrouter/openai/gpt-5.4"

        # First response: balanced braces but trailing comma → json.loads fails
        bad_choice = MagicMock()
        bad_choice.message.content = '{"items_to_enrich": [], "questions": [],}'
        bad_response = MagicMock()
        bad_response.choices = [bad_choice]

        # Second response: valid JSON without JSON mode
        good_choice = MagicMock()
        good_choice.message.content = (
            '{"items_to_enrich": [], "questions": [], "analysis_summary": "ok"}'
        )
        good_response = MagicMock()
        good_response.choices = [good_choice]

        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=[bad_response, good_response])
        config = MagicMock()
        config.provider = "openrouter"
        config.reasoning_effort = None
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json(
            prompt="Test prompt",
            schema_type="enrichment",
            retries=2,
        )

        assert result == {
            "items_to_enrich": [],
            "questions": [],
            "analysis_summary": "ok",
        }
        # Verify JSON mode was used on first call but not second
        calls = router.acompletion.call_args_list
        assert calls[0].kwargs.get("response_format") == {"type": "json_object"}
        assert "response_format" not in calls[1].kwargs

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_empty_json_retry_lowers_reasoning_effort(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """Reasoning-heavy JSON attempts can return no visible content.

        Retrying with minimal effort gives GPT-5-family models enough budget to
        produce the requested JSON instead of repeating an empty response.
        """
        mock_supports_json.return_value = False
        mock_get_name.return_value = "azure/gpt5_series/gpt-5.4-mini"

        empty_choice = MagicMock()
        empty_choice.message.content = ""
        empty_response = MagicMock()
        empty_response.choices = [empty_choice]

        good_choice = MagicMock()
        good_choice.message.content = (
            '{"required_skills": [], "preferred_skills": [], "keywords": []}'
        )
        good_response = MagicMock()
        good_response.choices = [good_choice]

        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=[empty_response, good_response])
        config = MagicMock()
        config.provider = "azure_foundry"
        config.reasoning_effort = "high"
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json(
            prompt="Extract keywords", schema_type="keywords", retries=2
        )

        assert result == {"required_skills": [], "preferred_skills": [], "keywords": []}
        calls = router.acompletion.call_args_list
        assert calls[0].kwargs["reasoning_effort"] == "high"
        assert calls[1].kwargs["reasoning_effort"] == "minimal"

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_retry_keeps_reasoning_effort_for_non_azure_providers(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """The minimal-effort retry downgrade is Azure Foundry specific.

        Other providers keep the effort the user configured on every attempt;
        silently lowering it would change output quality for OpenAI GPT-5,
        Anthropic and DeepSeek reasoning models.
        """
        mock_supports_json.return_value = False
        mock_get_name.return_value = "gpt-5-nano-2025-08-07"

        empty_choice = MagicMock()
        empty_choice.message.content = ""
        empty_response = MagicMock()
        empty_response.choices = [empty_choice]

        good_choice = MagicMock()
        good_choice.message.content = (
            '{"required_skills": [], "preferred_skills": [], "keywords": []}'
        )
        good_response = MagicMock()
        good_response.choices = [good_choice]

        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=[empty_response, good_response])
        config = MagicMock()
        config.provider = "openai"
        config.reasoning_effort = "high"
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json(
            prompt="Extract keywords", schema_type="keywords", retries=2
        )

        assert result == {"required_skills": [], "preferred_skills": [], "keywords": []}
        calls = router.acompletion.call_args_list
        assert calls[0].kwargs["reasoning_effort"] == "high"
        assert calls[1].kwargs["reasoning_effort"] == "high"

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_json_mode_fallback_on_response_format_rejection(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """Issue #857: an OpenAI-compatible server (e.g. LM Studio) rejects
        ``response_format={"type": "json_object"}`` with a 400.

        First call: JSON mode enabled → server raises ``BadRequestError``
          ("'response_format.type' must be 'json_schema' or 'text'").
        Second call: JSON mode disabled → returns valid JSON → success.

        Before the fix the 400 was re-raised immediately (the existing fallback
        only handled malformed JSON, not rejection of the parameter itself),
        so the wizard turn failed with a 500.
        """
        import litellm

        mock_supports_json.return_value = True
        mock_get_name.return_value = "openai/gemma-4-e2b"

        # First call raises the exact LM Studio rejection over the wire.
        rejection = litellm.BadRequestError(
            "OpenAIException - Error code: 400 - "
            "{'error': \"'response_format.type' must be 'json_schema' or 'text'\"}",
            model="openai/gemma-4-e2b",
            llm_provider="openai",
        )

        good_choice = MagicMock()
        good_choice.message.content = '{"answer": "ok"}'
        good_response = MagicMock()
        good_response.choices = [good_choice]

        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=[rejection, good_response])
        config = MagicMock()
        config.provider = "openai_compatible"
        # A compatible server gets JSON mode only from the allowlist.
        config.api_base = "https://api.stepfun.com/v1"
        config.reasoning_effort = None
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json(
            prompt="Test prompt",
            schema_type="resume",
            retries=2,
        )

        assert result == {"answer": "ok"}
        # JSON mode was sent on the first (rejected) call, dropped on the retry.
        calls = router.acompletion.call_args_list
        assert calls[0].kwargs.get("response_format") == {"type": "json_object"}
        assert "response_format" not in calls[1].kwargs

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_json_mode_fallback_on_varied_rejection_wording(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """The fallback must trigger across provider wording, not just LM Studio's.

        Guards against narrowing the heuristic so much that a genuine
        response_format rejection phrased as "not supported" is missed (which
        would re-introduce issue #857 for that provider).
        """
        import litellm

        mock_supports_json.return_value = True
        mock_get_name.return_value = "openai/some-local-model"

        rejection = litellm.BadRequestError(
            "OpenAIException - Error code: 400 - "
            "{'error': 'response_format json_object is not supported by this model'}",
            model="openai/some-local-model",
            llm_provider="openai",
        )

        good_choice = MagicMock()
        good_choice.message.content = '{"answer": "ok"}'
        good_response = MagicMock()
        good_response.choices = [good_choice]

        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=[rejection, good_response])
        config = MagicMock()
        config.provider = "openai_compatible"
        # A compatible server gets JSON mode only from the allowlist.
        config.api_base = "https://api.stepfun.com/v1"
        config.reasoning_effort = None
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        result = await complete_json(
            prompt="Test prompt", schema_type="resume", retries=2
        )

        assert result == {"answer": "ok"}
        assert "response_format" not in router.acompletion.call_args_list[1].kwargs

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._supports_json_mode")
    async def test_unrelated_bad_request_is_not_swallowed(
        self, mock_supports_json, mock_get_name, mock_get_router
    ):
        """A 400 unrelated to response_format must still propagate, not retry.

        Uses a context-length error that *also names* response_format — the
        false-positive case raised in review (cubic/Kilo). Dropping JSON mode
        would not help, so the fallback must NOT fire and the error must surface.
        """
        import litellm

        mock_supports_json.return_value = True
        mock_get_name.return_value = "openai/gpt-4o"

        rejection = litellm.BadRequestError(
            "OpenAIException - Error code: 400 - {'error': 'maximum context "
            "length exceeded while using response_format=json_object'}",
            model="openai/gpt-4o",
            llm_provider="openai",
        )

        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=rejection)
        config = MagicMock()
        config.provider = "openai"
        config.reasoning_effort = None
        mock_get_router.return_value = (router, config)

        from app.llm import complete_json

        with pytest.raises(litellm.BadRequestError):
            await complete_json(prompt="Test prompt", schema_type="resume", retries=2)

        # No retry: an unrelated 400 fails fast (Router already handles retries).
        assert router.acompletion.await_count == 1


# ---------------------------------------------------------------------------
# complete() dynamic timeout
# ---------------------------------------------------------------------------


class TestCompleteDynamicTimeout:
    """Tests for complete() using _calculate_timeout()."""

    @pytest.mark.asyncio
    @patch("app.llm.get_router")
    @patch("app.llm.get_model_name")
    @patch("app.llm._calculate_timeout")
    @patch("app.llm._supports_temperature")
    async def test_uses_calculate_timeout(
        self, mock_supports_temp, mock_calc_timeout, mock_get_name, mock_get_router
    ):
        """complete() passes provider and max_tokens to _calculate_timeout."""
        mock_supports_temp.return_value = True
        mock_calc_timeout.return_value = 180
        mock_get_name.return_value = "deepseek/deepseek-chat"

        choice = MagicMock()
        choice.message.content = "Hello"
        response = MagicMock()
        response.choices = [choice]

        router = MagicMock()
        router.acompletion = AsyncMock(return_value=response)
        config = MagicMock()
        config.provider = "deepseek"
        mock_get_router.return_value = (router, config)

        from app.llm import complete

        await complete(prompt="Hi", max_tokens=8192)

        mock_calc_timeout.assert_called_once_with("completion", 8192, "deepseek")
        router.acompletion.assert_awaited_once()
        assert router.acompletion.call_args.kwargs["timeout"] == 180


class TestScrubSecrets:
    """M-08: the redaction patterns must cover the providers we support."""

    def test_redacts_azure_style_api_key_header(self):
        from app.llm import _scrub_secrets

        leaked = "abcdEFGH1234567890abcdEFGH1234567890"
        text = f"AuthenticationError: request failed (api-key: {leaked})"

        out = _scrub_secrets(text)

        assert leaked not in out
        assert "<redacted>" in out

    def test_still_redacts_the_existing_patterns(self):
        from app.llm import _scrub_secrets

        assert "sk-abcd1234efgh5678" not in _scrub_secrets(
            "key sk-abcd1234efgh5678 failed"
        )
        assert "AIzaSyABCDEFGHIJ" not in _scrub_secrets("key AIzaSyABCDEFGHIJ failed")
        assert "tok_secret" not in _scrub_secrets("Authorization: Bearer tok_secret")


# ---------------------------------------------------------------------------
# OpenAI-compatible endpoint allowlists
# ---------------------------------------------------------------------------


def _compatible(
    model: str = "hy3-free", api_base: str | None = "https://opencode.ai/zen/v1"
):
    """Build an ``openai_compatible`` config for allowlist assertions."""
    return LLMConfig(
        provider="openai_compatible",
        model=model,
        api_key="",
        api_base=api_base,
    )


class TestOpenCodeZenHy3Route:
    """The Zen HY3 route must match its gateway exactly and nothing else."""

    @pytest.mark.parametrize("model", sorted(OPENCODE_ZEN_HY3_MODELS))
    def test_every_allowlisted_model_matches(self, model):
        assert _uses_opencode_zen_hy3(_compatible(model=model))

    @pytest.mark.parametrize("model", ["HY3-Free", "  hy3  ", "Hy3"])
    def test_model_matching_ignores_case_and_surrounding_space(self, model):
        assert _uses_opencode_zen_hy3(_compatible(model=model))

    @pytest.mark.parametrize(
        "api_base",
        [
            "https://opencode.ai/zen",
            "https://opencode.ai/zen/",
            "https://opencode.ai/zen/v1",
            "https://opencode.ai/zen/v1/",
            "  https://opencode.ai/zen/v1  ",
            "https://OpenCode.AI/zen/v1",
        ],
    )
    def test_gateway_path_forms_match(self, api_base):
        assert _uses_opencode_zen_hy3(_compatible(api_base=api_base))

    def test_bare_zen_path_without_trailing_segment_matches(self):
        """Regression: ``/zen`` with no trailing segment is the Zen gateway.

        A review note claimed this form was mishandled. ``path.rstrip("/")``
        normalises ``/zen`` and ``/zen/`` to ``/zen``, which the equality arm
        accepts, so both the HY3 workaround and JSON mode engage.
        """
        config = _compatible(api_base="https://opencode.ai/zen")
        assert _uses_opencode_zen_hy3(config)
        assert _openai_compatible_supports_json_mode(config)

    @pytest.mark.parametrize(
        "api_base",
        [
            "https://evil-opencode.ai/zen/v1",  # lookalike registrable domain
            "https://opencode.ai.evil.com/zen/v1",  # host as a left-hand label
            "https://zen.opencode.ai/zen/v1",  # subdomain, not the exact host
            "https://opencode.ai/zenith/v1",  # prefixed but different path
            "https://opencode.ai/v1",  # right host, not the Zen gateway
            "https://opencode.ai",  # right host, no path at all
            "https://example.com/zen/v1",  # unrelated host
        ],
    )
    def test_lookalike_hosts_and_paths_do_not_match(self, api_base):
        config = _compatible(api_base=api_base)
        assert not _uses_opencode_zen_hy3(config)
        assert not _openai_compatible_supports_json_mode(config)

    @pytest.mark.parametrize("model", ["gpt-4o", "hy3-turbo", "qwen2.5"])
    def test_other_models_on_the_zen_gateway_do_not_match(self, model):
        config = _compatible(model=model)
        assert not _uses_opencode_zen_hy3(config)
        # opencode.ai is not itself a JSON-mode-verified host: only the HY3
        # route on it is allowlisted.
        assert not _openai_compatible_supports_json_mode(config)

    def test_other_providers_never_match(self):
        assert not _uses_opencode_zen_hy3(
            LLMConfig(
                provider="openai",
                model="hy3-free",
                api_key="k",
                api_base="https://opencode.ai/zen/v1",
            )
        )

    def test_missing_api_base_does_not_match(self):
        assert not _uses_opencode_zen_hy3(_compatible(api_base=None))

    def test_route_reads_the_model_allowlist_constant(self):
        """Matching must come from the constant, not an inlined literal."""
        with patch("app.llm.OPENCODE_ZEN_HY3_MODELS", frozenset({"hy4"})):
            assert not _uses_opencode_zen_hy3(_compatible(model="hy3-free"))
            assert _uses_opencode_zen_hy3(_compatible(model="hy4"))

    def test_route_reads_the_host_constant(self):
        with patch("app.llm.OPENCODE_ZEN_HOST", "zen.example.com"):
            assert not _uses_opencode_zen_hy3(_compatible())
            assert _uses_opencode_zen_hy3(
                _compatible(api_base="https://zen.example.com/zen/v1")
            )


class TestJsonModeVerifiedHosts:
    """JSON mode is opt-in: only verified hosts (and Zen HY3) get it."""

    @pytest.mark.parametrize("host", sorted(JSON_MODE_VERIFIED_HOSTS))
    def test_every_verified_host_gets_json_mode(self, host):
        assert _openai_compatible_supports_json_mode(
            _compatible(model="step-2", api_base=f"https://{host}/v1")
        )

    def test_stepfun_gets_json_mode(self):
        assert _openai_compatible_supports_json_mode(
            _compatible(model="step-2-16k", api_base="https://api.stepfun.com/v1")
        )

    @pytest.mark.parametrize(
        "api_base",
        [
            "https://llm.internal.example.com/v1",
            "http://localhost:11434/v1",
            "https://api.stepfun.com.evil.com/v1",  # verified host as a prefix label
            "https://not-api.stepfun.com/v1",  # lookalike registrable domain
            None,
        ],
    )
    def test_unknown_endpoints_do_not_get_json_mode(self, api_base):
        assert not _openai_compatible_supports_json_mode(
            _compatible(model="some-model", api_base=api_base)
        )

    def test_non_compatible_providers_do_not_use_the_allowlist(self):
        assert not _openai_compatible_supports_json_mode(
            LLMConfig(
                provider="openai",
                model="gpt-4o",
                api_key="k",
                api_base="https://api.stepfun.com/v1",
            )
        )

    def test_json_mode_reads_the_verified_hosts_constant(self):
        """Matching must come from the constant, not an inlined literal."""
        with patch("app.llm.JSON_MODE_VERIFIED_HOSTS", frozenset({"api.example.com"})):
            assert not _openai_compatible_supports_json_mode(
                _compatible(model="step-2", api_base="https://api.stepfun.com/v1")
            )
            assert _openai_compatible_supports_json_mode(
                _compatible(model="step-2", api_base="https://api.example.com/v1")
            )


class TestGetLlmConfigApiBase:
    """Present-but-null api_base must fall back to the env default (issue #909 #3).

    ``stored.get("api_base", default)`` returns None when the key is present
    with a null value — which is exactly what an explicit "clear the Base URL"
    writes. The router's ``_effective_api_base`` already handles this; the
    runtime path in llm.py must agree so a cleared Base URL falls back to
    LLM_API_BASE instead of reaching LiteLLM as None.
    """

    def test_present_null_api_base_falls_back_to_env_default(self, monkeypatch):
        from app.llm import get_llm_config

        class FakeSettings:
            llm_provider = "openai"
            llm_model = "gpt-4o"
            llm_api_key = "env-key"
            llm_api_base = "https://env-default.example/v1"
            reasoning_effort = None

        monkeypatch.setattr("app.llm.load_config_file", lambda: {"api_base": None})
        monkeypatch.setattr("app.llm.settings", FakeSettings())

        config = get_llm_config()

        assert config.api_base == "https://env-default.example/v1"

    def test_explicit_stored_api_base_wins_over_env_default(self, monkeypatch):
        from app.llm import get_llm_config

        class FakeSettings:
            llm_provider = "openai"
            llm_model = "gpt-4o"
            llm_api_key = "env-key"
            llm_api_base = "https://env-default.example/v1"
            reasoning_effort = None

        monkeypatch.setattr(
            "app.llm.load_config_file",
            lambda: {"api_base": "https://stored.example/v1"},
        )
        monkeypatch.setattr("app.llm.settings", FakeSettings())

        config = get_llm_config()

        assert config.api_base == "https://stored.example/v1"

    def test_absent_api_base_key_uses_env_default(self, monkeypatch):
        from app.llm import get_llm_config

        class FakeSettings:
            llm_provider = "openai"
            llm_model = "gpt-4o"
            llm_api_key = "env-key"
            llm_api_base = "https://env-default.example/v1"
            reasoning_effort = None

        monkeypatch.setattr("app.llm.load_config_file", lambda: {})
        monkeypatch.setattr("app.llm.settings", FakeSettings())

        config = get_llm_config()

        assert config.api_base == "https://env-default.example/v1"


# ---------------------------------------------------------------------------
# Output-token parameter name (issue #1030)
# ---------------------------------------------------------------------------

MAX_TOKENS_REJECTION = (
    "OpenAIException - Unsupported parameter: 'max_tokens' is not supported "
    "with this model. Use 'max_completion_tokens' instead."
)


def _text_response(text: str = "pong") -> MagicMock:
    choice = MagicMock()
    choice.message.content = text
    response = MagicMock()
    response.choices = [choice]
    return response


def _bad_request(message: str, provider: str = "openai") -> Exception:
    import litellm

    return litellm.BadRequestError(message, model="some-model", llm_provider=provider)


class TestOutputTokenParameter:
    """LiteLLM only remaps ``max_tokens`` -> ``max_completion_tokens`` for model
    names it recognises, so an unknown or new OpenAI model got the raw
    ``max_tokens`` and OpenAI rejected it (issue #1030). The native OpenAI
    provider now always sends ``max_completion_tokens``.
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "model", ["gpt-4o", "gpt-6.1-sol", "o5-mini", "gpt-5-chat-latest"]
    )
    async def test_health_check_openai_sends_max_completion_tokens(self, model):
        from app.llm import check_llm_health

        config = LLMConfig(provider="openai", model=model, api_key="sk-test")
        acompletion = AsyncMock(return_value=_text_response())

        with patch("app.llm.litellm.acompletion", acompletion):
            result = await check_llm_health(config)

        assert result["healthy"] is True
        kwargs = acompletion.call_args.kwargs
        assert kwargs["max_completion_tokens"] == 64
        assert "max_tokens" not in kwargs

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("provider", "model", "api_base"),
        [
            ("anthropic", "claude-sonnet-4-5", None),
            ("gemini", "gemini-2.5-flash", None),
            ("deepseek", "deepseek-chat", None),
            ("openrouter", "openai/gpt-5", None),
            ("openai_compatible", "local-model", "http://localhost:8080/v1"),
            # A custom endpoint behind the openai provider (llama.cpp, vLLM,
            # an older compatible server) keeps the portable max_tokens.
            ("openai", "local-model", "http://localhost:8080/v1"),
        ],
    )
    async def test_health_check_other_providers_keep_max_tokens(
        self, provider, model, api_base
    ):
        from app.llm import check_llm_health

        config = LLMConfig(
            provider=provider, model=model, api_key="key", api_base=api_base
        )
        acompletion = AsyncMock(return_value=_text_response())

        with patch("app.llm.litellm.acompletion", acompletion):
            await check_llm_health(config)

        kwargs = acompletion.call_args.kwargs
        assert kwargs["max_tokens"] == 64
        assert "max_completion_tokens" not in kwargs

    @pytest.mark.asyncio
    async def test_health_check_openai_with_explicit_openai_base(self):
        from app.llm import check_llm_health

        config = LLMConfig(
            provider="openai",
            model="o5-mini",
            api_key="sk-test",
            api_base="https://api.openai.com/v1",
        )
        acompletion = AsyncMock(return_value=_text_response())

        with patch("app.llm.litellm.acompletion", acompletion):
            await check_llm_health(config)

        kwargs = acompletion.call_args.kwargs
        assert kwargs["max_completion_tokens"] == 64
        assert "max_tokens" not in kwargs

    @pytest.mark.asyncio
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_complete_keeps_the_clamped_value_under_the_new_key(
        self, mock_get_router, _mock_supports_temp
    ):
        from app.llm import complete

        config = LLMConfig(provider="openai", model="o5-mini", api_key="sk-test")
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response("Hello"))
        mock_get_router.return_value = (router, config)

        with patch("app.llm._calculate_timeout", return_value=90) as calc_timeout:
            await complete(prompt="Hi", max_tokens=2048)

        kwargs = router.acompletion.call_args.kwargs
        assert kwargs["max_completion_tokens"] == 2048
        assert "max_tokens" not in kwargs
        # The timeout scaling still sees the plain token budget.
        calc_timeout.assert_called_once_with("completion", 2048, "openai")

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm.get_router")
    async def test_complete_json_openai_sends_max_completion_tokens(
        self, mock_get_router, _mock_supports_json
    ):
        from app.llm import complete_json

        config = LLMConfig(provider="openai", model="o5-mini", api_key="sk-test")
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response('{"ok": true}'))
        mock_get_router.return_value = (router, config)

        result = await complete_json(
            prompt="Extract", max_tokens=3000, schema_type="keywords"
        )

        assert result == {"ok": True}
        kwargs = router.acompletion.call_args.kwargs
        assert kwargs["max_completion_tokens"] == 3000
        assert "max_tokens" not in kwargs

    @pytest.mark.asyncio
    @pytest.mark.parametrize("provider", ["anthropic", "gemini"])
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_complete_other_providers_keep_max_tokens(
        self, mock_get_router, _mock_supports_temp, provider
    ):
        from app.llm import complete

        config = LLMConfig(provider=provider, model="some-model", api_key="key")
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response("Hello"))
        mock_get_router.return_value = (router, config)

        await complete(prompt="Hi", max_tokens=2048)

        kwargs = router.acompletion.call_args.kwargs
        assert kwargs["max_tokens"] == 2048
        assert "max_completion_tokens" not in kwargs

    def test_litellm_passes_max_completion_tokens_through_for_openai(self):
        """Pin the LiteLLM behaviour the fix relies on: known and unknown models
        alike keep ``max_completion_tokens`` for the openai provider."""
        from litellm.utils import get_optional_params

        for model in ("gpt-4o", "gpt-4.1", "gpt-5", "o5-mini", "gpt-5-chat-latest"):
            params = get_optional_params(
                model=model, custom_llm_provider="openai", max_completion_tokens=64
            )
            assert params["max_completion_tokens"] == 64, model
            assert "max_tokens" not in params, model


class TestReasoningEffortThinkingBudget:
    """A stored reasoning_effort outlives the model it was set for (the gpt-5
    migration persists ``minimal``). On Anthropic LiteLLM turns it into a
    thinking budget of at least 1024 tokens, and Anthropic rejects any call
    whose ``max_tokens`` does not exceed it. The 64-token health probe always
    did, so /status reported llm_healthy:false.
    """

    @pytest.mark.asyncio
    async def test_health_probe_omits_reasoning_effort_on_anthropic(self):
        from app.llm import check_llm_health

        config = LLMConfig(
            provider="anthropic",
            model="claude-haiku-4-5-20251001",
            api_key="sk-ant-test",
            reasoning_effort="minimal",
        )
        acompletion = AsyncMock(return_value=_text_response())

        with patch("app.llm.litellm.acompletion", acompletion):
            result = await check_llm_health(config)

        assert result["healthy"] is True
        kwargs = acompletion.call_args.kwargs
        assert kwargs["max_tokens"] == 64
        assert "reasoning_effort" not in kwargs

    @pytest.mark.asyncio
    async def test_health_probe_still_sends_reasoning_effort_to_openai(self):
        """gpt-5 needs ``minimal`` or its 64 tokens go to hidden reasoning."""
        from app.llm import check_llm_health

        config = LLMConfig(
            provider="openai",
            model="gpt-5-nano-2025-08-07",
            api_key="sk-test",
            reasoning_effort="minimal",
        )
        acompletion = AsyncMock(return_value=_text_response())

        with patch("app.llm.litellm.acompletion", acompletion):
            await check_llm_health(config)

        assert acompletion.call_args.kwargs["reasoning_effort"] == "minimal"

    @pytest.mark.parametrize(
        ("effort", "max_tokens", "sent"),
        [
            ("minimal", 64, False),
            ("minimal", 1024, False),
            ("minimal", 1025, True),
            ("low", 500, False),
            ("medium", 2048, False),
            ("medium", 4096, True),
            ("high", 4096, False),
            ("high", 8192, True),
        ],
    )
    def test_anthropic_sends_effort_only_above_the_thinking_budget(
        self, effort, max_tokens, sent
    ):
        from app.llm import _reasoning_effort_kwarg

        config = LLMConfig(provider="anthropic", model="claude-sonnet-4-5", api_key="k")

        result = _reasoning_effort_kwarg(config, effort, max_tokens)

        assert result == ({"reasoning_effort": effort} if sent else {})

    def test_effort_is_omitted_when_unset_and_passed_through_elsewhere(self):
        from app.llm import _reasoning_effort_kwarg

        anthropic = LLMConfig(provider="anthropic", model="m", api_key="k")
        openai = LLMConfig(provider="openai", model="gpt-5-mini", api_key="k")

        assert _reasoning_effort_kwarg(anthropic, None, 4096) == {}
        assert _reasoning_effort_kwarg(openai, "minimal", 64) == {
            "reasoning_effort": "minimal"
        }

    @pytest.mark.parametrize(
        ("effort", "max_tokens", "sent"),
        [
            ("minimal", 64, False),
            ("high", 1024, False),
            ("high", 1025, True),
            ("medium", 4096, True),
        ],
    )
    def test_claude_on_openrouter_sends_effort_only_above_its_smallest_budget(
        self, effort, max_tokens, sent
    ):
        """OpenRouter sizes Claude's thinking budget from max_tokens, never
        below 1024, and max_tokens must be above the budget."""
        from app.llm import _reasoning_effort_kwarg

        config = LLMConfig(
            provider="openrouter", model="anthropic/claude-sonnet-4.5", api_key="k"
        )

        result = _reasoning_effort_kwarg(config, effort, max_tokens)

        assert result == ({"reasoning_effort": effort} if sent else {})

    def test_claude_on_openrouter_thinks_without_a_temperature(self):
        from app.llm import _apply_reasoning_effort

        claude = LLMConfig(
            provider="openrouter", model="anthropic/claude-sonnet-4.5", api_key="k"
        )
        thinking: dict = {"temperature": 0.2}
        _apply_reasoning_effort(claude, thinking, "medium", 4096)
        assert thinking == {"reasoning_effort": "medium"}

        # Too short to think: the effort is left out and the temperature stays.
        probe: dict = {"temperature": 0.2}
        _apply_reasoning_effort(claude, probe, "medium", 64)
        assert probe == {"temperature": 0.2}

    def test_other_models_on_openrouter_are_sent_as_before(self):
        from app.llm import _apply_reasoning_effort

        gemini = LLMConfig(
            provider="openrouter", model="google/gemini-2.5-pro", api_key="k"
        )
        kwargs: dict = {"temperature": 0.2}
        _apply_reasoning_effort(gemini, kwargs, "low", 64)
        assert kwargs == {"temperature": 0.2, "reasoning_effort": "low"}

    @pytest.mark.asyncio
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_complete_omits_effort_when_max_tokens_is_below_the_budget(
        self, mock_get_router, _mock_supports_temp
    ):
        from app.llm import complete

        config = LLMConfig(
            provider="anthropic",
            model="claude-haiku-4-5-20251001",
            api_key="k",
            reasoning_effort="medium",
        )
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response("Hello"))
        mock_get_router.return_value = (router, config)

        await complete(prompt="Hi", max_tokens=500)
        assert "reasoning_effort" not in router.acompletion.call_args.kwargs

        await complete(prompt="Hi", max_tokens=4096)
        assert router.acompletion.call_args.kwargs["reasoning_effort"] == "medium"


class TestThinkingDropsTemperature:
    """Anthropic rejects extended thinking with a temperature other than 1, so
    a request that carries ``reasoning_effort`` must go out without it.
    """

    @pytest.mark.asyncio
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_complete_drops_temperature_when_thinking_is_sent(
        self, mock_get_router, _mock_supports_temp
    ):
        from app.llm import complete

        config = LLMConfig(
            provider="anthropic",
            model="claude-haiku-4-5-20251001",
            api_key="k",
            reasoning_effort="minimal",
        )
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response("Hello"))
        mock_get_router.return_value = (router, config)

        await complete(prompt="Hi", max_tokens=4096, temperature=0.1)

        kwargs = router.acompletion.call_args.kwargs
        assert kwargs["reasoning_effort"] == "minimal"
        assert "temperature" not in kwargs

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_complete_json_drops_temperature_when_thinking_is_sent(
        self, mock_get_router, _mock_supports_temp, _mock_supports_json
    ):
        from app.llm import complete_json

        config = LLMConfig(
            provider="anthropic",
            model="claude-haiku-4-5-20251001",
            api_key="k",
            reasoning_effort="minimal",
        )
        router = MagicMock()
        router.acompletion = AsyncMock(return_value=_text_response('{"ok": true}'))
        mock_get_router.return_value = (router, config)

        await complete_json(prompt="Extract", max_tokens=4096, schema_type="keywords")

        kwargs = router.acompletion.call_args.kwargs
        assert kwargs["reasoning_effort"] == "minimal"
        assert "temperature" not in kwargs

    @pytest.mark.asyncio
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_temperature_is_kept_when_thinking_is_not_sent(
        self, mock_get_router, _mock_supports_temp
    ):
        """Below the thinking budget the effort is omitted, so temperature stays;
        other providers keep both."""
        from app.llm import complete

        for provider, max_tokens in (("anthropic", 500), ("openai", 4096)):
            config = LLMConfig(
                provider=provider,
                model="some-model",
                api_key="k",
                reasoning_effort="minimal",
            )
            router = MagicMock()
            router.acompletion = AsyncMock(return_value=_text_response("Hello"))
            mock_get_router.return_value = (router, config)

            await complete(prompt="Hi", max_tokens=max_tokens, temperature=0.1)

            kwargs = router.acompletion.call_args.kwargs
            assert kwargs["temperature"] == 0.1
            assert ("reasoning_effort" in kwargs) is (provider == "openai")


class TestMaxTokensRejectionFallback:
    """Azure, OpenRouter and compatible servers that front a reasoning model
    reject ``max_tokens`` with a 400 that names ``max_completion_tokens``. The
    call is retried exactly once with the kwarg swapped (issue #1030)."""

    @staticmethod
    def _config(provider: str) -> LLMConfig:
        return LLMConfig(provider=provider, model="some-model", api_key="key")

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "provider", ["azure_foundry", "openai_compatible", "openrouter", "openai"]
    )
    async def test_retries_once_with_max_completion_tokens(self, provider):
        from app.llm import _route_acompletion

        response = _text_response()
        transport = MagicMock()
        transport.acompletion = AsyncMock(
            side_effect=[_bad_request(MAX_TOKENS_REJECTION), response]
        )

        result = await _route_acompletion(
            self._config(provider),
            transport,
            model="primary",
            messages=[],
            max_tokens=4096,
            timeout=30,
        )

        assert result is response
        assert transport.acompletion.await_count == 2
        first, second = (c.kwargs for c in transport.acompletion.call_args_list)
        assert first["max_tokens"] == 4096
        assert "max_completion_tokens" not in first
        assert second["max_completion_tokens"] == 4096
        assert "max_tokens" not in second
        # Everything else is passed through untouched.
        assert second["model"] == "primary"
        assert second["timeout"] == 30

    @pytest.mark.asyncio
    async def test_other_bad_requests_are_reraised_without_retry(self):
        from app.llm import _route_acompletion

        error = _bad_request(
            "OpenAIException - This model's maximum context length is 8192 "
            "tokens. However, you requested 9000 tokens (max_tokens)."
        )
        transport = MagicMock()
        transport.acompletion = AsyncMock(side_effect=error)

        with pytest.raises(type(error)) as exc_info:
            await _route_acompletion(
                self._config("azure_foundry"), transport, max_tokens=4096
            )

        assert exc_info.value is error
        assert transport.acompletion.await_count == 1

    @pytest.mark.asyncio
    async def test_reverse_rejection_is_not_retried(self):
        """A server that rejects ``max_completion_tokens`` and asks for
        ``max_tokens`` must not be answered with another swap."""
        from app.llm import _route_acompletion

        error = _bad_request(
            "Unsupported parameter: 'max_completion_tokens' is not supported "
            "with this model. Use 'max_tokens' instead."
        )
        transport = MagicMock()
        transport.acompletion = AsyncMock(side_effect=error)

        with pytest.raises(type(error)):
            await _route_acompletion(
                self._config("openai_compatible"),
                transport,
                max_completion_tokens=4096,
            )

        assert transport.acompletion.await_count == 1

    @pytest.mark.asyncio
    async def test_no_retry_when_max_tokens_was_not_sent(self):
        from app.llm import _route_acompletion

        error = _bad_request(MAX_TOKENS_REJECTION)
        transport = MagicMock()
        transport.acompletion = AsyncMock(side_effect=error)

        with pytest.raises(type(error)):
            await _route_acompletion(
                self._config("openai_compatible"),
                transport,
                max_completion_tokens=4096,
            )

        assert transport.acompletion.await_count == 1

    @pytest.mark.asyncio
    async def test_retries_only_once(self):
        from app.llm import _route_acompletion

        second = _bad_request(MAX_TOKENS_REJECTION)
        transport = MagicMock()
        transport.acompletion = AsyncMock(
            side_effect=[_bad_request(MAX_TOKENS_REJECTION), second]
        )

        with pytest.raises(type(second)) as exc_info:
            await _route_acompletion(
                self._config("azure_foundry"), transport, max_tokens=4096
            )

        assert exc_info.value is second
        assert transport.acompletion.await_count == 2

    @pytest.mark.asyncio
    async def test_non_bad_request_errors_are_not_retried(self):
        from app.llm import _route_acompletion

        transport = MagicMock()
        transport.acompletion = AsyncMock(side_effect=ValueError(MAX_TOKENS_REJECTION))

        with pytest.raises(ValueError):
            await _route_acompletion(
                self._config("azure_foundry"), transport, max_tokens=4096
            )

        assert transport.acompletion.await_count == 1

    @pytest.mark.asyncio
    async def test_health_check_recovers_for_openai_compatible(self):
        from app.llm import check_llm_health

        config = LLMConfig(
            provider="openai_compatible",
            model="reasoning-model",
            api_key="key",
            api_base="https://compat.example/v1",
        )
        acompletion = AsyncMock(
            side_effect=[_bad_request(MAX_TOKENS_REJECTION), _text_response()]
        )

        with patch("app.llm.litellm.acompletion", acompletion):
            result = await check_llm_health(config)

        assert result["healthy"] is True
        assert acompletion.await_count == 2
        assert acompletion.call_args.kwargs["max_completion_tokens"] == 64

    @pytest.mark.asyncio
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_complete_recovers_for_azure(
        self, mock_get_router, _mock_supports_temp
    ):
        from app.llm import complete

        config = self._config("azure_foundry")
        router = MagicMock()
        router.acompletion = AsyncMock(
            side_effect=[_bad_request(MAX_TOKENS_REJECTION), _text_response("Hello")]
        )
        mock_get_router.return_value = (router, config)

        result = await complete(prompt="Hi", max_tokens=2048)

        assert result == "Hello"
        assert router.acompletion.await_count == 2
        assert router.acompletion.call_args.kwargs["max_completion_tokens"] == 2048


# Messages servers send for a parameter they refuse, as LiteLLM relays them.
TEMPERATURE_REJECTIONS = [
    "AnthropicException - `temperature` is deprecated for this model.",
    "OpenAIException - Unsupported value: 'temperature' does not support 0.1 "
    "with this model. Only the default (1) value is supported.",
    'GroqException - {"error": {"message": "temperature is not supported"}}',
    # Names thinking too; the temperature is what has to go.
    "OpenrouterException - `temperature` may only be set to 1 when thinking "
    "is enabled.",
]
EFFORT_REJECTIONS = [
    "AnthropicException - `max_tokens` must be greater than `thinking.budget_tokens`.",
    'Ollama_chatException - {"error": "registry.ollama.ai/library/llama3 does '
    'not support thinking"}',
    "OpenAIException - Unrecognized request argument supplied: reasoning_effort",
    'GeminiException - {"error": {"message": "Unknown name \\"thinkingConfig\\": '
    'Cannot find field."}}',
    "OpenAIException - Unsupported value: 'reasoning_effort' does not support "
    "'minimal' with this model.",
]


class TestRejectedParameterFallback:
    """A model's name does not say what it accepts (a preview model, a renamed
    deployment, a local id). When the server answers 400 naming an optional
    parameter that was sent, the call is made again without it."""

    @staticmethod
    def _config(provider: str = "openai_compatible") -> LLMConfig:
        return LLMConfig(provider=provider, model="opus-next", api_key="key")

    @staticmethod
    def _transport(*outcomes: Any) -> MagicMock:
        transport = MagicMock()
        transport.acompletion = AsyncMock(side_effect=list(outcomes))
        return transport

    @pytest.mark.asyncio
    @pytest.mark.parametrize("message", TEMPERATURE_REJECTIONS)
    async def test_a_refused_temperature_is_left_out(self, message: str) -> None:
        from app.llm import _route_acompletion

        response = _text_response()
        transport = self._transport(_bad_request(message), response)

        result = await _route_acompletion(
            self._config(),
            transport,
            model="primary",
            max_tokens=4096,
            temperature=0.1,
            reasoning_effort="low",
        )

        assert result is response
        first, second = (c.kwargs for c in transport.acompletion.call_args_list)
        assert first["temperature"] == 0.1
        assert second == {
            "model": "primary",
            "max_tokens": 4096,
            "reasoning_effort": "low",
        }

    @pytest.mark.asyncio
    @pytest.mark.parametrize("message", EFFORT_REJECTIONS)
    async def test_a_refused_reasoning_effort_is_left_out(self, message: str) -> None:
        from app.llm import _route_acompletion

        response = _text_response()
        transport = self._transport(_bad_request(message), response)

        result = await _route_acompletion(
            self._config(),
            transport,
            model="primary",
            max_tokens=64,
            temperature=0.1,
            reasoning_effort="low",
        )

        assert result is response
        assert transport.acompletion.call_args_list[1].kwargs == {
            "model": "primary",
            "max_tokens": 64,
            "temperature": 0.1,
        }

    @pytest.mark.asyncio
    async def test_each_refused_parameter_is_dropped_in_turn(self) -> None:
        from app.llm import _route_acompletion

        response = _text_response()
        transport = self._transport(
            _bad_request(MAX_TOKENS_REJECTION),
            _bad_request(TEMPERATURE_REJECTIONS[0]),
            _bad_request(EFFORT_REJECTIONS[0]),
            response,
        )

        result = await _route_acompletion(
            self._config(),
            transport,
            model="primary",
            max_tokens=4096,
            temperature=0.1,
            reasoning_effort="low",
        )

        assert result is response
        assert transport.acompletion.call_args.kwargs == {
            "model": "primary",
            "max_completion_tokens": 4096,
        }

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "message",
        [
            "OpenAIException - This model's maximum context length is 8192 tokens.",
            "AnthropicException - prompt is too long: 250000 tokens > 200000",
            "OpenAIException - Invalid API parameter",
        ],
    )
    async def test_an_unrelated_bad_request_is_not_retried(self, message: str) -> None:
        from app.llm import _route_acompletion

        error = _bad_request(message)
        transport = self._transport(error)

        with pytest.raises(type(error)) as exc_info:
            await _route_acompletion(
                self._config(),
                transport,
                max_tokens=4096,
                temperature=0.1,
                reasoning_effort="low",
            )

        assert exc_info.value is error
        assert transport.acompletion.await_count == 1

    @pytest.mark.asyncio
    async def test_a_parameter_that_was_not_sent_is_not_retried(self) -> None:
        from app.llm import _route_acompletion

        error = _bad_request(TEMPERATURE_REJECTIONS[0])
        transport = self._transport(error)

        with pytest.raises(type(error)):
            await _route_acompletion(self._config(), transport, max_tokens=4096)

        assert transport.acompletion.await_count == 1

    @pytest.mark.asyncio
    async def test_a_server_that_keeps_refusing_is_asked_once_per_parameter(
        self,
    ) -> None:
        from app.llm import _route_acompletion

        error = _bad_request(TEMPERATURE_REJECTIONS[0])
        transport = self._transport(_bad_request(TEMPERATURE_REJECTIONS[0]), error)

        with pytest.raises(type(error)) as exc_info:
            await _route_acompletion(
                self._config(), transport, max_tokens=4096, temperature=0.1
            )

        assert exc_info.value is error
        assert transport.acompletion.await_count == 2

    @pytest.mark.asyncio
    async def test_the_connection_test_recovers_the_same_way(self) -> None:
        from app.llm import check_llm_health

        config = LLMConfig(
            provider="openrouter",
            model="stealth/horizon-alpha",
            api_key="sk-or-test",
            reasoning_effort="high",
        )
        acompletion = AsyncMock(
            side_effect=[_bad_request(EFFORT_REJECTIONS[0]), _text_response()]
        )

        with patch("app.llm.litellm.acompletion", acompletion):
            result = await check_llm_health(config)

        assert result["healthy"] is True
        first, second = (c.kwargs for c in acompletion.call_args_list)
        assert first["reasoning_effort"] == "high"
        assert "reasoning_effort" not in second

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=True)
    @patch("app.llm.get_router")
    async def test_a_json_call_recovers_on_every_attempt(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(provider="anthropic", model="opus-next", api_key="k")
        router = self._transport(
            _bad_request(TEMPERATURE_REJECTIONS[0]),
            _text_response("not json"),
            _bad_request(TEMPERATURE_REJECTIONS[0]),
            _text_response('{"ok": true}'),
        )
        mock_get_router.return_value = (router, config)

        result = await complete_json(prompt="Extract", schema_type="keywords")

        assert result == {"ok": True}
        sent = ["temperature" in c.kwargs for c in router.acompletion.call_args_list]
        assert sent == [True, False, True, False]


class TestOllamaThinkingDefault:
    """Ollama turns thinking on for any model that supports it when a request
    leaves ``think`` out (qwen3.x, gemma4). Thinking spends the same output
    budget as the answer, so the 64-token health probe returned only thinking
    text and structured calls came back empty or cut off. With no effort set,
    requests ask for no thinking: ``reasoning_effort="none"``, which LiteLLM
    sends to Ollama as ``think: false``. Ollama rejects ``think`` only when it
    is true on a model that cannot think, so false is safe for every model.
    """

    @pytest.mark.parametrize(
        ("provider", "model", "effort", "expected"),
        [
            ("ollama", "qwen3.6:27b", None, {"reasoning_effort": "none"}),
            ("ollama", "llama3.2", "", {"reasoning_effort": "none"}),
            # An effort the user chose still decides.
            ("ollama", "qwen3.6:27b", "low", {"reasoning_effort": "low"}),
            ("ollama", "qwen3.6:27b", "minimal", {"reasoning_effort": "minimal"}),
            # gpt-oss always reasons; Ollama takes only a level for it.
            ("ollama", "gpt-oss:20b", None, {}),
            # Other providers keep omitting the parameter.
            ("openai_compatible", "qwen3.6:27b", None, {}),
            ("openai", "gpt-5-nano-2025-08-07", None, {}),
        ],
    )
    def test_effort_kwarg(self, provider, model, effort, expected) -> None:
        from app.llm import _reasoning_effort_kwarg

        config = LLMConfig(provider=provider, model=model, api_key="")
        assert _reasoning_effort_kwarg(config, effort, 4096) == expected

    @pytest.mark.asyncio
    async def test_health_probe_asks_ollama_not_to_think(self) -> None:
        from app.llm import check_llm_health

        config = LLMConfig(
            provider="ollama",
            model="qwen3.6:27b",
            api_key="",
            api_base="http://localhost:11434",
        )
        acompletion = AsyncMock(return_value=_text_response())

        with patch("app.llm.litellm.acompletion", acompletion):
            await check_llm_health(config)

        assert acompletion.call_args.kwargs["reasoning_effort"] == "none"

    @pytest.mark.asyncio
    async def test_json_call_asks_ollama_not_to_think(self, monkeypatch) -> None:
        from app import llm

        config = LLMConfig(
            provider="ollama",
            model="qwen3.6:27b",
            api_key="",
            api_base="http://localhost:11434",
        )
        monkeypatch.setattr(llm, "get_llm_config", lambda: config)
        acompletion = AsyncMock(return_value=_text_response('{"ok": true}'))

        with patch("app.llm.litellm.acompletion", acompletion):
            result = await llm.complete_json("Return JSON.")

        assert result == {"ok": True}
        assert acompletion.call_args.kwargs["reasoning_effort"] == "none"


class TestHealthProbeOnModelsThatReasonByDefault:
    """gpt-6-luna (the default OpenAI model since gpt-5-nano retires on
    2026-12-11) reasons at medium effort unless told otherwise, which leaves
    the 64-token connection probe no room to answer. With no effort set, the
    probe asks for none when the model map says the model supports it."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("model", "effort", "sent"),
        [
            ("gpt-6-luna", None, "none"),
            ("gpt-6-luna", "low", "low"),
            # Left by the gpt-5 migration; gpt-6-luna has no minimal level.
            ("gpt-6-luna", "minimal", "none"),
            ("gpt-5-nano-2025-08-07", "minimal", "minimal"),
            # No "none" level: the probe keeps omitting the parameter.
            ("gpt-5-nano-2025-08-07", None, None),
        ],
    )
    async def test_probe_effort(self, model, effort, sent) -> None:
        from app.llm import check_llm_health

        config = LLMConfig(
            provider="openai", model=model, api_key="sk-test", reasoning_effort=effort
        )
        acompletion = AsyncMock(return_value=_text_response())

        with patch("app.llm.litellm.acompletion", acompletion):
            result = await check_llm_health(config)

        assert result["healthy"] is True
        assert acompletion.call_args.kwargs.get("reasoning_effort") == sent


def test_default_model_matches_the_example_env() -> None:
    from pathlib import Path

    from app.config import Settings

    example = Path(__file__).parents[2] / ".env.example"
    line = next(
        row for row in example.read_text().splitlines() if row.startswith("LLM_MODEL=")
    )
    assert line == f"LLM_MODEL={Settings.model_fields['llm_model'].default}"
    assert Settings.model_fields["llm_model"].default == "gpt-6-luna"


def _budget_response(
    text: str | None, finish_reason: str, reasoning_tokens: int
) -> MagicMock:
    choice = MagicMock()
    choice.message.content = text
    choice.finish_reason = finish_reason
    response = MagicMock()
    response.choices = [choice]
    response.usage = SimpleNamespace(
        completion_tokens_details=SimpleNamespace(reasoning_tokens=reasoning_tokens)
    )
    return response


class TestCompleteCutAtTheBudget:
    """complete() never hands back text the provider cut at max_tokens."""

    @staticmethod
    async def _complete(
        config: LLMConfig, *responses: MagicMock, max_tokens: int = 4096
    ) -> tuple[str, list[dict[str, Any]]]:
        from app.llm import complete

        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=list(responses))
        with (
            patch("app.llm.get_router", return_value=(router, config)),
            patch("app.llm._supports_temperature", return_value=False),
        ):
            text = await complete(prompt="Letter", max_tokens=max_tokens)
        return text, [call.kwargs for call in router.acompletion.call_args_list]

    async def test_a_cut_answer_is_retried_with_more_room_and_less_thinking(
        self,
    ) -> None:
        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")

        text, calls = await self._complete(
            config,
            _budget_response("I also shipped a Fast", "length", 800),
            _budget_response("Dear team, ... Sincerely, Ada", "stop", 90),
        )

        assert text == "Dear team, ... Sincerely, Ada"
        first, second = calls
        assert "reasoning_effort" not in first
        assert second["reasoning_effort"] == "low"
        assert second["max_tokens"] > first["max_tokens"]

    async def test_an_answer_that_is_only_thinking_is_retried(self) -> None:
        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")

        text, _ = await self._complete(
            config,
            _budget_response(None, "length", 4096),
            _budget_response("Hello", "stop", 0),
        )

        assert text == "Hello"

    async def test_an_answer_cut_twice_fails_instead_of_being_returned(self) -> None:
        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")

        with pytest.raises(ValueError):
            await self._complete(
                config,
                _budget_response("Half a", "length", 800),
                _budget_response("Half a letter", "length", 800),
            )

    async def test_the_same_request_is_not_sent_twice(self) -> None:
        """No more room to give and no thinking to cut: a retry changes nothing."""
        config = LLMConfig(provider="openai_compatible", model="tiny", api_key="k")
        router = MagicMock()
        router.acompletion = AsyncMock(
            return_value=_budget_response("Half a", "length", 0)
        )
        from app.llm import complete

        with (
            patch("app.llm.get_router", return_value=(router, config)),
            patch("app.llm._supports_temperature", return_value=False),
            pytest.raises(ValueError),
        ):
            await complete(prompt="Letter", max_tokens=4096)

        assert router.acompletion.await_count == 1

    async def test_a_finished_answer_is_asked_for_once(self) -> None:
        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")

        text, calls = await self._complete(
            config, _budget_response("Done.", "stop", 700)
        )

        assert text == "Done."
        assert len(calls) == 1


class TestOutputBudgetExhausted:
    """A response cut at max_tokens is retried with the cause named, and an
    Anthropic model whose thinking used the budget retries at low effort."""

    @staticmethod
    def _router(*responses: MagicMock) -> MagicMock:
        router = MagicMock()
        router.acompletion = AsyncMock(side_effect=list(responses))
        return router

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_anthropic_thinking_exhaustion_retries_at_low_effort(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")
        router = self._router(
            _budget_response(None, "length", 8192),
            _budget_response('{"ok": true}', "stop", 0),
        )
        mock_get_router.return_value = (router, config)

        result = await complete_json(
            prompt="Diff", max_tokens=8192, schema_type="keywords"
        )

        assert result == {"ok": True}
        first, second = (call.kwargs for call in router.acompletion.call_args_list)
        assert "reasoning_effort" not in first
        assert second["reasoning_effort"] == "low"

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_truncated_answer_reports_exhausted_budget(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")
        truncated = '{"changes": [{"path": "summary"'
        router = self._router(*[_budget_response(truncated, "length", 6141)] * 3)
        mock_get_router.return_value = (router, config)

        with pytest.raises(ValueError, match=r"Output token budget \(8192\) exhausted"):
            await complete_json(prompt="Diff", max_tokens=8192, schema_type="keywords")
        assert router.acompletion.await_count == 3

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_complete_answer_at_the_limit_is_returned(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")
        router = self._router(_budget_response('{"ok": true}', "length", 7000))
        mock_get_router.return_value = (router, config)

        result = await complete_json(
            prompt="Diff", max_tokens=8192, schema_type="keywords"
        )

        assert result == {"ok": True}
        assert router.acompletion.await_count == 1

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_low_effort_sticks_after_a_stop_without_thinking(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(provider="anthropic", model="claude-sonnet-5", api_key="k")
        router = self._router(
            _budget_response(None, "length", 8192),
            _budget_response('{"a": ', "length", 0),
            _budget_response('{"ok": true}', "stop", 0),
        )
        mock_get_router.return_value = (router, config)

        await complete_json(prompt="Diff", max_tokens=8192, schema_type="keywords")

        assert router.acompletion.call_args_list[2].kwargs["reasoning_effort"] == "low"

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_explicit_minimal_effort_is_not_raised(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(
            provider="anthropic",
            model="claude-sonnet-5",
            api_key="k",
            reasoning_effort="minimal",
        )
        router = self._router(
            _budget_response(None, "length", 8192),
            _budget_response('{"ok": true}', "stop", 0),
        )
        mock_get_router.return_value = (router, config)

        await complete_json(prompt="Diff", max_tokens=8192, schema_type="keywords")

        retry = router.acompletion.call_args_list[1].kwargs
        assert retry["reasoning_effort"] == "minimal"

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_effort_unchanged_when_no_thinking_was_reported(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(provider="anthropic", model="claude-haiku-4-5", api_key="k")
        router = self._router(
            _budget_response('{"a": ', "length", 0),
            _budget_response('{"ok": true}', "stop", 0),
        )
        mock_get_router.return_value = (router, config)

        await complete_json(prompt="Diff", max_tokens=8192, schema_type="keywords")

        assert "reasoning_effort" not in router.acompletion.call_args_list[1].kwargs

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_other_providers_keep_their_effort(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(
            provider="openai", model="gpt-5", api_key="k", reasoning_effort="high"
        )
        router = self._router(
            _budget_response(None, "length", 8192),
            _budget_response('{"ok": true}', "stop", 0),
        )
        mock_get_router.return_value = (router, config)

        await complete_json(prompt="Diff", max_tokens=8192, schema_type="keywords")

        assert router.acompletion.call_args_list[1].kwargs["reasoning_effort"] == "high"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("provider", "model"),
        [
            # Claude that thinks by default, reached another way, and any
            # model whose own default is to reason.
            ("openrouter", "anthropic/claude-sonnet-5"),
            ("openrouter", "stealth/horizon-alpha"),
            ("azure_foundry", "my-claude-deployment"),
            ("openai_compatible", "opus-next"),
            ("ollama", "gpt-oss:20b"),
        ],
    )
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_a_model_that_thinks_unasked_retries_at_low_effort(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
        provider: str,
        model: str,
    ) -> None:
        from app.llm import complete_json

        config = LLMConfig(provider=provider, model=model, api_key="k")
        router = self._router(
            _budget_response(None, "length", 8192),
            _budget_response('{"ok": true}', "stop", 0),
        )
        mock_get_router.return_value = (router, config)

        result = await complete_json(
            prompt="Diff", max_tokens=8192, schema_type="keywords"
        )

        assert result == {"ok": True}
        first, second = (call.kwargs for call in router.acompletion.call_args_list)
        assert "reasoning_effort" not in first
        assert second["reasoning_effort"] == "low"

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_a_model_asked_not_to_think_is_not_asked_to_think(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        """Ollama is sent "none" when no effort is set. Low is more than none."""
        from app.llm import complete_json

        config = LLMConfig(provider="ollama", model="qwen3.6:27b", api_key="")
        router = self._router(
            _budget_response(None, "length", 8192),
            _budget_response('{"ok": true}', "stop", 0),
        )
        mock_get_router.return_value = (router, config)

        await complete_json(prompt="Diff", max_tokens=8192, schema_type="keywords")

        sent = [c.kwargs["reasoning_effort"] for c in router.acompletion.call_args_list]
        assert sent == ["none", "none"]

    @pytest.mark.asyncio
    @patch("app.llm._supports_json_mode", return_value=False)
    @patch("app.llm._supports_temperature", return_value=False)
    @patch("app.llm.get_router")
    async def test_thinking_text_counts_when_no_token_count_is_reported(
        self,
        mock_get_router: MagicMock,
        _mock_temp: MagicMock,
        _mock_json: MagicMock,
    ) -> None:
        """Ollama reports no reasoning tokens: the answer is empty and the
        thinking is in ``reasoning_content``."""
        from app.llm import complete_json

        config = LLMConfig(provider="ollama", model="gpt-oss:20b", api_key="")
        thinking_only = _budget_response(None, "length", 0)
        thinking_only.choices[0].message.reasoning_content = "Let me think. " * 40
        router = self._router(
            thinking_only, _budget_response('{"ok": true}', "stop", 0)
        )
        mock_get_router.return_value = (router, config)

        await complete_json(prompt="Diff", max_tokens=8192, schema_type="keywords")

        assert router.acompletion.call_args_list[1].kwargs["reasoning_effort"] == "low"


@pytest.mark.parametrize(
    "model", ["ollama_chat/gpt-oss:20b", "ollama/gpt-oss:20b", "GPT-OSS:20b"]
)
def test_ollama_gpt_oss_gets_no_thinking_default_under_any_name(model: str) -> None:
    """gpt-oss takes only a level; ``think: "none"`` is not one (Fable review)."""
    from app.llm import _reasoning_effort_kwarg

    config = LLMConfig(provider="ollama", model=model, api_key="")
    assert _reasoning_effort_kwarg(config, None, 4096) == {}


@pytest.mark.parametrize(
    ("provider", "model", "effort", "expected"),
    [
        # gpt-6-luna has no minimal level (left on configs by the gpt-5 migration).
        ("openai", "gpt-6-luna", "minimal", {}),
        ("azure_foundry", "gpt-6-luna", "minimal", {}),
        ("openai", "gpt-6-luna", "low", {"reasoning_effort": "low"}),
        ("openai", "gpt-5-nano-2025-08-07", "minimal", {"reasoning_effort": "minimal"}),
    ],
)
def test_an_effort_the_model_map_refuses_is_not_sent(
    provider: str, model: str, effort: str, expected: dict[str, str]
) -> None:
    from app.llm import _reasoning_effort_kwarg

    config = LLMConfig(provider=provider, model=model, api_key="k")
    assert _reasoning_effort_kwarg(config, effort, 4096) == expected


@pytest.mark.parametrize("effort", [None, "minimal"])
def test_probe_asks_azure_gpt_6_luna_for_no_reasoning(effort: str | None) -> None:
    from app.llm import _probe_reasoning_effort

    config = LLMConfig(
        provider="azure_foundry",
        model="gpt-6-luna",
        api_key="k",
        reasoning_effort=effort,
    )
    assert _probe_reasoning_effort(config) == "none"


@pytest.mark.asyncio
@patch("app.llm._appears_truncated", return_value=True)
@patch("app.llm._supports_json_mode", return_value=False)
@patch("app.llm._supports_temperature", return_value=False)
@patch("app.llm.get_router")
async def test_a_parseable_answer_cut_at_the_limit_is_kept_on_the_last_attempt(
    mock_get_router: MagicMock,
    _mock_temp: MagicMock,
    _mock_json: MagicMock,
    _mock_truncated: MagicMock,
) -> None:
    """Before #1098 the last attempt returned a result that looked truncated;
    the budget check made it raise instead (Fable review)."""
    from app.llm import complete_json

    config = LLMConfig(provider="ollama", model="llama3.2", api_key="")
    router = MagicMock()
    router.acompletion = AsyncMock(
        side_effect=[_budget_response('{"keywords": ["Go"]}', "length", 0)] * 3
    )
    mock_get_router.return_value = (router, config)

    result = await complete_json(
        prompt="Extract", max_tokens=512, schema_type="keywords"
    )

    assert result == {"keywords": ["Go"]}
    assert router.acompletion.await_count == 3
