"""LiteLLM wrapper for multi-provider AI support."""

import asyncio
import hmac
import json
import logging
import re
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar
from functools import cache
from types import ModuleType
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, field_validator

from app.ai_budget import remaining_timeout
from app.ai_limits import validate_prompt_size
from app.chatgpt_auth import ChatGPTNotConnectedError
from app.chatgpt_auth import is_connected as chatgpt_is_connected
from app.chatgpt_inference import ChatGPTPlanError, chatgpt_acompletion
from app.claude_cli import ClaudeCliNotFoundError, claude_acompletion
from app.config import (
    OPENAI_API_HOST,
    normalize_provider,
    settings,
    successor_of_retired_model,
)
from app.config_store import load_config_file, save_config_file
from app.crypto import keyed_digest
from app.host_guard import LOOPBACK_HOSTS
from app.redaction import redact_credentials

if TYPE_CHECKING:
    from litellm.router import Router

LITELLM_LOGGER_NAMES = ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy")


def _configure_litellm_logging() -> None:
    """Align LiteLLM logger levels with application settings."""
    numeric_level = getattr(logging, settings.log_llm, logging.WARNING)
    for logger_name in LITELLM_LOGGER_NAMES:
        logging.getLogger(logger_name).setLevel(numeric_level)


@cache
def _litellm() -> ModuleType:
    """Import and configure LiteLLM on first use.

    The import takes about 1 s and 160 MB, and agent mode (the CLI and MCP
    tools) never calls a model, so nothing imports it at module load.
    """
    import litellm

    # After the import, so LiteLLM's own logger setup can't override it.
    _configure_litellm_logging()

    # Let LiteLLM drop provider-unsupported params (reasoning_effort, non-default
    # temperature, etc.) instead of raising UnsupportedParamsError. This replaces
    # the hardcoded per-model compatibility branches this module used to carry.
    litellm.drop_params = True

    # Let LiteLLM auto-drop `thinking_blocks` from assistant messages when required
    # for a given turn (e.g., tool-call turns missing the blocks). Defensive; no
    # current code path sends thinking, but future-proofs the Router.
    litellm.modify_params = True
    return litellm


def __getattr__(name: str) -> Any:
    """Serve ``app.llm.litellm`` (as tests patch it) without importing it eagerly."""
    if name == "litellm":
        return _litellm()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


#: The user's coding agent does the AI work through the CLI or MCP tools; the
#: app itself makes no model calls.
AGENT_PROVIDER = "agent"


class AgentModeError(RuntimeError):
    """A model call was attempted while the agent provider is selected."""


# LLM timeout configuration (seconds) - base values
LLM_TIMEOUT_HEALTH_CHECK = 30
LLM_TIMEOUT_COMPLETION = 120
LLM_TIMEOUT_JSON = 180  # JSON completions may take longer

# JSON-010: JSON extraction safety limits
MAX_JSON_EXTRACTION_RECURSION = 10
MAX_JSON_CONTENT_SIZE = 1024 * 1024  # 1MB

# Default token budget for structured JSON completions (e.g. resume parsing).
# Chosen to accommodate large resumes while staying within most providers'
# output limits. Callers should use get_safe_max_tokens() so this is
# automatically clamped to the model's actual capacity.
DEFAULT_JSON_MAX_TOKENS = 8192

# ---------------------------------------------------------------------------
# OpenAI-compatible endpoint allowlists
#
# Why this exists: custom OpenAI-compatible servers expose no capability
# discovery API, so there is no way to ask an endpoint at runtime whether it
# accepts OpenAI JSON mode (``response_format={"type": "json_object"}``).
# Sending it optimistically to an unverified server can turn a prompt-only JSON
# request that previously worked into a hard 400, so support is opt-in: an
# endpoint gets JSON mode only when it appears below.
#
# Bar for adding an entry: the endpoint must be *verified to support OpenAI JSON
# mode* - a real request against the live endpoint that came back with a
# parseable JSON body. A vendor doc claiming OpenAI compatibility is not enough.
#
# Which constant to edit when adding a provider:
#   * A server that accepts plain OpenAI JSON mode -> add its lowercase
#     hostname to ``JSON_MODE_VERIFIED_HOSTS``. Hosts are compared against the
#     exact parsed hostname of ``api_base``, so lookalike domains such as
#     ``evil-opencode.ai`` never match.
#   * A new OpenCode Zen HY3 model alias -> add it (lowercased) to
#     ``OPENCODE_ZEN_HY3_MODELS``. The Zen route is separate from the plain host
#     allowlist because it also drives a vendor-specific ``no_think`` reasoning
#     switch, and must stay scoped to the exact gateway/model pair.
# ---------------------------------------------------------------------------

#: Exact hostname of the OpenCode Zen gateway.
OPENCODE_ZEN_HOST: str = "opencode.ai"
#: Path prefix identifying the Zen gateway on that host (``/zen``, ``/zen/v1``, ...).
OPENCODE_ZEN_PATH_PREFIX: str = "/zen"
#: Lowercased model names served by Zen's HY3-compatible route.
OPENCODE_ZEN_HY3_MODELS: frozenset[str] = frozenset({"hy3", "hy3-free"})

#: Hostnames verified to accept OpenAI JSON mode over an ``openai_compatible``
#: endpoint. See the comment block above before adding to this set.
JSON_MODE_VERIFIED_HOSTS: frozenset[str] = frozenset({"api.stepfun.com"})


class LLMConfig(BaseModel):
    """LLM configuration model."""

    provider: str
    model: str
    api_key: str
    api_base: str | None = None
    api_version: str | None = None
    reasoning_effort: Literal["minimal", "low", "medium", "high"] | None = None
    # False when the resolved key was withheld from the saved Base URL (see
    # saved_endpoint_accepts_key); no request is made with such a config.
    endpoint_confirmed: bool = True

    @field_validator("provider", mode="before")
    @classmethod
    def _normalize_provider(cls, value: Any) -> Any:
        return normalize_provider(value)


def _is_azure_openai_foundry_endpoint(
    api_base: str | None, model: str | None = None
) -> bool:
    """Return True for Azure AI Foundry endpoints exposing Azure OpenAI APIs."""
    if not api_base:
        return False
    parsed = urlsplit(api_base.strip())
    host = parsed.hostname or ""
    path = parsed.path.rstrip("/")
    if not host.endswith(".services.ai.azure.com"):
        return False
    if path == "/models" or path.startswith("/models/"):
        return False
    if not path:
        return model is not None and _is_azure_foundry_gpt5_model(model)
    return path == "/openai" or path.startswith("/openai/")


def _is_azure_foundry_gpt5_model(model: str) -> bool:
    """Return True when a deployment/model name should use LiteLLM GPT-5 routing."""
    normalized = model.lower()
    return "gpt-5" in normalized or "gpt5_series/" in normalized


def _azure_foundry_api_version(config: LLMConfig) -> str | None:
    """Resolve API version for Azure Foundry calls.

    Azure's v1 Foundry/OpenAI URLs look like
    `https://<resource>.services.ai.azure.com/openai/v1/responses`. LiteLLM
    expects the service root plus `api_version='v1'` for that API family.
    """
    # M-01: the provider check must come first. An explicit api_version is an
    # Azure concept; returning it for any provider leaks the value into
    # litellm_params for Ollama, OpenAI-compatible servers and the rest.
    if config.provider != "azure_foundry" or not config.api_base:
        return None
    if config.api_version:
        return config.api_version
    # H-03: gate on exactly the same predicate _normalize_api_base uses. If the
    # base URL is not rewritten to the service root but we still report v1,
    # LiteLLM appends `/openai/v1/` to a path that already contains it and
    # every call 404s on a URL this module built itself.
    if not _is_azure_openai_foundry_endpoint(config.api_base, config.model):
        return None
    parsed = urlsplit(config.api_base.strip())
    path = parsed.path.rstrip("/")
    if "/openai/v1" in path or (
        not path and _is_azure_foundry_gpt5_model(config.model)
    ):
        return "v1"
    return None


def _normalize_api_base(
    provider: str, api_base: str | None, model: str | None = None
) -> str | None:
    """Normalize api_base for LiteLLM provider-specific expectations.

    When using proxies/aggregators, users often paste a base URL that already
    includes a version segment (e.g., `/v1`). Some LiteLLM provider handlers
    append those segments internally, which can lead to duplicated paths like
    `/v1/v1/...` and cause 404s.

    For the `openai` provider, LiteLLM uses the upstream OpenAI client which
    handles `/v1` correctly — we MUST preserve whatever the user pasted so
    that OpenAI-compatible endpoints like llama.cpp (http://localhost:8080/v1)
    round-trip intact. See issue #751.
    """
    if not api_base:
        return None

    base = api_base.strip()
    if not base:
        return None

    base = base.rstrip("/")

    # Azure AI Foundry can expose Azure OpenAI APIs under paths like
    # /openai/v1/responses. LiteLLM's Azure v1 client expects the service root
    # and appends /openai/v1/ itself, so strip endpoint-specific suffixes.
    # L-01: pass `model` so this agrees with _azure_foundry_api_version, whose
    # bare-service-root branch depends on it. Two callers disagreeing about
    # whether an endpoint is Foundry-OpenAI is what produced H-03.
    if provider == "azure_foundry" and _is_azure_openai_foundry_endpoint(base, model):
        parsed = urlsplit(base)
        # L-02: rebuild from hostname/port rather than netloc so any userinfo
        # in a pasted URL (https://user:secret@host/...) is not carried forward.
        #
        # `parsed.port` is a property that RAISES ValueError for a non-numeric
        # or out-of-range port ("...:99999", "...:abc"). This function runs
        # inside _build_router and check_llm_health, so an unhandled raise here
        # would surface as a crash before any LLM error handling. Fall back to
        # the untouched base — a malformed endpoint should fail as a connection
        # error from the provider, not as a ValueError from URL parsing.
        host = parsed.hostname or ""
        if not host:
            return base
        try:
            port: int | None = parsed.port
        except ValueError:
            # Malformed port. Do NOT return `base` untouched — it may carry
            # userinfo, which is exactly the credential leak this rebuild
            # exists to prevent. Rebuild from the parsed hostname and drop the
            # bad port; the endpoint then fails as a provider connection error
            # rather than as a ValueError, and with no secret attached.
            logging.warning(
                "Invalid port in api_base; dropping it during normalization"
            )
            port = None
        netloc = f"{host}:{port}" if port else host
        return f"{parsed.scheme}://{netloc}"

    # OpenAI / OpenAI-compatible: preserve the URL as-is. The OpenAI client
    # resolves paths correctly whether the base includes /v1 or not.
    if provider in ("openai", "openai_compatible"):
        return base or None

    # Anthropic handler appends '/v1/messages'. If base already ends with '/v1',
    # strip it to avoid '/v1/v1/messages'.
    if provider == "anthropic" and base.endswith("/v1"):
        base = base[: -len("/v1")].rstrip("/")

    # OpenRouter and Gemini keep the version segment. LiteLLM adds only the
    # endpoint to their base ("/chat/completions", "/models/<model>:..."), so
    # https://openrouter.ai/api/v1 without its /v1 was called at
    # /api/chat/completions, which does not exist (#1104).

    # Ollama doesn't use /v1 paths. Strip common suffixes users might paste:
    # /v1, /api/chat, /api/generate
    if provider == "ollama":
        for suffix in ("/v1", "/api/chat", "/api/generate", "/api"):
            if base.endswith(suffix):
                base = base[: -len(suffix)].rstrip("/")
                break

    return base or None


# Sentinel passed to the OpenAI client when the user leaves api_key blank for
# openai_compatible. The client validates non-empty strings but not the value
# format; local servers that don't check auth ignore it.
_OPENAI_COMPATIBLE_SENTINEL = "sk-no-key"


def _effective_api_key(provider: str, api_key: str) -> str:
    """Return the api_key to pass to LiteLLM.

    For openai_compatible with a blank key, substitute a sentinel so the
    OpenAI client accepts the call. Other providers pass through unchanged.
    """
    if provider == "openai_compatible" and not api_key:
        return _OPENAI_COMPATIBLE_SENTINEL
    return api_key


def _uses_opencode_zen_hy3(config: LLMConfig) -> bool:
    """Return whether a request targets OpenCode Zen's HY3-compatible route.

    HY3 is a reasoning model.  Zen exposes its supported switch as top-level
    ``reasoning_effort: \"no_think\"``.  Scope this workaround to the exact
    gateway/model pair - ``OPENCODE_ZEN_HOST`` + ``OPENCODE_ZEN_PATH_PREFIX`` +
    ``OPENCODE_ZEN_HY3_MODELS`` - so an unrelated OpenAI-compatible server never
    receives a vendor-specific parameter.
    """
    if config.provider != "openai_compatible" or not isinstance(config.model, str):
        return False
    if config.model.strip().lower() not in OPENCODE_ZEN_HY3_MODELS:
        return False
    if not isinstance(config.api_base, str):
        return False
    parsed = urlsplit(config.api_base.strip())
    if (parsed.hostname or "").lower() != OPENCODE_ZEN_HOST:
        return False
    # ``/zen``, ``/zen/`` and ``/zen/<segment>`` are all the Zen gateway; a
    # merely prefixed path such as ``/zenith`` is a different service.
    path = parsed.path.rstrip("/")
    return path == OPENCODE_ZEN_PATH_PREFIX or path.startswith(
        f"{OPENCODE_ZEN_PATH_PREFIX}/"
    )


def _openai_compatible_supports_json_mode(config: LLMConfig) -> bool:
    """Return whether a compatible endpoint is known to accept JSON mode.

    Custom OpenAI-compatible servers have no uniform capability-discovery API.
    Sending ``response_format`` to every one of them can turn a prompt-only
    JSON request that previously worked into a 400, so this stays an allowlist:
    an endpoint qualifies only when its host is in ``JSON_MODE_VERIFIED_HOSTS``
    or it is the OpenCode Zen HY3 route. Read the allowlist comment block above
    those constants before adding an entry.
    """
    if config.provider != "openai_compatible" or not isinstance(config.api_base, str):
        return False
    host = (urlsplit(config.api_base.strip()).hostname or "").lower()
    return _uses_opencode_zen_hy3(config) or host in JSON_MODE_VERIFIED_HOSTS


def _is_native_openai(config: LLMConfig) -> bool:
    """Return True when ``config`` targets OpenAI itself.

    The ``openai`` provider is also how users point at llama.cpp, vLLM and other
    compatible servers via ``api_base`` (issue #751), so the provider name alone
    does not mean the request reaches OpenAI.
    """
    if config.provider != "openai":
        return False
    api_base = config.api_base if isinstance(config.api_base, str) else ""
    if not api_base.strip():
        return True
    return (urlsplit(api_base.strip()).hostname or "").lower() == OPENAI_API_HOST


def _output_token_kwarg(config: LLMConfig, max_tokens: int) -> dict[str, int]:
    """Build the kwarg that caps output tokens for ``config``'s provider.

    OpenAI's chat models take ``max_completion_tokens`` (reasoning-era models
    reject ``max_tokens``; gpt-4o and gpt-4.1 accept either). LiteLLM only remaps
    ``max_tokens`` to it for model names it recognises, so an unknown or new
    OpenAI model received the raw ``max_tokens`` and failed with "Unsupported
    parameter: 'max_tokens'" (issue #1030). Deciding by provider avoids keeping a
    list of model names. Every other provider keeps the portable ``max_tokens``.

    The ChatGPT plan route rejects ``max_output_tokens`` (and every other
    output cap), so ``chatgpt`` gets no output-token parameter at all.
    """
    if config.provider == "chatgpt":
        return {}
    if _is_native_openai(config):
        return {"max_completion_tokens": max_tokens}
    return {"max_tokens": max_tokens}


#: Thinking budget (tokens) LiteLLM maps each ``reasoning_effort`` to on
#: Anthropic's extended-thinking API. Anthropic rejects a request unless
#: ``max_tokens`` exceeds the budget, and LiteLLM only raises ``max_tokens``
#: itself when the caller sends none.
_ANTHROPIC_THINKING_BUDGETS: dict[str, int] = {
    "minimal": 1024,
    "low": 1024,
    "medium": 2048,
    "high": 4096,
}


#: Providers that serve OpenAI models, whose effort levels the model map lists.
_OPENAI_MODEL_HOSTS = frozenset({"openai", "azure_foundry", "openrouter"})


def _model_basename(config: LLMConfig) -> str:
    """The model name without provider or namespace prefixes, lowercased."""
    return config.model.rsplit("/", 1)[-1].lower()


def _speaks_anthropic_api(config: LLMConfig) -> bool:
    """Whether the request goes out in Anthropic's own API shape.

    True for the Anthropic provider and for Claude on Azure AI Foundry, which
    LiteLLM sends to Foundry's ``/anthropic/v1/messages``. Extended thinking's
    rules (a budget below ``max_tokens``, no temperature) apply to both.
    """
    return config.provider == "anthropic" or (
        config.provider == "azure_foundry" and "claude" in _model_basename(config)
    )


#: OpenRouter sizes a Claude model's thinking budget as a share of the call's
#: ``max_tokens``, never below this many tokens, and requires ``max_tokens`` to
#: be above the budget (openrouter.ai/docs, "Reasoning Max Tokens for Anthropic
#: Models"). A call at or below it cannot think.
_OPENROUTER_CLAUDE_MIN_THINKING_BUDGET = 1024


def _is_claude_on_openrouter(config: LLMConfig) -> bool:
    """Claude behind OpenRouter: OpenAI's request shape, Anthropic's thinking rules."""
    if config.provider != "openrouter":
        return False
    # The publisher says it when the name does not ("anthropic/opus-next").
    return "claude" in _model_basename(config) or "anthropic/" in config.model.lower()


def _thinking_budget_floor(config: LLMConfig, reasoning_effort: str) -> int:
    """The ``max_tokens`` a call must exceed for this effort to be accepted, or 0."""
    if _speaks_anthropic_api(config):
        return _ANTHROPIC_THINKING_BUDGETS.get(reasoning_effort, 0)
    if _is_claude_on_openrouter(config):
        return _OPENROUTER_CLAUDE_MIN_THINKING_BUDGET
    return 0


def _effort_level_supported(config: LLMConfig, level: str) -> bool | None:
    """The model map's answer for an effort level on an OpenAI-model host.

    None when the provider is another one, the model isn't in the map, or the
    map doesn't say.
    """
    if config.provider not in _OPENAI_MODEL_HOSTS:
        return None
    try:
        info = _litellm().get_model_info(model=get_model_name(config))
    except Exception:
        return None
    value = info.get(f"supports_{level}_reasoning_effort")
    return value if isinstance(value, bool) else None


def _reasoning_effort_kwarg(
    config: LLMConfig,
    reasoning_effort: str | None,
    max_tokens: int,
    *,
    thought_unasked: bool = False,
) -> dict[str, str]:
    """Build the ``reasoning_effort`` kwarg, or nothing when it would 400.

    A stored effort can outlive the model it was set for (the gpt-5 migration
    persists ``minimal``). On Anthropic it becomes a thinking budget of at least
    1024 tokens, so a call capped at or below that budget (the 64-token health
    probe, short cover-letter calls) is rejected with "`max_tokens` must be
    greater than `thinking.budget_tokens`". Such a call cannot hold the thinking
    anyway, so it runs without it. Claude on OpenRouter has the same rule with a
    1024-token floor. Other providers pass the effort through.

    ``thought_unasked`` lifts that floor: the model has just spent this call's
    output thinking although no thinking went out with it. That is a Claude
    that thinks by itself (Sonnet 5 and later, Haiku 5.5), which takes an
    effort level and no budget, so the effort is what makes room for the
    answer. A model with a budget never thinks at or below it, as the effort
    was left out.

    With no effort set, Ollama still gets one: it turns thinking on for every
    model that supports it unless asked not to, and the thinking spends the
    output budget the answer needs. ``"none"`` reaches Ollama as
    ``think: false``, which models that cannot think accept too. gpt-oss is
    left out under any name (``ollama_chat/gpt-oss:20b``, ``GPT-OSS:20b``): it
    always reasons and takes only a level.

    On hosts of OpenAI models, a level the model map marks unsupported is not
    sent (gpt-6-luna has no ``minimal``, which the gpt-5 migration stored);
    the model then uses its default, as LiteLLM does when it knows the model.
    """
    if not reasoning_effort:
        if config.provider == "ollama" and not _model_basename(config).startswith(
            "gpt-oss"
        ):
            return {"reasoning_effort": "none"}
        return {}
    if _effort_level_supported(config, reasoning_effort) is False:
        logging.info(
            "Omitting reasoning_effort=%s: %s has no such level",
            reasoning_effort,
            config.model,
        )
        return {}
    if not thought_unasked and max_tokens <= _thinking_budget_floor(
        config, reasoning_effort
    ):
        logging.info(
            "Omitting reasoning_effort=%s: max_tokens=%d is not above the "
            "Claude thinking budget",
            reasoning_effort,
            max_tokens,
        )
        return {}
    return {"reasoning_effort": reasoning_effort}


def _apply_reasoning_effort(
    config: LLMConfig,
    kwargs: dict[str, Any],
    reasoning_effort: str | None,
    max_tokens: int,
    *,
    thought_unasked: bool = False,
) -> None:
    """Add ``reasoning_effort`` to ``kwargs`` and drop what it conflicts with.

    Anthropic rejects extended thinking alongside a temperature other than 1,
    so a request that carries the effort to Claude goes out without
    ``temperature``. That includes Claude on OpenRouter, which forwards the
    sampling parameters it is sent.
    """
    effort_kwarg = _reasoning_effort_kwarg(
        config, reasoning_effort, max_tokens, thought_unasked=thought_unasked
    )
    kwargs.update(effort_kwarg)
    if effort_kwarg and (
        _speaks_anthropic_api(config) or _is_claude_on_openrouter(config)
    ):
        kwargs.pop("temperature", None)


_MAX_TOKENS_REJECTED_RE = re.compile(
    r"'max_tokens' is not supported|unsupported parameter:?\s*'max_tokens'"
)


def _is_max_tokens_unsupported(error: Exception) -> bool:
    """Return True if a 400 says ``max_tokens`` is unsupported in favour of
    ``max_completion_tokens`` (issue #1030).

    Matches OpenAI's "Unsupported parameter: 'max_tokens' is not supported with
    this model. Use 'max_completion_tokens' instead." as relayed by Azure,
    OpenRouter and compatible servers. Both parameter names must appear and
    ``max_tokens`` must be the rejected one, so the reverse rejection and
    unrelated 400s do not match.
    """
    msg = str(error).lower()
    return "max_completion_tokens" in msg and bool(_MAX_TOKENS_REJECTED_RE.search(msg))


#: Words a server uses for the reasoning effort it was sent. LiteLLM sends it as
#: ``thinking`` to Anthropic, ``think`` to Ollama, ``thinkingConfig`` to Gemini.
_REASONING_REJECTION_WORDS = ("reasoning", "think", "effort")


def _without_refused_parameter(
    kwargs: dict[str, Any], error: Exception
) -> dict[str, Any] | None:
    """The request without the optional parameter a 400 refused, else None.

    Which parameters a model takes is known from its name only when LiteLLM
    lists it. A preview model, a renamed deployment or a local id is not
    listed, and the server is the one that knows. Each match removes or
    replaces the parameter it names, so a request is repeated at most once
    per parameter.

    A message that names the temperature gives up the temperature, also when
    it names thinking ("`temperature` may only be set to 1 when thinking is
    enabled"): the thinking was asked for, the temperature is a default.
    """
    msg = str(error).lower()
    if "max_tokens" in kwargs and _is_max_tokens_unsupported(error):
        retry = {k: v for k, v in kwargs.items() if k != "max_tokens"}
        retry["max_completion_tokens"] = kwargs["max_tokens"]
        return retry
    if "temperature" in kwargs and "temperature" in msg:
        return {k: v for k, v in kwargs.items() if k != "temperature"}
    if "reasoning_effort" in kwargs and any(
        word in msg for word in _REASONING_REJECTION_WORDS
    ):
        return {k: v for k, v in kwargs.items() if k != "reasoning_effort"}
    return None


async def _route_acompletion(config: LLMConfig, transport: Any, **kwargs: Any) -> Any:
    """Route a completion to the local Claude Code CLI or to LiteLLM.

    When ``config.provider == "claude_cli"`` the request is served by the
    machine's installed ``claude`` CLI (no API key configured here; the CLI
    itself still calls Anthropic); otherwise it goes through ``transport`` — the LiteLLM ``Router`` for
    completions, or the ``litellm`` module for the health check.

    A 400 that refuses a parameter this module chose to send is answered by
    asking again without it (see ``_without_refused_parameter``): ``max_tokens``
    becomes ``max_completion_tokens`` (providers other than native OpenAI send
    the former, see ``_output_token_kwarg``), and a refused temperature or
    reasoning effort is left out. Every other error propagates unchanged.
    """
    if not config.endpoint_confirmed:
        raise ValueError(
            "The API key is not confirmed for the saved Base URL. "
            "Re-enter the key in Settings."
        )
    if config.provider == "claude_cli":
        return await claude_acompletion(cli_model=config.model, **kwargs)
    if config.provider == "chatgpt":
        # Signed-in ChatGPT plan: the Responses API with the sign-in token.
        # ``kwargs["model"]`` is the Router alias here, so pass the real slug.
        return await chatgpt_acompletion(config.model, **kwargs)
    while True:
        try:
            return await transport.acompletion(**kwargs)
        except _litellm().BadRequestError as e:
            retry_kwargs = _without_refused_parameter(kwargs, e)
            if retry_kwargs is None:
                raise
            logging.warning(
                "Provider %s refused %s; asking again without it",
                config.provider,
                ", ".join(sorted(kwargs.keys() - retry_kwargs.keys())),
            )
            kwargs = retry_kwargs


def _extract_text_parts(
    value: Any,
    depth: int = 0,
    max_depth: int = 10,
    *,
    exclude_reasoning: bool = False,
) -> list[str]:
    """Recursively extract text segments from nested response structures.

    Handles strings, lists, dicts with 'text'/'content'/'value' keys, and objects
    with text/content attributes. Limits recursion depth to avoid cycles.  Set
    ``exclude_reasoning`` for structured output, where typed reasoning blocks
    must not be joined with a model's final answer.

    Args:
        value: Input value that may contain text in strings, lists, dicts, or objects.
        depth: Current recursion depth.
        max_depth: Maximum recursion depth before returning no content.

    Returns:
        A list of extracted text segments.
    """
    if depth >= max_depth:
        return []

    if value is None:
        return []

    if isinstance(value, str):
        return [value]

    if isinstance(value, list):
        parts: list[str] = []
        next_depth = depth + 1
        for item in value:
            parts.extend(
                _extract_text_parts(
                    item,
                    next_depth,
                    max_depth,
                    exclude_reasoning=exclude_reasoning,
                )
            )
        return parts

    if isinstance(value, dict):
        block_type = value.get("type")
        if (
            exclude_reasoning
            and isinstance(block_type, str)
            and block_type.lower() in _REASONING_BLOCK_TYPES
        ):
            return []
        next_depth = depth + 1
        if "text" in value:
            return _extract_text_parts(
                value.get("text"),
                next_depth,
                max_depth,
                exclude_reasoning=exclude_reasoning,
            )
        if "content" in value:
            return _extract_text_parts(
                value.get("content"),
                next_depth,
                max_depth,
                exclude_reasoning=exclude_reasoning,
            )
        if "value" in value:
            return _extract_text_parts(
                value.get("value"),
                next_depth,
                max_depth,
                exclude_reasoning=exclude_reasoning,
            )
        return []

    block_type = getattr(value, "type", None)
    if (
        exclude_reasoning
        and isinstance(block_type, str)
        and block_type.lower() in _REASONING_BLOCK_TYPES
    ):
        return []
    next_depth = depth + 1
    if hasattr(value, "text"):
        return _extract_text_parts(
            value.text,
            next_depth,
            max_depth,
            exclude_reasoning=exclude_reasoning,
        )
    if hasattr(value, "content"):
        return _extract_text_parts(
            value.content,
            next_depth,
            max_depth,
            exclude_reasoning=exclude_reasoning,
        )
    if hasattr(value, "value"):
        return _extract_text_parts(
            value.value,
            next_depth,
            max_depth,
            exclude_reasoning=exclude_reasoning,
        )

    return []


_REASONING_BLOCK_TYPES = frozenset(
    {"analysis", "reasoning", "reasoning_content", "thinking"}
)


def _join_text_parts(parts: list[str]) -> str | None:
    """Join text parts with newlines, filtering empty strings.

    Args:
        parts: Candidate text segments.

    Returns:
        Joined string or None if the result is empty.
    """
    joined = "\n".join(part for part in parts if part).strip()
    return joined or None


def _extract_message_text(message: Any) -> str | None:
    """Extract plain text from a LiteLLM message object across providers.

    Fallback order:
      1. message.content (standard OpenAI-compatible path)
      2. message.reasoning_content (DeepSeek R1, OpenAI o1/o3 via LiteLLM
         standardized field)
      3. message.thinking (Anthropic extended thinking)

    Reasoning-only responses are treated as valid content so thinking models
    can be used without special-casing them in every call site.
    """
    content: Any = None

    if hasattr(message, "content"):
        content = message.content
    elif isinstance(message, dict):
        content = message.get("content")

    text = _join_text_parts(_extract_text_parts(content))
    if text:
        return text

    # Fallback: reasoning_content (DeepSeek R1, OpenAI o1/o3).
    reasoning = _safe_get(message, "reasoning_content")
    text = _join_text_parts(_extract_text_parts(reasoning))
    if text:
        return text

    # Fallback: thinking (Anthropic extended thinking).
    thinking = _safe_get(message, "thinking")
    return _join_text_parts(_extract_text_parts(thinking))


def _safe_get(obj: Any, key: str) -> Any:
    """Get attribute or dict key from an object."""
    if hasattr(obj, key):
        return getattr(obj, key)
    if isinstance(obj, dict):
        return obj.get(key)
    return None


def _extract_choice_text(choice: Any) -> str | None:
    """Extract plain text from a LiteLLM choice object.

    Tries message.content first, then choice.text, then choice.delta. Handles both
    object attributes and dict keys.
    """
    content = _extract_message_text(_safe_get(choice, "message"))
    if content:
        return content

    for field in ("text", "delta"):
        value = _safe_get(choice, field)
        if value is not None:
            extracted = _join_text_parts(_extract_text_parts(value))
            if extracted:
                return extracted

    return None


def _extract_choice_primary_text(choice: Any) -> str | None:
    """Extract only a model's final answer, never its reasoning trace.

    Reasoning models commonly return their chain-of-thought in
    ``reasoning_content`` before (or, when the output budget is exhausted,
    instead of) the user-facing ``content``.  That trace is not an answer and
    must never be fed into the JSON parser.  The broader
    :func:`_extract_choice_text` intentionally retains its reasoning fallback
    for the health-check UI, where it is useful evidence that a provider can
    respond.
    """
    message = _safe_get(choice, "message")
    content = _join_text_parts(
        _extract_text_parts(_safe_get(message, "content"), exclude_reasoning=True)
    )
    if content:
        return content

    for field in ("text", "delta"):
        value = _safe_get(choice, field)
        if value is not None:
            extracted = _join_text_parts(
                _extract_text_parts(value, exclude_reasoning=True)
            )
            if extracted:
                return extracted

    return None


def _output_budget_exhausted(response: Any) -> bool:
    """Return True when the provider stopped because ``max_tokens`` ran out.

    LiteLLM reports every provider's length stop (Anthropic's
    ``stop_reason: "max_tokens"``) as ``finish_reason == "length"``.
    """
    return _safe_get(response.choices[0], "finish_reason") == "length"


def _reasoning_tokens(response: Any) -> int:
    """Return the reasoning tokens a response spent, or 0 when not reported."""
    details = _safe_get(_safe_get(response, "usage"), "completion_tokens_details")
    count = _safe_get(details, "reasoning_tokens")
    return count if isinstance(count, int) else 0


def _thinking_used_the_budget(response: Any) -> bool:
    """Whether a length-stopped response spent its output on reasoning.

    Reasoning tokens say so where the provider counts them. Ollama does not:
    there the answer is empty and the thinking came back in its own field.
    """
    if _reasoning_tokens(response) > 0:
        return True
    choice = response.choices[0]
    if _extract_choice_primary_text(choice):
        return False
    message = _safe_get(choice, "message")
    return any(
        isinstance(_safe_get(message, field), str) and _safe_get(message, field).strip()
        for field in ("reasoning_content", "thinking")
    )


def _budget_exhausted_error(max_tokens: int, response: Any) -> ValueError:
    """Name the exhausted output budget as the cause of an unusable answer."""
    return ValueError(
        f"Output token budget ({max_tokens}) exhausted before the answer "
        f"completed (reasoning tokens: {_reasoning_tokens(response)})"
    )


def _effort_after_thinking(
    config: LLMConfig, reasoning_effort: str | None, max_tokens: int
) -> str | None:
    """The effort for a retry after thinking used up the output budget.

    Claude models that think by default (Sonnet 5 and later) run adaptive
    thinking at high effort when no effort is sent, and the thinking spends the
    same max_tokens as the answer. A large resume diff can use the whole budget
    thinking and return no text, so retrying unchanged fails the same way:
    retry at low effort, which LiteLLM sends as output_config.effort on
    adaptive-thinking models. Only lower the effort: an explicitly configured
    minimal or low stays as set.

    The same model behind OpenRouter, Foundry or a gateway fails the same way,
    and so does any model that reasons unasked (gpt-oss on Ollama). There the
    retry asks for low only when no effort went out at all: an effort the user
    set for another provider is kept, and Ollama's "none" is not raised.
    """
    if config.provider == "anthropic":
        lower = reasoning_effort not in ("minimal", "low")
    else:
        lower = not reasoning_effort and not _reasoning_effort_kwarg(
            config, None, max_tokens
        )
    return "low" if lower else reasoning_effort


def _to_code_block(content: str | None, language: str = "text") -> str:
    """Wrap content in a markdown code block for client display."""
    text = (content or "").strip()
    if not text:
        text = "<empty>"
    return f"```{language}\n{text}\n```"


# Regex for provider-style API-key tokens that may appear in upstream error
# messages (OpenAI / Anthropic / OpenRouter / DeepSeek all use ``sk-...``;
# Google AI Studio uses ``AIza...``). The OpenAI client already partially
# masks keys in its error text but leaves the first ~8 and last ~4 chars
# visible, which is enough to identify the provider and correlate with the
# user's stored key. We redact any remaining key-like run before we surface
# the message to the client via ``error_detail``.
def _scrub_secrets(text: str) -> str:
    """Redact API-key-like substrings before the text leaves the server.

    Applied to ``error_detail`` on the failing-health-check path so that
    upstream exception messages (which may include partially-masked keys)
    can't be used by a Settings-page viewer to identify which provider /
    key variant is configured.
    """
    return redact_credentials(text)


_PROVIDER_KEY_MAP: dict[str, str] = {
    "openai": "openai",
    "openai_compatible": "openai_compatible",
    "azure_foundry": "azure_foundry",
    "anthropic": "anthropic",
    "gemini": "google",
    "openrouter": "openrouter",
    "deepseek": "deepseek",
    "groq": "groq",
    "ollama": "ollama",
}


# Providers where the user commonly runs a local server without auth. For
# these, we MUST NOT fall back to ``settings.llm_api_key`` (the env-level
# default), because the env var may hold a real paid-API key that would then
# leak to a local/compatible endpoint the user set up expecting no auth.
_PROVIDERS_WITHOUT_ENV_KEY_FALLBACK: frozenset[str] = frozenset(
    {"openai_compatible", "ollama", "claude_cli", "chatgpt", "agent"}
)


def resolve_api_key(stored: dict, provider: str) -> str:
    """Resolve the effective API key from stored config.

    Priority: top-level ``api_key`` > ``api_keys[provider]`` > env/settings
    default — EXCEPT for providers in ``_PROVIDERS_WITHOUT_ENV_KEY_FALLBACK``
    (``openai_compatible``, ``ollama``, ``claude_cli``, ``chatgpt`` and
    ``agent``), where the env-level default is skipped so a paid OpenAI key in
    ``LLM_API_KEY`` cannot leak to a local self-hosted server when the user
    leaves the provider key blank, nor to a mode that never uses that key.

    This is the single source of truth for key resolution. Every code path
    that needs an API key (runtime, config display, health check, test
    endpoint) must call this function instead of reading ``stored["api_key"]``
    directly.
    """
    api_key = stored.get("api_key", "")
    if not api_key:
        api_keys = stored.get("api_keys", {})
        if not isinstance(api_keys, dict):
            api_keys = {}
        config_provider = _PROVIDER_KEY_MAP.get(provider, provider)
        env_default = (
            ""
            if provider in _PROVIDERS_WITHOUT_ENV_KEY_FALLBACK
            else settings.llm_api_key
        )
        api_key = api_keys.get(config_provider, env_default)
    return api_key


#: config.json field that binds the saved custom ``api_base`` to the key
#: confirmed for it (a keyed digest, never the key itself).
API_BASE_KEY_BINDING = "api_base_key_binding"
#: Error code for a key that has not been confirmed for the endpoint it would reach.
API_KEY_REQUIRED_FOR_ENDPOINT = "api_key_required_for_endpoint"


def normalize_endpoint(api_base: str | None) -> str:
    """Compare-ready form of a Base URL: scheme and host lowercased only.

    Paths and queries are case-sensitive (a shared proxy can route
    ``/TeamA/v1`` and ``/teama/v1`` to different users), so they are kept as
    written; otherwise a saved key could follow a case-only path change.
    """
    raw = (api_base or "").strip().rstrip("/")
    try:
        parts = urlsplit(raw)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return raw
    if not parts.scheme or host is None:
        return raw
    if ":" in host:
        host = f"[{host}]"
    userinfo = parts.netloc.rpartition("@")[0]
    netloc = f"{userinfo}@{host}" if userinfo else host
    if port is not None:
        netloc = f"{netloc}:{port}"
    return urlunsplit(
        (parts.scheme.lower(), netloc, parts.path, parts.query, parts.fragment)
    )


def api_base_key_binding(provider: str, api_base: str | None, api_key: str) -> str:
    """Digest tying ``api_key`` to ``provider`` at ``api_base``, for config.json."""
    return keyed_digest("\0".join((provider, normalize_endpoint(api_base), api_key)))


def saved_endpoint_accepts_key(
    stored: dict, provider: str, api_base: str | None, api_key: str
) -> bool:
    """Whether ``api_key`` may be sent to ``api_base`` when that is the saved custom base.

    The API is unauthenticated, so a custom base saved through it is bound to
    the key confirmed for it (PUT /config/llm-api-key). A different key
    resolving later, such as ``LLM_API_KEY`` after the saved key is deleted, is
    withheld instead of being sent to a server the caller may control. The
    provider's own endpoint and the operator's ``LLM_API_BASE`` are not saved
    bases and are not bound; a base saved before bindings existed is trusted.
    """
    base = normalize_endpoint(api_base)
    if not api_key or not base or base != normalize_endpoint(stored.get("api_base")):
        return True
    binding = stored.get(API_BASE_KEY_BINDING)
    if not isinstance(binding, str):
        return True
    return hmac.compare_digest(binding, api_base_key_binding(provider, base, api_key))


def get_llm_config() -> LLMConfig:
    """Get current LLM configuration.

    Priority for api_key: top-level api_key > api_keys[provider] > env/settings
    Priority for reasoning_effort: config.json > env/settings

    Runs a one-shot migration for existing gpt-5 users: if provider is openai,
    model contains 'gpt-5', and reasoning_effort is ABSENT from config.json
    (not merely empty), persist reasoning_effort='minimal' to preserve the
    behavior the removed hardcoded branch provided. Users who clear the
    field explicitly (empty string persisted by the PUT handler) will not
    have it restored.
    """
    stored = load_config_file()
    provider = stored.get("provider", settings.llm_provider)
    model = stored.get("model", settings.llm_model)

    # OpenAI shut the saved model down: run its replacement, and save it so
    # Settings shows the model that runs. Before the gpt-5 step below, which
    # would store an effort the replacement does not have.
    successor = successor_of_retired_model(
        provider, model, stored.get("api_base") or settings.llm_api_base
    )
    if successor:
        if "model" in stored:
            stored["model"] = successor
            try:
                save_config_file(stored)
                logging.info(
                    "Saved model %s was shut down by OpenAI; now %s", model, successor
                )
            except Exception as e:
                # Non-fatal: the replacement still runs, and the next call retries.
                logging.warning("Failed to save the replacement model: %s", e)
        model = successor

    # One-shot migration: preserve old gpt-5 reasoning_effort behavior for
    # existing configs. Gated on ABSENT key so users can opt out by clearing
    # the field (PUT handler persists an empty string on clear).
    if (
        provider == "openai"
        and "gpt-5" in model.lower()
        and "reasoning_effort" not in stored
    ):
        stored["reasoning_effort"] = "minimal"
        try:
            save_config_file(stored)
            logging.info(
                "Migrated gpt-5 config to preserve reasoning_effort=minimal "
                "(set REASONING_EFFORT= or clear in Settings to disable)"
            )
        except Exception as e:
            # Non-fatal — retry on next call.
            logging.warning("Failed to persist gpt-5 migration: %s", e)

    api_key = resolve_api_key(stored, provider)
    api_base = stored.get("api_base") or settings.llm_api_base or None
    endpoint_confirmed = saved_endpoint_accepts_key(stored, provider, api_base, api_key)
    if not endpoint_confirmed:
        logging.warning(
            "Withholding the %s API key: it is not the key confirmed for the "
            "saved Base URL",
            provider,
        )
        api_key = ""

    raw_re = stored.get("reasoning_effort", settings.reasoning_effort)
    # Normalize empty string to None — user explicitly cleared.
    reasoning_effort = raw_re if raw_re else None

    return LLMConfig(
        provider=provider,
        model=model,
        api_key=api_key,
        api_base=api_base,
        api_version=stored.get("api_version"),
        reasoning_effort=reasoning_effort,
        endpoint_confirmed=endpoint_confirmed,
    )


@cache
def _litellm_places_bare_name(model: str) -> bool:
    """Whether LiteLLM finds a provider for a model name without a prefix."""
    # Any: a ModuleType would refuse the assignments to LiteLLM's settings below.
    litellm: Any = _litellm()
    quiet = litellm.suppress_debug_info
    # A miss prints a provider list to stdout unless this is set.
    litellm.suppress_debug_info = True
    try:
        litellm.get_llm_provider(model=model)
    except Exception:
        # A miss, however LiteLLM reports it: the caller names the provider.
        return False
    finally:
        litellm.suppress_debug_info = quiet
    return True


def _compatible_server_model_name(config: LLMConfig) -> str | None:
    """The LiteLLM name for a model on a server the user runs, else None.

    Such a server's model is its own id and goes out whole. LM Studio and
    vLLM serve ids such as "openai/gpt-oss-20b", and gateways serve
    "anthropic/claude-...": taken as LiteLLM's provider prefix, the first lost
    its publisher and the second was sent as Anthropic's API to the server.
    """
    if config.provider == "openai_compatible":
        return f"openai/{config.model}"
    # The OpenAI provider with a Base URL is the same kind of server (#751). A
    # bare local name has no route in LiteLLM without the prefix; a saved
    # "openai/" prefix keeps meaning what it did.
    if config.provider == "openai" and not _is_native_openai(config):
        if config.model.startswith("openai/"):
            return config.model
        return f"openai/{config.model}"
    # Ollama ids are namespaced too ("anthropic/claude-haiku-4.5" on its cloud,
    # "openai/gpt-oss:20b"). ollama_chat/ is /api/chat, which takes messages.
    if config.provider == "ollama":
        if config.model.startswith(("ollama/", "ollama_chat/")):
            return config.model
        return f"ollama_chat/{config.model}"
    return None


def get_model_name(config: LLMConfig) -> str:
    """Convert provider/model to LiteLLM format.

    For most providers, adds the provider prefix if not already present.
    For OpenRouter, always adds 'openrouter/' prefix since OpenRouter models
    use nested prefixes like 'openrouter/anthropic/claude-3.5-sonnet'.
    """
    provider_prefixes = {
        "openai": "",  # OpenAI models don't need prefix
        # openai_compatible: route via LiteLLM's openai/ prefix so the OpenAI
        # client handles the request; works for llama.cpp, vLLM, LM Studio,
        # and any server exposing the OpenAI Chat Completions API shape.
        "openai_compatible": "openai/",
        "azure_foundry": "azure_ai/",
        "anthropic": "anthropic/",
        "openrouter": "openrouter/",
        "gemini": "gemini/",
        "deepseek": "deepseek/",
        "groq": "groq/",
        "ollama": "ollama_chat/",  # ollama_chat/ routes to /api/chat (supports messages array)
    }

    prefix = provider_prefixes.get(config.provider, "")

    compatible = _compatible_server_model_name(config)
    if compatible is not None:
        return compatible

    if config.provider == "azure_foundry" and _is_azure_openai_foundry_endpoint(
        config.api_base, config.model
    ):
        if config.model.startswith(("azure/", "azure_ai/")):
            return config.model
        # Deliberately no `gpt5_series/` segment. That string is absent from
        # LiteLLM's model registry, and every capability decision in this module
        # is derived from `litellm.get_model_info`: with the prefix,
        # get_safe_max_tokens collapses 128k -> the 4096 default and
        # _supports_json_mode returns False, so long resumes get truncated JSON
        # and response_format is never sent. LiteLLM already routes gpt-5 family
        # deployments to its GPT-5 config from the bare name, so the prefix
        # bought nothing and cost both.
        return f"azure/{config.model}"

    # OpenRouter is special: always add openrouter/ prefix unless already present
    # OpenRouter models use nested format: openrouter/anthropic/claude-3.5-sonnet
    # An OpenRouter id is "publisher/model", and OpenRouter is a publisher too
    # ("openrouter/auto", "openrouter/free"). So "openrouter/x/y" already has
    # LiteLLM's prefix, and "openrouter/x" is the id itself: LiteLLM removes
    # one such segment, which sent "auto", a model OpenRouter does not have.
    if config.provider == "openrouter":
        if config.model.startswith("openrouter/") and config.model.count("/") > 1:
            return config.model
        return f"openrouter/{config.model}"

    # Groq models can have publisher namespaces (e.g., openai/gpt-oss-120b, meta-llama/...)
    # Always ensure groq/ prefix so LiteLLM doesn't mistake publisher prefixes for the target provider.
    if config.provider == "groq":
        if config.model.startswith("groq/"):
            return config.model
        return f"groq/{config.model}"

    # LiteLLM places a bare OpenAI name only from its own model list. A model
    # released after this LiteLLM, or named off the pattern, has no route
    # without the prefix. Listed names stay bare: a few of them are listed
    # with different capabilities under the prefix.
    if config.provider == "openai" and not _litellm_places_bare_name(config.model):
        return f"openai/{config.model}"

    # For other providers, don't add prefix if model already has a known prefix
    known_prefixes = [
        "openrouter/",
        "anthropic/",
        "gemini/",
        "deepseek/",
        "groq/",
        "azure/",
        "azure_ai/",
        "ollama/",
        "ollama_chat/",
        "openai/",
    ]
    if any(config.model.startswith(p) for p in known_prefixes):
        return config.model

    # Add provider prefix for models that need it
    return f"{prefix}{config.model}" if prefix else config.model


# ---------------------------------------------------------------------------
# Router — centralises transport retries, cooldowns, and error-type policies
# ---------------------------------------------------------------------------

_router: Router | None = None
_router_config_key: str = ""
_router_lock = threading.Lock()


@cache
def _policy_router_class() -> type["Router"]:
    """Define the Router subclass on first use; subclassing imports LiteLLM."""
    litellm = _litellm()

    class _PolicyRouter(litellm.Router):
        """Apply the complete app retry policy with the installed LiteLLM Router.

        LiteLLM 1.86.2's retry-policy dispatcher does not classify
        ``InternalServerError`` even though ``RetryPolicy`` exposes the matching
        field. Its ``None`` result falls back to the Router-wide retry count.
        Keep that compatibility correction confined to the omitted exception.
        LiteLLM 1.103+ dispatches it natively with the same count of 2, so the
        override is now a version-independent guard rather than a correction.
        """

        async def make_call(
            self,
            original_function: Any,
            *args: Any,
            **kwargs: Any,
        ) -> Any:
            try:
                return await super().make_call(original_function, *args, **kwargs)
            except litellm.InternalServerError as error:
                # Verified against pinned LiteLLM 1.86.2: the outer
                # async_function_with_retries awaits self.make_call(), then reads
                # e.num_retries in its except block before consulting retry policy.
                # Base make_call performs one provider invocation, not the retry
                # loop, so this override is observed before another attempt.
                error.num_retries = 2
                raise

    return _PolicyRouter


def _config_fingerprint(config: LLMConfig) -> str:
    """Generate a fingerprint to detect config changes.

    Uses Python's built-in ``hash()`` on the API key — stable within a
    single process (which is the cache lifetime), collision-resistant,
    and not a cryptographic function so it won't trigger CodeQL alerts.
    The raw key is never stored in the fingerprint string.
    """
    key_hash = hash(config.api_key) if config.api_key else 0
    return f"{config.provider}|{config.model}|{key_hash}|{config.api_base}|{config.api_version}"


def _build_router(config: LLMConfig) -> Router:
    """Build a LiteLLM Router with error-type retry policies."""
    model_name = get_model_name(config)

    litellm_params: dict[str, Any] = {"model": model_name}
    effective_key = _effective_api_key(config.provider, config.api_key)
    if effective_key:
        litellm_params["api_key"] = effective_key
    api_base = _normalize_api_base(config.provider, config.api_base, config.model)
    if api_base:
        litellm_params["api_base"] = api_base
    api_version = _azure_foundry_api_version(config)
    if api_version:
        litellm_params["api_version"] = api_version

    from litellm.router import RetryPolicy

    return _policy_router_class()(
        model_list=[
            {
                "model_name": "primary",
                "litellm_params": litellm_params,
            }
        ],
        num_retries=3,
        retry_policy=RetryPolicy(
            AuthenticationErrorRetries=0,
            BadRequestErrorRetries=0,
            TimeoutErrorRetries=2,
            RateLimitErrorRetries=3,
            ContentPolicyViolationErrorRetries=0,
            InternalServerErrorRetries=2,
        ),
        # Cooldowns disabled: with a single deployment and no fallback,
        # cooldowns would blackout the backend on transient failures.
        # Re-enable when a fallback deployment is added.
        disable_cooldowns=True,
    )


def get_router(config: LLMConfig | None = None) -> tuple[Router | None, LLMConfig]:
    """Get or rebuild the LiteLLM Router.

    The Router is cached and only rebuilt when the underlying config changes.
    Returns the Router and the config it was built from. The Router is ``None``
    for ``claude_cli``: that provider is served by the local ``claude`` binary
    (see ``_route_acompletion``) and has no LiteLLM deployment — LiteLLM rejects
    the bare ``claude_cli`` model name when the Router is constructed. It is
    also ``None`` for ``chatgpt``, whose bearer token is per call and comes from
    the Sign in with ChatGPT store, not from a Router deployment.
    """
    global _router, _router_config_key

    if config is None:
        config = get_llm_config()

    if config.provider == AGENT_PROVIDER:
        raise AgentModeError(
            "Agent mode is on: Resume Matcher makes no AI calls. "
            "Ask your coding agent to do this instead."
        )
    if config.provider in ("claude_cli", "chatgpt"):
        return None, config

    key = _config_fingerprint(config)
    with _router_lock:
        if _router is None or _router_config_key != key:
            _router = _build_router(config)
            _router_config_key = key
            logging.info(
                "LiteLLM Router rebuilt for %s/%s", config.provider, config.model
            )
        router = _router

    return router, config


def _targets_container_loopback(config: LLMConfig) -> bool:
    """Whether a containerised backend is calling its own loopback for the model.

    No model server runs inside the image, so such a call can only fail; the
    server on the host is at host.docker.internal. A blank Ollama base is
    LiteLLM's default, http://localhost:11434.
    """
    if not settings.in_container:
        return False
    if config.api_base and config.api_base.strip():
        try:
            host = urlsplit(config.api_base.strip()).hostname or ""
        except ValueError:
            return False
    else:
        host = "localhost" if config.provider == "ollama" else ""
    return host in LOOPBACK_HOSTS


#: ChatGPT plan errors the settings page explains (docs: "Errors and recovery").
_CHATGPT_ERROR_CODES: dict[str, str] = {
    "subscription_sharing_usage_limit_exceeded": "chatgpt_usage_limit",
    "subscription_sharing_user_not_eligible": "chatgpt_not_eligible",
}


def _probe_reasoning_effort(config: LLMConfig) -> str | None:
    """The reasoning effort for the 64-token connection probe.

    The configured effort when the model takes it. Otherwise an OpenAI model
    (on any host that serves them) that reasons by default (gpt-6-luna defaults to medium) is asked for none
    when the model map says it supports that, so the probe has room to answer.
    An effort the model refuses counts as unset: LiteLLM drops it, and the gpt-5
    migration left ``minimal`` on configs later moved to gpt-6-luna. The probe
    tests the connection, not the reasoning.
    """
    effort = config.reasoning_effort
    if effort and _effort_level_supported(config, effort) is not False:
        return effort
    if _effort_level_supported(config, "none"):
        return "none"
    return effort


async def check_llm_health(
    config: LLMConfig | None = None,
    *,
    include_details: bool = False,
    test_prompt: str | None = None,
) -> dict[str, Any]:
    """Check if the LLM provider is accessible and working."""
    if config is None:
        config = get_llm_config()

    if config.provider == AGENT_PROVIDER:
        return {
            "healthy": False,
            "provider": config.provider,
            "model": config.model,
            "error_code": "agent_mode",
        }
    if not config.endpoint_confirmed:
        return {
            "healthy": False,
            "provider": config.provider,
            "model": config.model,
            "error_code": API_KEY_REQUIRED_FOR_ENDPOINT,
        }

    # Check if API key is configured. Ollama and openai_compatible local
    # servers often run without auth, so a blank key is acceptable for those
    # providers — a sentinel is passed downstream (see _effective_api_key)
    # to satisfy the OpenAI client's non-empty-string validation.
    if (
        config.provider not in ("ollama", "openai_compatible", "claude_cli", "chatgpt")
        and not config.api_key
    ):
        return {
            "healthy": False,
            "provider": config.provider,
            "model": config.model,
            "error_code": "api_key_missing",
        }
    if config.provider == "chatgpt" and not chatgpt_is_connected():
        return {
            "healthy": False,
            "provider": config.provider,
            "model": config.model,
            "error_code": "chatgpt_not_connected",
        }

    model_name = get_model_name(config)

    prompt = test_prompt or "Hi"

    try:
        # Make a minimal test call with timeout
        # Pass API key directly to avoid race conditions with global os.environ
        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            **_output_token_kwarg(config, 64),
            "api_key": _effective_api_key(config.provider, config.api_key),
            "api_base": _normalize_api_base(
                config.provider, config.api_base, config.model
            ),
            "timeout": LLM_TIMEOUT_HEALTH_CHECK,
        }
        if _is_own_server(config):
            # One request. The OpenAI client otherwise retries a timeout twice
            # by itself, so a server that is busy or loading its model kept
            # this check, and each /status load, waiting three times as long.
            kwargs["num_retries"] = 0
        api_version = _azure_foundry_api_version(config)
        if api_version:
            kwargs["api_version"] = api_version
        _apply_reasoning_effort(config, kwargs, _probe_reasoning_effort(config), 64)

        response = await _route_acompletion(config, _litellm(), **kwargs)
        content = _extract_choice_text(response.choices[0])
        if not content:
            # LLM-003: Empty response (even after reasoning_content / thinking
            # fallbacks in _extract_choice_text) marks health as unhealthy.
            logging.warning(
                "LLM health check returned empty content",
                extra={"provider": config.provider, "model": config.model},
            )
            result: dict[str, Any] = {
                "healthy": False,
                "provider": config.provider,
                "model": config.model,
                "response_model": response.model if response else None,
                "error_code": "empty_content",
                "message": "LLM returned empty response",
            }
            if include_details:
                result["test_prompt"] = _to_code_block(prompt)
                result["model_output"] = _to_code_block(None)
            return result

        result = {
            "healthy": True,
            "provider": config.provider,
            "model": config.model,
            "response_model": response.model if response else None,
        }
        if include_details:
            result["test_prompt"] = _to_code_block(prompt)
            result["model_output"] = _to_code_block(content)
            # Surface reasoning/thinking text separately ONLY when the model
            # also returned distinct primary content. If message.content was
            # empty, _extract_choice_text already folded the reasoning text
            # into `content` above — surfacing it here too would duplicate
            # identical text in "Model output" and "Model thinking".
            msg = response.choices[0].message
            primary_content = _join_text_parts(
                _extract_text_parts(_safe_get(msg, "content"))
            )
            reasoning_text = None
            if primary_content:
                reasoning_text = _join_text_parts(
                    _extract_text_parts(_safe_get(msg, "reasoning_content"))
                ) or _join_text_parts(_extract_text_parts(_safe_get(msg, "thinking")))
            result["reasoning_content"] = (
                _to_code_block(reasoning_text) if reasoning_text else None
            )
        return result
    except Exception as e:
        # Log full exception details server-side, but do not expose them to clients
        logging.exception(
            "LLM health check failed",
            extra={"provider": config.provider, "model": config.model},
        )

        # Provide a minimal, actionable client-facing hint without leaking secrets.
        error_code = "health_check_failed"
        message = str(e)
        if isinstance(e, ClaudeCliNotFoundError):
            error_code = "claude_cli_not_found"
        elif isinstance(e, ChatGPTNotConnectedError):
            error_code = "chatgpt_not_connected"
        elif isinstance(e, ChatGPTPlanError):
            error_code = _CHATGPT_ERROR_CODES.get(e.code, error_code)
        elif _targets_container_loopback(config):
            error_code = "loopback_in_container"
        elif "404" in message and "/v1/v1/" in message:
            error_code = "duplicate_v1_path"
        elif "404" in message:
            error_code = "not_found_404"
        elif "<!doctype html" in message.lower() or "<html" in message.lower():
            error_code = "html_response"
        result = {
            "healthy": False,
            "provider": config.provider,
            "model": config.model,
            "error_code": error_code,
        }
        if include_details:
            result["test_prompt"] = _to_code_block(prompt)
            result["model_output"] = _to_code_block(None)
            # Scrub api-key-like tokens before surfacing the upstream error
            # text so the Settings UI can't be used to read back even a
            # partially-masked copy of the configured key.
            result["error_detail"] = _to_code_block(_scrub_secrets(message))
        return result


#: How much more room a text answer cut at its budget gets on its one retry.
_CUT_RETRY_GROWTH = 4


async def complete(
    prompt: str,
    system_prompt: str | None = None,
    config: LLMConfig | None = None,
    max_tokens: int = 4096,
    temperature: float = 0.7,
) -> str:
    """Make a completion request to the LLM.

    Transport retries (429, 500, timeout) are handled by the Router. An answer
    cut at ``max_tokens`` is asked for once more, with more room and, when
    thinking used the budget, less of it. Cut again, it fails: half a letter
    never reaches the caller.
    """
    validate_prompt_size(prompt + (system_prompt or ""))
    router, config = get_router(config)
    model_name = get_model_name(config)

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    async def ask(budget: int, reasoning_effort: str | None, thought: bool) -> Any:
        kwargs: dict[str, Any] = {
            "model": "primary",
            "messages": messages,
            **_output_token_kwarg(config, budget),
            "timeout": _call_timeout(config, "completion", budget),
        }
        if _supports_temperature(
            model_name, temperature, reasoning_effort=reasoning_effort
        ):
            kwargs["temperature"] = temperature
        _apply_reasoning_effort(
            config, kwargs, reasoning_effort, budget, thought_unasked=thought
        )
        return await _route_acompletion(config, router, **kwargs)

    try:
        budget = max_tokens
        effort = config.reasoning_effort
        response = await ask(budget, effort, False)
        if _output_budget_exhausted(response):
            thought = _thinking_used_the_budget(response)
            await warm_model_limits(config)
            more = max(
                budget,
                get_safe_max_tokens(
                    model_name, budget * _CUT_RETRY_GROWTH, config=config
                ),
            )
            if more == budget and not thought:
                raise _budget_exhausted_error(budget, response)
            logging.warning(
                "%s; retrying with %d", _budget_exhausted_error(budget, response), more
            )
            budget = more
            if thought:
                effort = _effort_after_thinking(config, effort, budget)
            response = await ask(budget, effort, thought)
            if _output_budget_exhausted(response):
                raise _budget_exhausted_error(budget, response)

        content = _extract_choice_text(response.choices[0])
        if not content:
            raise ValueError("Empty response from LLM")
        # Strip thinking tags from reasoning models (deepseek-r1, qwq, etc.)
        if "<think>" in content:
            content = _strip_thinking_tags(content)
        content = content.strip()
        if not content:
            raise ValueError("Response contained no visible output")
        return content
    except TimeoutError:
        raise
    except Exception as e:
        # Log the actual error server-side for debugging
        logging.error(f"LLM completion failed: {e}", extra={"model": model_name})
        raise ValueError(
            "LLM completion failed. Please check your API configuration and try again."
        ) from e


def _supports_json_mode(model_name: str) -> bool:
    """Check if the model supports JSON mode via LiteLLM's model registry.

    Queries LiteLLM's model info for every provider (including openai,
    anthropic, etc.) so that capability is always determined from the
    registry rather than a hardcoded provider list.

    Ollama models support JSON mode natively (format="json") but are
    often not in LiteLLM's registry (custom/local models), so we
    always return True for ollama.

    Args:
        model_name: LiteLLM-formatted model name (from get_model_name).
    """
    # Ollama supports JSON mode natively via format="json" even when
    # models aren't in LiteLLM's registry (custom, quantized, etc.)
    if model_name.startswith(("ollama/", "ollama_chat/")):
        return True

    try:
        info = _litellm().get_model_info(model=model_name)
        supported_params = info.get("supported_openai_params", [])
        return "response_format" in supported_params
    except Exception:
        # Model not in LiteLLM's registry — fall back to prompt-only JSON
        # mode (the system prompt already instructs "respond with valid JSON
        # only"). This avoids sending response_format to models that may
        # reject it.
        logging.debug(
            "Model %s not in LiteLLM registry, skipping JSON mode", model_name
        )
        return False


def _is_response_format_unsupported(error: Exception) -> bool:
    """Return True if a 400 indicates the server rejected ``response_format``.

    Some OpenAI-compatible servers (e.g. LM Studio, older llama.cpp builds) are
    reported as supporting ``response_format`` by LiteLLM's registry but reject
    the ``{"type": "json_object"}`` we send for JSON mode, returning a 400 such
    as ``'response_format.type' must be 'json_schema' or 'text'`` (issue #857).

    Detecting this lets ``complete_json`` fall back to prompt-only JSON mode
    instead of failing the whole request, while genuine bad requests (e.g.
    context-length errors) still propagate.

    Requires both a mention of ``response_format`` *and* a rejection/validation
    cue, so that an unrelated 400 which merely names the parameter (e.g. a
    context-length error) does not trigger a pointless fallback retry. The cue
    list stays broad enough to catch varied provider wording ("must be ...",
    "not supported", "unsupported", "not allowed", "invalid") rather than any
    single provider's exact message.
    """
    msg = str(error).lower()
    if "response_format" not in msg:
        return False
    rejection_cues = ("must be", "not support", "unsupported", "not allowed", "invalid")
    return any(cue in msg for cue in rejection_cues)


_UNEXPLAINED_400_RE = re.compile(r"Error code: 400\s*$")


def _is_unexplained_bad_request(error: Exception) -> bool:
    """Return True for a 400 whose body gave no reason.

    LM Studio refuses JSON mode this way: the OpenAI client can only report
    "Error code: 400", so ``_is_response_format_unsupported`` has no text to
    recognise. A 400 that carries a body reads "Error code: 400 - {...}" and
    does not match.
    """
    return bool(_UNEXPLAINED_400_RE.search(str(error).split("\n", 1)[0]))


FALLBACK_MAX_TOKENS = 4096


def _ollama_server(config: LLMConfig | None) -> dict[str, str]:
    """The configured Ollama server, as keywords for ``litellm.get_model_info``.

    LiteLLM asks Ollama itself (``/api/show``) about a model it does not list,
    and asks ``localhost:11434`` unless it is told where the server is. With
    Ollama on another host (Docker's ``host.docker.internal``) that lookup
    found nothing, so the model's output was capped at the fallback.
    """
    if config is None or config.provider != "ollama":
        return {}
    server: dict[str, str] = {}
    api_base = _normalize_api_base(config.provider, config.api_base, config.model)
    if api_base:
        server["api_base"] = api_base
    if config.api_key:
        server["api_key"] = config.api_key
    return server


OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"
_OPENROUTER_LIST_TIMEOUT_SECONDS = 5.0
#: A failed fetch is not repeated for this long: a tailoring asks several times.
_OPENROUTER_LIST_RETRY_SECONDS = 60.0
#: Per Base URL: when to fetch again, and each model's published output limit.
_openrouter_limits: dict[str, tuple[float, dict[str, int]]] = {}
_OPENROUTER_LIST_THREAD = "openrouter-model-list"


def _fetch_openrouter_limits(api_base: str) -> dict[str, int] | None:
    """Each model's output limit from OpenRouter's public list, or None on failure."""
    import httpx

    try:
        response = httpx.get(
            f"{api_base}/models", timeout=_OPENROUTER_LIST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        limits: dict[str, int] = {}
        for model in response.json()["data"]:
            limit = (model.get("top_provider") or {}).get("max_completion_tokens")
            if isinstance(limit, int) and limit > 0:
                limits[model["id"]] = limit
        return limits
    except Exception as e:
        # The list only raises a cap, and this can run on a thread of its own:
        # whatever went wrong, the fallback stays.
        logging.warning("Could not read OpenRouter's model list: %s", e)
        return None


def _openrouter_api_base(config: LLMConfig) -> str:
    """Where the model list is read: the configured Base URL when it is HTTPS.

    The list is the same public one wherever it is read, so a Base URL without
    TLS (a local proxy) is not asked for it; OpenRouter is.
    """
    api_base = _normalize_api_base(config.provider, config.api_base, config.model)
    if api_base and api_base.lower().startswith("https://"):
        return api_base
    return OPENROUTER_API_BASE


def _openrouter_list_is_due(api_base: str) -> bool:
    retry_at, limits = _openrouter_limits.get(api_base, (0.0, {}))
    return not limits and time.monotonic() >= retry_at


def _hold_openrouter_list(api_base: str) -> None:
    """No second fetch while one is under way, or for a while after a failed one."""
    _openrouter_limits[api_base] = (
        time.monotonic() + _OPENROUTER_LIST_RETRY_SECONDS,
        {},
    )


def _refresh_openrouter_limits(api_base: str) -> None:
    """Fetch the list (blocking, up to the list timeout) and keep what it gave."""
    _hold_openrouter_list(api_base)
    limits = _fetch_openrouter_limits(api_base)
    if limits:
        _openrouter_limits[api_base] = (0.0, limits)


def _openrouter_output_limit(config: LLMConfig) -> int | None:
    """The output limit OpenRouter publishes for the configured model, or None.

    LiteLLM lists few of OpenRouter's models. An unlisted one was capped at
    ``FALLBACK_MAX_TOKENS``, which a model that reasons spends before it
    answers. OpenRouter's own list (public, so no key goes with it) gives the
    limit of every model it serves. Fetched once per Base URL.

    The fetch never runs on the event loop, where it would stall every other
    request for as long as the list takes. A caller awaits ``warm_model_limits``
    before it asks for the limit; a call that still finds no list on the loop
    keeps the fallback, and a thread fetches the list for the calls after it.
    """
    api_base = _openrouter_api_base(config)
    if _openrouter_list_is_due(api_base):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            _refresh_openrouter_limits(api_base)
        else:
            _hold_openrouter_list(api_base)
            threading.Thread(
                target=_refresh_openrouter_limits,
                args=(api_base,),
                name=_OPENROUTER_LIST_THREAD,
                daemon=True,
            ).start()
    limits = _openrouter_limits.get(api_base, (0.0, {}))[1]
    # OpenRouter publishes models of its own, so "openrouter/auto-code" is an id
    # as it stands; "openrouter/<publisher>/<model>" is a saved prefix.
    for model in dict.fromkeys(
        (config.model, config.model.removeprefix("openrouter/"))
    ):
        # ":nitro", ":floor" and the like pick a route for a model; ":free" is listed.
        limit = limits.get(model) or limits.get(model.split(":", 1)[0])
        if limit:
            return limit
    return None


# The fetch under way for a Base URL. A caller that arrives meanwhile waits for
# it: starting its own would repeat the request, and not waiting would leave
# that caller with the fallback limit.
_openrouter_fetches: dict[str, asyncio.Future[None]] = {}


async def warm_model_limits(config: LLMConfig) -> None:
    """Read the model's published limits before ``get_safe_max_tokens`` needs them.

    ``get_safe_max_tokens`` is synchronous and is called on the event loop, so
    the one network read behind it is made here, on a worker thread. Await this
    just before asking for the limit: only a step that calls the model waits.
    """
    if config.provider != "openrouter":
        return
    api_base = _openrouter_api_base(config)
    fetch = _openrouter_fetches.get(api_base)
    if fetch is not None and fetch.get_loop() is not asyncio.get_running_loop():
        fetch = None  # left behind by an event loop that has gone
    if fetch is None:
        if not _openrouter_list_is_due(api_base):
            return
        # Held before the first await, so the synchronous path starts no thread
        # of its own for the same list.
        _hold_openrouter_list(api_base)
        fetch = asyncio.ensure_future(
            asyncio.to_thread(_refresh_openrouter_limits, api_base)
        )
        _openrouter_fetches[api_base] = fetch

        def forget(done: asyncio.Future[None]) -> None:
            if _openrouter_fetches.get(api_base) is done:
                del _openrouter_fetches[api_base]

        fetch.add_done_callback(forget)
    # Shielded: one caller running out of time does not cancel it for the rest.
    await asyncio.shield(fetch)


def get_safe_max_tokens(
    model_name: str,
    requested: int = DEFAULT_JSON_MAX_TOKENS,
    config: LLMConfig | None = None,
) -> int:
    """Return a token count safe for the given model, clamped to its output limit.

    Queries LiteLLM's model registry for ``max_output_tokens`` and returns
    ``min(requested, model_limit)`` so callers never send a value that exceeds
    what the backend actually supports.

    If the model is not in the registry (e.g. custom Ollama models), it falls
    back to a conservative limit. The verified OpenCode Zen HY3 route is an
    exception because JSON extraction disables reasoning for that model and
    needs the full structured-output budget.

    Args:
        model_name: LiteLLM-formatted model name (from get_model_name).
        requested: Desired token budget; defaults to DEFAULT_JSON_MAX_TOKENS.
        config: Optional provider configuration for scoped compatibility rules.

    Returns:
        Safe token count, clamped correctly and always >= 1.
    """
    safe_requested = max(1, requested)

    try:
        info = _litellm().get_model_info(model=model_name, **_ollama_server(config))
        model_limit = info.get("max_output_tokens") or info.get("max_tokens")
        if model_limit and isinstance(model_limit, int) and model_limit > 0:
            safe = min(safe_requested, model_limit)
            if safe < safe_requested:
                logging.debug(
                    "max_tokens clamped %d → %d for model %s (model limit)",
                    safe_requested,
                    safe,
                    model_name,
                )
            return safe
    except Exception:
        pass  # Model not in registry, drop down to fallback logic

    if config is not None and config.provider == "openrouter":
        published = _openrouter_output_limit(config)
        if published:
            return min(safe_requested, published)

    fallback_limit = (
        DEFAULT_JSON_MAX_TOKENS
        if config is not None and _uses_opencode_zen_hy3(config)
        else FALLBACK_MAX_TOKENS
    )
    safe = min(safe_requested, fallback_limit)
    logging.debug(
        "Model %s not in LiteLLM registry, using fallback max_tokens %d",
        model_name,
        safe,
    )
    return safe


def _appears_truncated(data: dict, schema_type: str = "resume") -> bool:
    """LLM-001: Check if JSON data appears to be truncated.

    Detects suspicious patterns indicating incomplete responses.
    The checks are schema-aware so that enrichment/diff/keyword outputs
    are not evaluated against resume-structure heuristics.

    Args:
        data: Parsed JSON dict.
        schema_type: Expected schema — "resume" (full resume), "enrichment"
            (analyze output), "diff" (diff changes), "keywords", or
            "interview_prep".
            Determines which fields are checked for truncation.
    """
    if not isinstance(data, dict):
        return False

    if schema_type == "resume":
        # A resume can legitimately omit or empty every optional section.
        # Callers that need stronger guarantees provide a response validator
        # based on their source contract.
        return False

    if schema_type == "enrichment":
        # Enrichment analyze returns items_to_enrich + questions.
        # Empty arrays are valid (resume is already strong).
        # Only flag if keys are entirely missing (LLM ignored structure).
        if "items_to_enrich" not in data or "questions" not in data:
            logging.warning(
                "Possible truncation detected: enrichment missing required keys"
            )
            return True
        return False

    if schema_type == "interview_prep":
        required = {
            "role_fit_analysis",
            "resume_questions",
            "project_follow_ups",
            "skill_gaps",
            "talking_points",
        }
        missing = required - set(data)
        if missing:
            logging.warning(
                "Possible truncation detected: interview_prep missing required keys: %s",
                ", ".join(sorted(missing)),
            )
            return True
        return False

    # For "diff", "keywords", and unknown schemas: no truncation heuristics.
    # Diff may legitimately return empty changes; keywords may return empty
    # lists when the job description has no actionable terms.
    return False


def _supports_temperature(
    model_name: str,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
) -> bool:
    """Check if the model supports the given temperature value.

    Uses LiteLLM model registry for capability detection, with
    narrowly scoped fallbacks for known restrictions:
      - Anthropic claude-opus-4.*: temperature is deprecated
      - Moonshot kimi-k2.6: only temperature=1 allowed
      - Reasoning GPT-5 models: non-default values require registry
        support for no-reasoning mode and an effective effort of "none"

    Queries LiteLLM's model info for every provider so that capability is
    determined from the registry rather than a provider-wide exemption.

    Args:
        model_name: LiteLLM-formatted model name (from get_model_name).
        temperature: The temperature value to check. If None, returns True
            (caller isn't setting a specific value).
        reasoning_effort: Configured reasoning mode. None means the request
            omits the parameter and uses a model's no-reasoning default.

    Returns:
        True if the model supports the given temperature, False otherwise.
    """
    if temperature is None:
        return True

    # Ollama models are often not in LiteLLM's registry (custom/local),
    # but they universally support temperature.
    if model_name.startswith(("ollama/", "ollama_chat/")):
        return True

    try:
        info = _litellm().get_model_info(model=model_name)
        supported_params = info.get("supported_openai_params", [])
        if "temperature" not in supported_params:
            return False
    except Exception:
        # Model not in LiteLLM's registry — be conservative and skip
        # temperature to avoid BadRequestError from unsupported params.
        logging.debug(
            "Model %s not in LiteLLM registry, skipping temperature", model_name
        )
        return False

    # LiteLLM's model map flags models that removed sampling parameters (e.g.
    # Claude Opus 5.5), even where get_model_info() still lists temperature.
    registry_entry = _litellm().model_cost.get(info.get("key"), {})
    if registry_entry.get("supports_sampling_params") is False:
        return False

    # Provider-specific restrictions not captured by the registry.
    # Anthropic Opus 4.x deprecated temperature entirely.
    if "claude-opus-4" in model_name.lower():
        return False

    # Moonshot kimi-k2.6 only allows temperature=1.
    if "kimi-k2.6" in model_name.lower() and temperature != 1.0:
        return False

    # GPT-5 reasoning models allow flexible sampling only when the model map
    # advertises a no-reasoning mode and the effective effort is "none": the
    # configured reasoning_effort, or the model's default_reasoning_effort when
    # the request omits it. Supporting "none" is not defaulting to it (gpt-5.5
    # supports it but defaults to reasoning); this mirrors LiteLLM's own gate.
    # LiteLLM routes the exact gpt-5-chat* family through its regular chat
    # transform (versioned names such as gpt-5.1-chat remain reasoning models),
    # so preserve sampling for that family even though its current registry
    # metadata says supports_reasoning=True. Provider prefixes are ignored so
    # OpenAI, Azure, and registered compatible aliases receive the same
    # capability decision. Unknown compatible aliases returned False above.
    normalized_model = model_name.rsplit("/", 1)[-1].lower()
    is_reasoning_gpt5 = normalized_model.startswith(
        "gpt-5"
    ) and not normalized_model.startswith("gpt-5-chat")
    reasoning_capability = info.get("supports_reasoning")
    if (
        is_reasoning_gpt5
        and temperature != 1.0
        and not isinstance(reasoning_capability, bool)
    ):
        logging.warning(
            "Missing or invalid reasoning capability for %s; omitting temperature",
            model_name,
        )
        return False
    if is_reasoning_gpt5 and reasoning_capability is True and temperature != 1.0:
        effective_effort = (
            reasoning_effort
            if reasoning_effort is not None
            else info.get("default_reasoning_effort")
        )
        supports_no_reasoning = info.get("supports_none_reasoning_effort") is True
        if not supports_no_reasoning or effective_effort != "none":
            return False

    return True


def _get_retry_temperature(
    model_name: str,
    attempt: int,
    base_temp: float = 0.1,
    reasoning_effort: str | None = None,
) -> float | None:
    """LLM-002: Get temperature for retry attempt.

    Returns None if the model does not accept the requested temperature.
    Returns 1.0 for kimi-k2.6, which requires an explicit temperature=1.
    Otherwise returns increasing temperatures for retry variation. GPT-5
    capability checks include the configured reasoning mode; None means the
    request omits reasoning_effort rather than sending a literal "none".
    """
    # Moonshot kimi-k2.6 only allows temperature=1.
    if "kimi-k2.6" in model_name.lower():
        return 1.0

    if not _supports_temperature(
        model_name, base_temp, reasoning_effort=reasoning_effort
    ):
        return None

    temperatures = [base_temp, 0.3, 0.5, 0.7]
    return temperatures[min(attempt, len(temperatures) - 1)]


def _calculate_timeout(
    operation: str,
    max_tokens: int = 4096,
    provider: str = "openai",
) -> int:
    """LLM-005: Calculate adaptive timeout based on operation and parameters."""
    base_timeouts = {
        "health_check": LLM_TIMEOUT_HEALTH_CHECK,
        "completion": LLM_TIMEOUT_COMPLETION,
        "json": LLM_TIMEOUT_JSON,
    }

    base = base_timeouts.get(operation, LLM_TIMEOUT_COMPLETION)

    # Scale by token count (relative to 4096 baseline)
    token_factor = max(1.0, max_tokens / 4096)

    # Provider-specific latency adjustments
    provider_factors = {
        "openai": 1.0,
        "anthropic": 1.2,
        "azure_foundry": 1.2,
        "openrouter": 1.5,  # More variable latency
        "groq": 1.0,
        "ollama": 2.0,  # Local models can be slower
    }
    provider_factor = provider_factors.get(provider, 1.0)

    return int(base * token_factor * provider_factor)


def _is_own_server(config: LLMConfig) -> bool:
    """Whether the model is on a server the user runs or named by Base URL."""
    return _compatible_server_model_name(config) is not None


def operation_timeout_seconds(config: LLMConfig | None = None) -> float:
    """The time budget for one AI operation with the configured model.

    A model on the user's own server gets ``LOCAL_LLM_TIMEOUT_SECONDS`` when
    that is the longer of the two: local models are slow.
    """
    if config is None:
        config = get_llm_config()
    limit = settings.request_timeout_seconds
    if _is_own_server(config):
        limit = max(limit, settings.local_llm_timeout_seconds)
    return float(limit)


def _call_timeout(config: LLMConfig, operation: str, max_tokens: int) -> float:
    """The transport timeout for one model call, within the operation's budget."""
    allowance: float = _calculate_timeout(operation, max_tokens, config.provider)
    if _is_own_server(config):
        # A slow answer is the normal case here, and a retry would start the
        # same answer from the beginning. Only the budget ends the call.
        allowance = max(allowance, operation_timeout_seconds(config))
    return remaining_timeout(allowance)


def _strip_thinking_tags(content: str) -> str:
    """Strip thinking/reasoning tags from model output.

    Ollama thinking models (deepseek-r1, qwq, etc.) wrap their reasoning
    in <think>...</think> tags. The actual answer follows after the closing
    tag. Strip these so JSON extraction finds the real output.
    """
    # Remove <think>...</think> blocks (including multiline)
    stripped = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)
    # Also handle unclosed <think> tag (model may still be "thinking" at end)
    stripped = re.sub(r"<think>.*", "", stripped, flags=re.DOTALL)
    return stripped.strip()


def _object_starts_inside_array(content: str, object_start: int) -> bool:
    """Return whether the prefix is valid JSON array grammar around the object."""
    array_starts: list[int] = []
    in_string = False
    escaped = False
    for index, char in enumerate(content[:object_start]):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "[":
            array_starts.append(index)
        elif char == "]" and array_starts:
            array_starts.pop()
    if not array_starts:
        return False

    candidate = content[array_starts[0] : object_start] + "{}" + "]" * len(array_starts)
    try:
        value, end = json.JSONDecoder().raw_decode(candidate)
    except RecursionError:
        # Treat prefixes too deeply nested for the decoder as unreadable arrays
        # instead of salvaging an object from inside them.
        return True
    except json.JSONDecodeError:
        # An object-like fragment inside an unclosed array string is not a
        # trustworthy recovery point. Plain bracketed prose remains salvageable.
        return in_string
    return isinstance(value, list) and not candidate[end:].strip()


def _extract_json(content: str, _depth: int = 0) -> str:
    """Extract JSON from LLM response, handling various formats.

    LLM-001: Improved to detect and reject likely truncated JSON.
    LLM-007: Improved error messages for debugging.
    JSON-010: Added recursion depth and size limits.
    """
    # JSON-010: Safety limits
    if _depth > MAX_JSON_EXTRACTION_RECURSION:
        raise ValueError(f"JSON extraction exceeded max recursion depth: {_depth}")
    if len(content) > MAX_JSON_CONTENT_SIZE:
        raise ValueError(f"Content too large for JSON extraction: {len(content)} bytes")

    original = content

    # Strip thinking model tags (deepseek-r1, qwq, etc.)
    if "<think>" in content:
        content = _strip_thinking_tags(content)

    # Remove markdown code blocks
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0]
    elif "```" in content:
        parts = content.split("```")
        if len(parts) >= 2:
            content = parts[1]
            # Remove language identifier if present (e.g., "json\n{...")
            if content.startswith(("json", "JSON")):
                content = content[4:]

    content = content.strip()

    if content.startswith("["):
        raise ValueError("Expected a JSON object, received a top-level array")

    # If content starts with {, find the matching }
    if content.startswith("{"):
        depth = 0
        end_idx = -1
        in_string = False
        escape_next = False

        for i, char in enumerate(content):
            if escape_next:
                escape_next = False
                continue
            if char == "\\":
                escape_next = True
                continue
            if char == '"' and not escape_next:
                in_string = not in_string
                continue
            if in_string:
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    end_idx = i
                    break

        # LLM-001: Check for unbalanced braces - loop ended without depth reaching 0
        if end_idx == -1 and depth != 0:
            logging.warning(
                "JSON extraction found unbalanced braces (depth=%d), possible truncation",
                depth,
            )

        if end_idx != -1:
            return content[: end_idx + 1]

    # Try to find JSON object in the content (only if not already at start)
    start_idx = content.find("{")
    if start_idx < 0 and "[" in content:
        raise ValueError("Expected a JSON object, received a top-level array")
    if start_idx >= 0 and _object_starts_inside_array(content, start_idx):
        raise ValueError("Expected a JSON object, received a top-level array")
    if start_idx > 0:
        # Only recurse if { is found after position 0 to avoid infinite recursion
        return _extract_json(content[start_idx:], _depth + 1)

    # LLM-007: Log unrecognized format for debugging
    # Model output can include a user's full resume or job description.  Keep
    # diagnostics useful without writing that personal content to server logs.
    logging.error(
        "Could not extract JSON from response format (response length: %d)",
        len(content) if content else 0,
    )
    # Do not include model output in the exception either: callers log this
    # exception and model output can contain a user's resume or job details.
    raise ValueError(f"No JSON found in response (response length: {len(original)})")


# What the current complete_json call is for ("job_keywords", "resume_diff", ...).
# It never leaves the process: test fakes read it to pick a reply without
# matching prompt text, which changes whenever a prompt is edited.
_operation: ContextVar[str | None] = ContextVar("llm_operation", default=None)


def current_operation() -> str | None:
    """The ``operation`` label of the complete_json call in progress, if any."""
    return _operation.get()


async def complete_json(
    prompt: str,
    system_prompt: str | None = None,
    config: LLMConfig | None = None,
    max_tokens: int = 4096,
    retries: int = 2,
    schema_type: str = "resume",
    response_validator: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    operation: str | None = None,
) -> dict[str, Any]:
    """Make a completion request expecting JSON response; ``operation`` names it
    for ``current_operation()`` while it runs. See ``_complete_json``."""
    token = _operation.set(operation)
    try:
        return await _complete_json(
            prompt,
            system_prompt=system_prompt,
            config=config,
            max_tokens=max_tokens,
            retries=retries,
            schema_type=schema_type,
            response_validator=response_validator,
        )
    finally:
        _operation.reset(token)


async def _complete_json(
    prompt: str,
    system_prompt: str | None = None,
    config: LLMConfig | None = None,
    max_tokens: int = 4096,
    retries: int = 2,
    schema_type: str = "resume",
    response_validator: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Make a completion request expecting JSON response.

    Uses JSON mode when available, with app-level retries for content-quality
    issues (malformed JSON, truncation).  Transport retries (429, 500, timeout)
    are handled by the Router and are NOT retried again here.

    Args:
        schema_type: Expected schema — "resume", "enrichment", "diff",
            "keywords", or "interview_prep". Passed to _appears_truncated for
            context-aware truncation detection and used to tailor retry hints.
        response_validator: Optional synchronous schema/source validator. A
            ``ValueError`` rejects the content inside this retry budget.
    """
    validate_prompt_size(prompt + (system_prompt or ""))
    router, config = get_router(config)
    model_name = get_model_name(config)

    # Build messages
    json_system = (
        system_prompt or ""
    ) + "\n\nYou must respond with valid JSON only. No explanations, no markdown."
    messages = [
        {"role": "system", "content": json_system},
        {"role": "user", "content": prompt},
    ]

    # Unknown compatible servers may reject response_format (LM Studio answers
    # it with a 400), so a compatible server gets JSON mode only from the
    # allowlist. The registry can't decide for it: building the Router
    # registers the model, after which LiteLLM lists JSON mode for any name.
    # Other providers use JSON mode when LiteLLM advertises it; prompt-only
    # JSON remains the portable default.
    #
    # The ChatGPT plan route has no JSON mode to opt into: never send it, even
    # when the slug is in LiteLLM's registry. The prompt plus extraction and
    # retries below carry JSON for that provider, as for claude_cli.
    if config.provider == "openai_compatible":
        use_json_mode = _openai_compatible_supports_json_mode(config)
    else:
        use_json_mode = config.provider != "chatgpt" and _supports_json_mode(model_name)
    json_mode_failed = False
    thinking_exhausted_budget = False

    for attempt in range(retries + 1):
        try:
            kwargs: dict[str, Any] = {
                "model": "primary",
                "messages": messages,
                **_output_token_kwarg(config, max_tokens),
                "timeout": _call_timeout(config, "json", max_tokens),
            }
            # LLM-002: Increase temperature on retry for variation
            retry_temp = _get_retry_temperature(
                model_name, attempt, reasoning_effort=config.reasoning_effort
            )
            if retry_temp is not None:
                kwargs["temperature"] = retry_temp
            reasoning_effort = config.reasoning_effort
            # Azure Foundry GPT-5 deployments can burn their whole budget on
            # reasoning and return no visible content. Dropping to minimal
            # effort on retry leaves room for the JSON itself. Scoped to this
            # provider so other providers keep their configured effort.
            #
            # Note this only engages when reasoning_effort was explicitly set:
            # the default is None (see LLMConfig and Settings), which the
            # frontend documents as "do not send the parameter". The empty
            # responses that motivated this were most likely caused by the
            # `gpt5_series/` prefix falling out of LiteLLM's model registry and
            # clamping max_tokens to 4096 — fixed above. Kept as belt-and-braces
            # for users who do configure an effort level.
            if (
                attempt > 0
                and config.provider == "azure_foundry"
                and reasoning_effort in ("low", "medium", "high")
            ):
                reasoning_effort = "minimal"
            if thinking_exhausted_budget:
                reasoning_effort = _effort_after_thinking(
                    config, reasoning_effort, max_tokens
                )
            # HY3-Free on OpenCode Zen otherwise spends much of its output
            # allocation in ``reasoning_content`` and truncates large resume
            # JSON. LiteLLM filters unknown top-level parameters, so use its
            # OpenAI-compatible ``extra_body`` passthrough for the HY3-native
            # no_think setting. Scope it to structured-output requests only.
            if _uses_opencode_zen_hy3(config):
                kwargs["extra_body"] = {"reasoning_effort": "no_think"}
            else:
                _apply_reasoning_effort(
                    config,
                    kwargs,
                    reasoning_effort,
                    max_tokens,
                    thought_unasked=thinking_exhausted_budget,
                )

            # JSON-012: Fallback to prompt-only JSON mode after JSON-mode failure.
            # LiteLLM registry may report support for models that the upstream
            # aggregator (OpenRouter) cannot actually serve with response_format.
            if use_json_mode and not json_mode_failed:
                kwargs["response_format"] = {"type": "json_object"}

            response = await _route_acompletion(config, router, **kwargs)
            # Never parse ``reasoning_content`` as JSON.  If the model has
            # consumed its budget on reasoning but produced no final answer,
            # treat it as an empty completion and retry with the full budget.
            content = _extract_choice_primary_text(response.choices[0])

            # A response cut at max_tokens usually holds no answer or a partial
            # one, but the JSON can end exactly at the limit. Parse it first and
            # name the budget as the cause only when the answer is unusable.
            budget_exhausted = _output_budget_exhausted(response)
            # Sticky: a later length stop without reasoning tokens must not
            # send the next attempt back to the default effort.
            if budget_exhausted and _thinking_used_the_budget(response):
                thinking_exhausted_budget = True

            try:
                if not content:
                    raise ValueError("Empty response from LLM")

                # Do not log response bodies: they frequently contain a resume
                # or a job description and are therefore user-provided personal
                # data.
                logging.debug(
                    "Received LLM JSON response (attempt %d, length: %d)",
                    attempt + 1,
                    len(content),
                )

                # Extract and parse JSON
                json_str = _extract_json(content)
                result = json.loads(json_str)

                if not isinstance(result, dict):
                    raise ValueError("Expected a JSON object")
                if response_validator is not None:
                    result = response_validator(result)
                    if not isinstance(result, dict):
                        raise ValueError("Response validator must return a JSON object")
            except ValueError as e:
                # json.JSONDecodeError is a ValueError. After a length stop the
                # budget is the cause, so JSON mode is not blamed for it.
                if budget_exhausted:
                    raise _budget_exhausted_error(max_tokens, response) from e
                raise

            truncated = _appears_truncated(result, schema_type)
            # The last attempt keeps a parsed result that looks truncated, as
            # before the budget check: the truncation test is a heuristic.
            if truncated and budget_exhausted and attempt < retries:
                raise _budget_exhausted_error(max_tokens, response)

            # LLM-001: Check if parsed result appears truncated
            if truncated:
                if attempt < retries:
                    logging.warning(
                        "Parsed JSON appears truncated (attempt %d/%d), retrying",
                        attempt + 1,
                        retries + 1,
                    )
                    if schema_type == "resume":
                        hint = "\n\nIMPORTANT: Output the COMPLETE JSON object with ALL sections. Do not truncate."
                    elif schema_type == "enrichment":
                        hint = "\n\nIMPORTANT: Output the COMPLETE JSON object with ALL keys: items_to_enrich, questions, analysis_summary. Do not truncate."
                    elif schema_type == "interview_prep":
                        hint = "\n\nIMPORTANT: Output the COMPLETE JSON object with ALL keys: role_fit_analysis, resume_questions, project_follow_ups, skill_gaps, talking_points. Do not truncate."
                    else:
                        hint = "\n\nIMPORTANT: Output ONLY a valid JSON object. Start with { and end with }."
                    messages[-1]["content"] = prompt + hint
                    continue
                logging.warning(
                    "Parsed JSON appears truncated on final attempt, proceeding with result"
                )

            return result

        except json.JSONDecodeError as e:
            # Content quality — malformed JSON, retry with prompt hint
            logging.warning(f"JSON parse failed (attempt {attempt + 1}): {e}")
            if use_json_mode and not json_mode_failed:
                # JSON-012: Registry claimed JSON mode support but the upstream
                # failed to return valid JSON. Disable JSON mode for retries.
                json_mode_failed = True
                logging.warning(
                    "JSON mode failed for %s, falling back to prompt-only (attempt %d)",
                    model_name,
                    attempt + 1,
                )
            if attempt < retries:
                messages[-1]["content"] = (
                    prompt
                    + "\n\nIMPORTANT: Output ONLY a valid JSON object. Start with { and end with }."
                )
                continue
            raise ValueError(f"Failed to parse JSON after {retries + 1} attempts: {e}")

        except ValueError as e:
            # Content quality — empty response, JSON extraction failure
            logging.warning(f"Content extraction failed (attempt {attempt + 1}): {e}")
            if attempt < retries:
                messages[-1]["content"] = (
                    prompt
                    + "\n\nIMPORTANT: Output ONLY a valid JSON object that satisfies every requested field and type."
                )
                continue
            raise

        except _litellm().BadRequestError as e:
            # JSON-012b: some OpenAI-compatible servers (e.g. LM Studio) report
            # response_format support via the registry but reject
            # {"type": "json_object"} with a 400 (issue #857). The Router does
            # not retry bad requests, so recover here by disabling JSON mode and
            # retrying prompt-only. A 400 with no body at all is treated the
            # same way: JSON mode is the one thing here a server may refuse
            # without a word. 400s that give another reason (e.g. context
            # length) still propagate.
            if (
                use_json_mode
                and not json_mode_failed
                and (
                    _is_response_format_unsupported(e) or _is_unexplained_bad_request(e)
                )
            ):
                json_mode_failed = True
                logging.warning(
                    "Provider rejected response_format for %s; falling back to "
                    "prompt-only JSON mode (attempt %d)",
                    model_name,
                    attempt + 1,
                )
                if attempt < retries:
                    continue
            raise

        except Exception:
            # Transport errors — Router already retried with backoff.
            # Cooldowns are disabled (see _build_router); no additional
            # retry is attempted here.
            raise

    raise ValueError(f"Failed after {retries + 1} attempts")
