"""Transport-level contract tests for app.llm.

These exercise the REAL request path in app/llm.py (``complete`` /
``complete_json`` / ``check_llm_health``) instead of mocking
``router.acompletion``. We stand up a fake HTTP server with ``respx`` and let
litellm's real client issue the request over the wire, so we finally have
regression coverage for the long-standing "Ollama doesn't work" reports and the
local ``openai_compatible`` server path (issue #751).

EVERY test in this module is a TRUE respx HTTP test: litellm's client actually
serialises a request, sends it through httpx's transport, and parses the mocked
HTTP response. No ``router.acompletion`` / ``litellm.acompletion`` boundary
mocks are used.

Why the autouse ``_litellm_httpx_transport`` fixture exists: litellm 1.86
defaults to an aiohttp-based transport (``LiteLLMAiohttpTransport``) for its
HTTP handler. respx hooks httpx's ``AsyncHTTPTransport``, so aiohttp requests
sail straight past it to the real network. Setting
``litellm.disable_aiohttp_transport = True`` forces litellm back onto httpx,
which respx can intercept. We also flush litellm's in-memory client cache so a
client built under the aiohttp transport in an earlier test can't be reused.
"""

import json

import httpx
import pytest
import respx

from app.llm import LLMConfig, check_llm_health, complete, complete_json


@pytest.fixture(autouse=True)
def _reset_router(monkeypatch):
    """Reset the module-global Router cache between tests.

    ``get_router`` caches ``_router`` / ``_router_config_key`` globally, so
    without this an explicit config from one test would bleed into the next.
    """
    import app.llm as llm

    monkeypatch.setattr(llm, "_router", None)
    monkeypatch.setattr(llm, "_router_config_key", "")


@pytest.fixture(autouse=True)
def _litellm_httpx_transport(monkeypatch):
    """Force litellm onto httpx so respx can intercept the request.

    See the module docstring for the aiohttp-vs-httpx rationale. ``monkeypatch``
    restores the original flag after the test; the client-cache flush is a
    harmless one-way reset.
    """
    import litellm

    monkeypatch.setattr(litellm, "disable_aiohttp_transport", True, raising=False)
    try:
        litellm.in_memory_llm_clients_cache.flush_cache()
    except Exception:  # noqa: BLE001 - cache is best-effort; never fail setup on it
        pass


# ---------------------------------------------------------------------------
# Response-body builders mirroring each provider's wire format
# ---------------------------------------------------------------------------


def _openai_chat_completion(content, model="llama-3.1-8b"):
    """An OpenAI Chat Completions response body (openai / openai_compatible)."""
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 1700000000,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


def _ollama_chat_response(content, model="llama3"):
    """An Ollama /api/chat (non-streaming) response body."""
    return {
        "model": model,
        "created_at": "2024-01-01T00:00:00Z",
        "message": {"role": "assistant", "content": content},
        "done": True,
        "done_reason": "stop",
    }


def _ollama_show_response():
    """A minimal Ollama /api/show response.

    litellm's ollama_chat path probes ``{default_host}/api/show`` to learn the
    model's capabilities before the real completion. We stub it so the probe
    doesn't reach a real daemon.
    """
    return {
        "license": "",
        "modelfile": "",
        "parameters": "",
        "template": "",
        "details": {"family": "llama", "parameter_size": "8B"},
        "model_info": {},
        "capabilities": ["completion"],
    }


# ---------------------------------------------------------------------------
# openai_compatible (llama.cpp / vLLM / LM Studio) — TRUE respx HTTP
# ---------------------------------------------------------------------------


class TestOpenAICompatibleTransport:
    """complete() against a fake OpenAI-compatible server over real HTTP."""

    @respx.mock
    async def test_complete_happy_path_roundtrips_v1_base(self):
        """A /v1 base URL round-trips intact and content flows back.

        Regression guard for issue #751: the OpenAI client must hit
        ``{api_base}/chat/completions`` with the pasted ``/v1`` preserved
        exactly once (no ``/v1/v1`` duplication, no stripped ``/v1``).
        """
        route = respx.post("http://local-llm.test/v1/chat/completions").mock(
            return_value=httpx.Response(
                200, json=_openai_chat_completion("hello world")
            )
        )

        cfg = LLMConfig(
            provider="openai_compatible",
            model="llama-3.1-8b",
            api_key="",
            api_base="http://local-llm.test/v1",
        )
        out = await complete("Hello", config=cfg)

        assert out == "hello world"
        assert route.called
        # The normalized URL must be the pasted /v1 base + /chat/completions.
        assert str(route.calls.last.request.url) == (
            "http://local-llm.test/v1/chat/completions"
        )

    @respx.mock
    async def test_complete_strips_thinking_tags_over_the_wire(self):
        """<think>...</think> reasoning is stripped from the transport output.

        deepseek-r1 / qwq style models emit reasoning wrapped in <think> tags
        before the real answer; complete() must return only the answer.
        """
        respx.post("http://local-llm.test/v1/chat/completions").mock(
            return_value=httpx.Response(
                200,
                json=_openai_chat_completion(
                    "<think>reasoning here</think>actual answer"
                ),
            )
        )

        cfg = LLMConfig(
            provider="openai_compatible",
            model="deepseek-r1",
            api_key="",
            api_base="http://local-llm.test/v1",
        )
        out = await complete("Hello", config=cfg)

        assert out == "actual answer"

    @respx.mock
    async def test_complete_json_parses_fenced_json_over_the_wire(self):
        """complete_json runs the real _extract_json on transport output.

        The model returns JSON wrapped in a ```json code fence (a common LLM
        habit). complete_json must strip the fence and return the parsed dict.
        """
        fenced = (
            '```json\n{"required_skills": ["Python"], "keywords": ["fastapi"]}\n```'
        )
        route = respx.post("http://local-llm.test/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_openai_chat_completion(fenced))
        )

        cfg = LLMConfig(
            provider="openai_compatible",
            model="llama-3.1-8b",
            api_key="",
            api_base="http://local-llm.test/v1",
        )
        out = await complete_json(
            "Extract keywords", config=cfg, schema_type="keywords"
        )

        assert out == {"required_skills": ["Python"], "keywords": ["fastapi"]}
        assert route.called

    @respx.mock
    async def test_complete_json_sends_no_json_mode_to_an_unlisted_server(self):
        """LM Studio refuses OpenAI JSON mode with a 400, and the one reported
        from dev had no body to say why, so nothing could fall back from it.

        A compatible server gets JSON mode only from JSON_MODE_VERIFIED_HOSTS.
        Building the Router registers the model with LiteLLM's registry, which
        then lists JSON mode for any model name, so the registry can't decide.
        """

        def lm_studio(request: httpx.Request) -> httpx.Response:
            if "response_format" in json.loads(request.content):
                return httpx.Response(400)
            return httpx.Response(
                200, json=_openai_chat_completion('{"keywords": ["fastapi"]}')
            )

        route = respx.post("http://lm-studio.test:1234/v1/chat/completions").mock(
            side_effect=lm_studio
        )
        cfg = LLMConfig(
            provider="openai_compatible",
            model="qwen/qwen3-8b",
            api_key="",
            api_base="http://lm-studio.test:1234/v1",
        )

        out = await complete_json(
            "Extract keywords", config=cfg, schema_type="keywords"
        )

        assert out == {"keywords": ["fastapi"]}
        sent = [json.loads(call.request.content) for call in route.calls]
        assert ["response_format" in body for body in sent] == [False]

    @respx.mock
    async def test_a_400_that_gives_no_reason_is_retried_without_json_mode(self):
        """The OpenAI provider pointed at a local server gets JSON mode (the
        registry lists it once the Router is built). A server that refuses it
        without saying why is asked again with the prompt alone.
        """

        def lm_studio(request: httpx.Request) -> httpx.Response:
            if "response_format" in json.loads(request.content):
                return httpx.Response(400)
            return httpx.Response(
                200, json=_openai_chat_completion('{"keywords": ["fastapi"]}')
            )

        route = respx.post("http://lm-studio.test:1234/v1/chat/completions").mock(
            side_effect=lm_studio
        )
        cfg = LLMConfig(
            provider="openai",
            model="openai/gpt-oss-20b",
            api_key="lm-studio",
            api_base="http://lm-studio.test:1234/v1",
        )

        out = await complete_json(
            "Extract keywords", config=cfg, schema_type="keywords"
        )

        assert out == {"keywords": ["fastapi"]}
        sent = [json.loads(call.request.content) for call in route.calls]
        assert ["response_format" in body for body in sent] == [True, False]

    @respx.mock
    async def test_a_400_that_gives_a_reason_is_not_retried(self):
        route = respx.post("http://lm-studio.test:1234/v1/chat/completions").mock(
            return_value=httpx.Response(
                400,
                json={"error": {"message": "context length exceeded: 9000 > 4096"}},
            )
        )
        cfg = LLMConfig(
            provider="openai",
            model="openai/gpt-oss-20b",
            api_key="lm-studio",
            api_base="http://lm-studio.test:1234/v1",
        )

        with pytest.raises(Exception, match="context length exceeded"):
            await complete_json("Extract keywords", config=cfg, schema_type="keywords")

        assert route.call_count == 1

    @pytest.mark.parametrize(
        ("provider", "model", "sent_model"),
        [
            # The server's own id goes out whole, even when it starts with a
            # name LiteLLM uses as a provider prefix.
            ("openai_compatible", "openai/gpt-oss-20b", "openai/gpt-oss-20b"),
            (
                "openai_compatible",
                "deepseek/deepseek-r1-0528-qwen3-8b",
                "deepseek/deepseek-r1-0528-qwen3-8b",
            ),
            (
                "openai_compatible",
                "anthropic/claude-sonnet-4.5",
                "anthropic/claude-sonnet-4.5",
            ),
            ("openai_compatible", "claude-sonnet-4-5", "claude-sonnet-4-5"),
            # The OpenAI provider with a Base URL: a local name routes at all,
            # and a saved "openai/" prefix still means what it did.
            ("openai", "qwen3-8b", "qwen3-8b"),
            ("openai", "qwen/qwen3-8b", "qwen/qwen3-8b"),
            ("openai", "claude-sonnet-4-5", "claude-sonnet-4-5"),
            ("openai", "openai/gpt-oss-20b", "gpt-oss-20b"),
        ],
    )
    @respx.mock
    async def test_a_compatible_server_gets_openai_chat_with_its_own_model_id(
        self, provider: str, model: str, sent_model: str
    ):
        route = respx.post("http://lm-studio.test:1234/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_openai_chat_completion("hello"))
        )
        cfg = LLMConfig(
            provider=provider,
            model=model,
            api_key="lm-studio",
            api_base="http://lm-studio.test:1234/v1",
        )

        assert await complete("Say hello", config=cfg) == "hello"

        assert json.loads(route.calls.last.request.content)["model"] == sent_model

    @respx.mock
    async def test_a_refused_temperature_is_left_out_of_the_next_request(self):
        """A model the registry does not list is sent a temperature once the
        Router is built. A server that refuses it is asked again without."""

        def gateway(request: httpx.Request) -> httpx.Response:
            if "temperature" in json.loads(request.content):
                return httpx.Response(
                    400,
                    json={
                        "error": {
                            "message": "`temperature` is deprecated for this model.",
                            "type": "invalid_request_error",
                        }
                    },
                )
            return httpx.Response(200, json=_openai_chat_completion("hello"))

        route = respx.post("http://lm-studio.test:1234/v1/chat/completions").mock(
            side_effect=gateway
        )
        cfg = LLMConfig(
            provider="openai_compatible",
            model="opus-next",
            api_key="lm-studio",
            api_base="http://lm-studio.test:1234/v1",
        )

        assert await complete("Say hello", config=cfg) == "hello"

        sent = [json.loads(call.request.content) for call in route.calls]
        assert ["temperature" in body for body in sent] == [True, False]


# ---------------------------------------------------------------------------
# A pasted Base URL — the path the request is sent to
# ---------------------------------------------------------------------------


class TestPastedBaseUrl:
    """LiteLLM adds only the endpoint to an OpenRouter or Gemini base, so the
    version segment a user pastes has to reach it."""

    @pytest.mark.parametrize(
        "pasted",
        ["http://openrouter.test/api/v1", "http://openrouter.test/api/v1/"],
    )
    @respx.mock
    async def test_openrouter_is_called_under_v1(self, pasted: str):
        route = respx.post("http://openrouter.test/api/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_openai_chat_completion("hello"))
        )
        cfg = LLMConfig(
            provider="openrouter",
            model="anthropic/claude-haiku-4.5",
            api_key="sk-or-test",
            api_base=pasted,
        )

        assert await complete("Say hello", config=cfg) == "hello"
        assert route.call_count == 1

    @pytest.mark.parametrize(
        "model,sent",
        [
            # OpenRouter's own routers and models live under "openrouter/".
            # LiteLLM removes one such segment as its provider prefix, so the
            # id went out as "auto", which OpenRouter does not have.
            ("openrouter/auto", "openrouter/auto"),
            ("openrouter/free", "openrouter/free"),
            ("anthropic/claude-haiku-4.5", "anthropic/claude-haiku-4.5"),
            # A saved LiteLLM prefix keeps meaning what it did.
            ("openrouter/anthropic/claude-haiku-4.5", "anthropic/claude-haiku-4.5"),
            ("openrouter/openrouter/auto", "openrouter/auto"),
        ],
    )
    @respx.mock
    async def test_openrouter_receives_its_own_model_id(self, model: str, sent: str):
        route = respx.post("http://openrouter.test/api/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_openai_chat_completion("hello"))
        )
        cfg = LLMConfig(
            provider="openrouter",
            model=model,
            api_key="sk-or-test",
            api_base="http://openrouter.test/api/v1",
        )

        assert await complete("Say hello", config=cfg) == "hello"
        assert json.loads(route.calls.last.request.read())["model"] == sent

    @pytest.mark.parametrize("version", ["v1", "v1beta"])
    @respx.mock
    async def test_gemini_is_called_under_the_pasted_version(self, version: str):
        route = respx.post(
            f"http://gemini.test/{version}/models/gemini-2.5-flash:generateContent"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {"role": "model", "parts": [{"text": "hello"}]},
                            "finishReason": "STOP",
                        }
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 1,
                        "candidatesTokenCount": 1,
                        "totalTokenCount": 2,
                    },
                },
            )
        )
        cfg = LLMConfig(
            provider="gemini",
            model="gemini-2.5-flash",
            api_key="test-key",
            api_base=f"http://gemini.test/{version}",
        )

        assert await complete("Say hello", config=cfg) == "hello"
        assert route.call_count == 1


# ---------------------------------------------------------------------------
# ollama — TRUE respx HTTP
# ---------------------------------------------------------------------------


class TestOpenRouterOutputLimitLookup:
    """OpenRouter publishes each model's output limit; LiteLLM lists few of them.

    A model LiteLLM does not list was capped at the 4096-token fallback. A
    model that reasons spends those tokens before it answers, so on
    nvidia/nemotron-3-ultra-550b-a55b:free (OpenRouter's limit: 65536) every
    large tailoring call came back as reasoning with no room for the JSON, at
    low effort too, and 4 of 4 tailorings ran out the clock on retries.
    """

    MODELS = {
        "data": [
            {
                "id": "nvidia/nemotron-3-ultra-550b-a55b:free",
                "top_provider": {"max_completion_tokens": 65536},
            },
            {
                "id": "acme/small-writer",
                "top_provider": {"max_completion_tokens": 2048},
            },
            {"id": "acme/no-limit", "top_provider": {"max_completion_tokens": None}},
        ]
    }

    @pytest.fixture(autouse=True)
    def _forget_fetched_limits(self):
        from app import llm

        llm._openrouter_limits.clear()
        llm._openrouter_fetches.clear()
        yield
        llm._openrouter_limits.clear()
        llm._openrouter_fetches.clear()

    @staticmethod
    def _cfg(model: str, api_base: str | None = None) -> LLMConfig:
        return LLMConfig(
            provider="openrouter", model=model, api_key="sk-or-test", api_base=api_base
        )

    @staticmethod
    def _limit(cfg: LLMConfig, requested: int = 8192) -> int:
        from app.llm import get_model_name, get_safe_max_tokens

        return get_safe_max_tokens(get_model_name(cfg), requested, config=cfg)

    @respx.mock
    def test_an_unlisted_model_gets_the_budget_openrouter_publishes(self):
        route = respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(200, json=self.MODELS)
        )

        cfg = self._cfg("nvidia/nemotron-3-ultra-550b-a55b:free")

        assert self._limit(cfg) == 8192
        # The list is public: the key does not go with the lookup.
        assert "authorization" not in route.calls.last.request.headers

    @respx.mock
    def test_a_smaller_published_limit_caps_the_request(self):
        respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(200, json=self.MODELS)
        )

        assert self._limit(self._cfg("acme/small-writer")) == 2048

    @respx.mock
    def test_the_list_is_fetched_once(self):
        route = respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(200, json=self.MODELS)
        )
        cfg = self._cfg("nvidia/nemotron-3-ultra-550b-a55b:free")

        self._limit(cfg)
        self._limit(cfg)

        assert route.call_count == 1

    @respx.mock
    def test_a_routing_suffix_and_a_saved_prefix_find_the_model(self):
        """ ":nitro" picks a route, not a model, and the list has no entry for it."""
        respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(200, json=self.MODELS)
        )

        assert self._limit(self._cfg("acme/small-writer:nitro")) == 2048
        assert self._limit(self._cfg("openrouter/acme/small-writer")) == 2048

    @respx.mock
    def test_the_lookup_follows_a_pasted_base_url(self):
        route = respx.get("https://gateway.test/openrouter/v1/models").mock(
            return_value=httpx.Response(200, json=self.MODELS)
        )

        cfg = self._cfg("acme/small-writer", "https://gateway.test/openrouter/v1/")

        assert self._limit(cfg) == 2048
        assert route.called

    @pytest.mark.parametrize(
        "response",
        [
            httpx.Response(503),
            httpx.Response(200, text="not json"),
            httpx.Response(200, json={"data": "unexpected"}),
        ],
    )
    @respx.mock
    def test_a_failed_lookup_keeps_the_fallback_and_is_not_repeated_at_once(
        self, response: httpx.Response
    ):
        route = respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=response
        )
        cfg = self._cfg("nvidia/nemotron-3-ultra-550b-a55b:free")

        assert self._limit(cfg) == 4096
        assert self._limit(cfg) == 4096
        assert route.call_count == 1

    @respx.mock
    def test_an_unreachable_list_keeps_the_fallback(self):
        respx.get("https://openrouter.ai/api/v1/models").mock(
            side_effect=httpx.ConnectError("connection refused")
        )

        assert self._limit(self._cfg("acme/small-writer")) == 4096

    @respx.mock
    def test_a_model_openrouter_does_not_list_keeps_the_fallback(self):
        respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(200, json=self.MODELS)
        )

        assert self._limit(self._cfg("acme/unknown")) == 4096
        assert self._limit(self._cfg("acme/no-limit")) == 4096

    @respx.mock
    def test_a_router_openrouter_publishes_itself_is_found_by_its_own_id(self):
        """ "openrouter/auto-code" is the id; only a publisher's model has a prefix."""
        respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "openrouter/auto-code",
                            "top_provider": {"max_completion_tokens": 6000},
                        }
                    ]
                },
            )
        )

        assert self._limit(self._cfg("openrouter/auto-code")) == 6000

    @respx.mock
    def test_an_empty_list_is_not_asked_for_again_at_once(self):
        route = respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        cfg = self._cfg("acme/small-writer")

        assert self._limit(cfg) == 4096
        assert self._limit(cfg) == 4096
        assert route.call_count == 1

    async def test_on_the_event_loop_the_list_is_fetched_by_a_thread(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        """A slow list must not stall every other request: this call keeps the
        fallback, and the calls after the fetch get the published limit."""
        import threading

        from app import llm

        fetched_on: list[threading.Thread] = []
        answered = threading.Event()

        def fetch(api_base: str) -> dict[str, int]:
            fetched_on.append(threading.current_thread())
            answered.wait(timeout=5)
            return {"acme/small-writer": 2048}

        monkeypatch.setattr(llm, "_fetch_openrouter_limits", fetch)
        cfg = self._cfg("acme/small-writer")

        # The list has not answered yet, and neither call waits for it.
        assert self._limit(cfg) == 4096
        assert self._limit(cfg) == 4096
        answered.set()
        for thread in threading.enumerate():
            if thread.name == llm._OPENROUTER_LIST_THREAD:
                thread.join(timeout=5)

        assert self._limit(cfg) == 2048
        assert len(fetched_on) == 1
        assert fetched_on[0] is not threading.current_thread()

    async def test_warming_reads_the_list_off_the_loop_before_the_first_call(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        import threading

        from app import llm

        fetched_on: list[threading.Thread] = []

        def fetch(api_base: str) -> dict[str, int]:
            fetched_on.append(threading.current_thread())
            return {"acme/small-writer": 2048}

        cfg = self._cfg("acme/small-writer")
        monkeypatch.setattr(llm, "_fetch_openrouter_limits", fetch)

        await llm.warm_model_limits(cfg)
        await llm.warm_model_limits(cfg)

        assert self._limit(cfg) == 2048
        assert len(fetched_on) == 1
        assert fetched_on[0] is not threading.current_thread()

    async def test_warming_asks_nothing_for_another_provider(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from app import llm

        monkeypatch.setattr(
            llm, "_fetch_openrouter_limits", lambda api_base: pytest.fail("fetched")
        )

        await llm.warm_model_limits(
            LLMConfig(provider="openai", model="gpt-6-luna", api_key="sk-x")
        )

    async def test_requests_that_arrive_together_share_one_fetch_and_both_wait(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        """A second request neither repeats the fetch nor goes on without it:
        going on would leave it with the fallback limit."""
        import asyncio
        import threading

        from app import llm

        fetches: list[str] = []
        answered = threading.Event()

        def fetch(api_base: str) -> dict[str, int]:
            fetches.append(api_base)
            answered.wait(timeout=5)
            return {"acme/small-writer": 2048}

        monkeypatch.setattr(llm, "_fetch_openrouter_limits", fetch)
        cfg = self._cfg("acme/small-writer")

        first = asyncio.create_task(llm.warm_model_limits(cfg))
        second = asyncio.create_task(llm.warm_model_limits(cfg))
        await asyncio.sleep(0.05)
        waiting = (first.done(), second.done())
        answered.set()
        await asyncio.gather(first, second)

        assert waiting == (False, False)
        assert len(fetches) == 1
        assert self._limit(cfg) == 2048
        assert llm._openrouter_fetches == {}

    async def test_a_caller_that_runs_out_of_time_does_not_cancel_the_fetch(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        import asyncio
        import threading

        from app import llm

        answered = threading.Event()

        def fetch(api_base: str) -> dict[str, int]:
            answered.wait(timeout=5)
            return {"acme/small-writer": 2048}

        monkeypatch.setattr(llm, "_fetch_openrouter_limits", fetch)
        cfg = self._cfg("acme/small-writer")

        first = asyncio.create_task(llm.warm_model_limits(cfg))
        second = asyncio.create_task(llm.warm_model_limits(cfg))
        await asyncio.sleep(0.05)
        first.cancel()
        answered.set()
        await second

        assert first.cancelled()
        assert self._limit(cfg) == 2048

    @respx.mock
    def test_a_base_url_without_tls_is_not_asked_for_the_list(self):
        """The list is public and the same everywhere: it is read from
        OpenRouter over HTTPS, never in plaintext from a proxy."""
        plain = respx.get("http://proxy.internal:4000/v1/models").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "acme/small-writer",
                            "top_provider": {"max_completion_tokens": 6000},
                        }
                    ]
                },
            )
        )
        cfg = self._cfg("acme/small-writer")
        cfg.api_base = "http://proxy.internal:4000/v1"

        assert self._limit(cfg) == 6000
        assert plain.call_count == 0

    @respx.mock
    def test_other_providers_are_not_asked(self):
        route = respx.get("https://openrouter.ai/api/v1/models").mock(
            return_value=httpx.Response(200, json=self.MODELS)
        )
        cfg = LLMConfig(
            provider="openai_compatible",
            model="acme/small-writer",
            api_key="",
            api_base="http://localhost:8080/v1",
        )

        assert self._limit(cfg) == 4096
        assert not route.called


class TestClaudeThatThinksByDefault:
    """A small JSON call on a Claude model that thinks unasked.

    Such a model (Sonnet 5 and later, Haiku 5.5) thinks adaptively at its own
    default effort, and the thinking spends the same ``max_tokens`` as the
    answer. A 512-token call came back as thinking only. The retry asks for
    low effort, but it was left out for any call at or below 1024 tokens: that
    floor belongs to models whose effort becomes a thinking budget, and a
    model that thought without being asked takes an effort level with no
    budget. So every retry went out unchanged and failed the same way (2 of 4
    e2e-monitor judge calls on claude-haiku-5-5).
    """

    @staticmethod
    def _message(content: list[dict], stop_reason: str) -> dict:
        return {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "content": content,
            "stop_reason": stop_reason,
            "usage": {"input_tokens": 20, "output_tokens": 512},
        }

    @respx.mock
    async def test_the_retry_after_thinking_used_the_budget_asks_for_low_effort(
        self,
    ):
        route = respx.post("http://anthropic.test/v1/messages").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json=self._message(
                        [
                            {
                                "type": "thinking",
                                "thinking": "Weighing the rubric...",
                                "signature": "sig",
                            }
                        ],
                        "max_tokens",
                    ),
                ),
                httpx.Response(
                    200,
                    json=self._message(
                        [{"type": "text", "text": '{"score": 4}'}], "end_turn"
                    ),
                ),
            ]
        )
        cfg = LLMConfig(
            provider="anthropic",
            model="claude-haiku-5-5",
            api_key="sk-ant-test",
            api_base="http://anthropic.test",
        )

        result = await complete_json(
            "Score this.", config=cfg, max_tokens=512, schema_type="keywords"
        )

        assert result == {"score": 4}
        first, second = (json.loads(call.request.content) for call in route.calls)
        assert "output_config" not in first
        assert second["output_config"] == {"effort": "low"}
        assert second["max_tokens"] == 512

    @respx.mock
    async def test_a_model_with_a_thinking_budget_keeps_the_floor(self):
        """Claude 4.5 turns an effort into a budget of at least 1024 tokens,
        which a 512-token call cannot hold: it still goes out without one."""
        route = respx.post("http://anthropic.test/v1/messages").mock(
            return_value=httpx.Response(
                200,
                json=self._message(
                    [{"type": "text", "text": '{"score": 4}'}], "end_turn"
                ),
            )
        )
        cfg = LLMConfig(
            provider="anthropic",
            model="claude-sonnet-4-5",
            api_key="sk-ant-test",
            api_base="http://anthropic.test",
            reasoning_effort="low",
        )

        await complete_json(
            "Score this.", config=cfg, max_tokens=512, schema_type="keywords"
        )

        body = json.loads(route.calls.last.request.content)
        assert "thinking" not in body
        assert "output_config" not in body


class TestOllamaTransport:
    """complete() against a fake Ollama daemon over real HTTP.

    litellm's ollama_chat path issues TWO requests: a capability probe to
    ``{default_host}/api/show`` (always localhost:11434), then the real
    completion to ``{configured_api_base}/api/chat``. Both are mocked.
    """

    @respx.mock
    async def test_complete_happy_path(self):
        """Ollama returns content via /api/chat and complete() surfaces it."""
        # Capability probe litellm fires before the completion (localhost host).
        respx.post("http://localhost:11434/api/show").mock(
            return_value=httpx.Response(200, json=_ollama_show_response())
        )
        chat_route = respx.post("http://ollama.test:11434/api/chat").mock(
            return_value=httpx.Response(
                200, json=_ollama_chat_response("ollama says hi")
            )
        )

        cfg = LLMConfig(
            provider="ollama",
            model="llama3",
            api_key="",
            api_base="http://ollama.test:11434",
        )
        out = await complete("Hello", config=cfg)

        assert out == "ollama says hi"
        assert chat_route.called
        # The completion must target the user-configured host's /api/chat,
        # not the localhost default used only for the capability probe.
        assert str(chat_route.calls.last.request.url) == (
            "http://ollama.test:11434/api/chat"
        )

    @respx.mock
    async def test_complete_json_over_the_wire(self):
        """complete_json works against Ollama's /api/chat wire format."""
        respx.post("http://localhost:11434/api/show").mock(
            return_value=httpx.Response(200, json=_ollama_show_response())
        )
        body = '{"required_skills": ["Go"], "keywords": ["k8s"]}'
        chat_route = respx.post("http://ollama.test:11434/api/chat").mock(
            return_value=httpx.Response(200, json=_ollama_chat_response(body))
        )

        cfg = LLMConfig(
            provider="ollama",
            model="llama3",
            api_key="",
            api_base="http://ollama.test:11434",
        )
        out = await complete_json("Extract", config=cfg, schema_type="keywords")

        assert out == {"required_skills": ["Go"], "keywords": ["k8s"]}
        assert chat_route.called

    @respx.mock
    async def test_a_thinking_model_is_asked_not_to_think(self):
        """Ollama thinks by default when ``think`` is left out (qwen3.x,
        gemma4), and the thinking uses up the answer's output budget."""
        respx.post("http://localhost:11434/api/show").mock(
            return_value=httpx.Response(200, json=_ollama_show_response())
        )
        chat_route = respx.post("http://ollama.test:11434/api/chat").mock(
            return_value=httpx.Response(
                200, json=_ollama_chat_response('{"keywords": ["Go"]}')
            )
        )

        cfg = LLMConfig(
            provider="ollama",
            model="qwen3.6:27b",
            api_key="",
            api_base="http://ollama.test:11434",
        )
        await complete_json("Extract", config=cfg, schema_type="keywords")

        sent = json.loads(chat_route.calls.last.request.content)
        assert sent["think"] is False

    @pytest.mark.parametrize(
        "model",
        [
            "anthropic/claude-haiku-4.5",
            "openai/gpt-oss:20b",
            "claude-haiku-4.5:cloud",
            "opus-next",
        ],
    )
    @respx.mock
    async def test_any_model_id_goes_to_the_ollama_server_whole(self, model: str):
        """An id whose namespace is also a LiteLLM provider name (Ollama's
        cloud models, community uploads) still goes to the Ollama server."""
        respx.post("http://localhost:11434/api/show").mock(
            return_value=httpx.Response(200, json=_ollama_show_response())
        )
        chat_route = respx.post("http://ollama.test:11434/api/chat").mock(
            return_value=httpx.Response(200, json=_ollama_chat_response("hi"))
        )

        cfg = LLMConfig(
            provider="ollama",
            model=model,
            api_key="",
            api_base="http://ollama.test:11434",
        )

        assert await complete("Hello", config=cfg) == "hi"
        assert json.loads(chat_route.calls.last.request.content)["model"] == model

    @respx.mock
    async def test_a_model_that_refuses_think_is_asked_again_without_it(self):
        """The refusal has to arrive as the error class the retry catches."""
        respx.post("http://localhost:11434/api/show").mock(
            return_value=httpx.Response(200, json=_ollama_show_response())
        )

        def ollama(request: httpx.Request) -> httpx.Response:
            if "think" in json.loads(request.content):
                return httpx.Response(
                    400, json={"error": '"opus-next" does not support thinking'}
                )
            return httpx.Response(200, json=_ollama_chat_response("hi"))

        chat_route = respx.post("http://ollama.test:11434/api/chat").mock(
            side_effect=ollama
        )
        cfg = LLMConfig(
            provider="ollama",
            model="opus-next",
            api_key="",
            api_base="http://ollama.test:11434",
        )

        assert await complete("Hello", config=cfg) == "hi"

        sent = [json.loads(call.request.content) for call in chat_route.calls]
        assert ["think" in body for body in sent] == [True, False]


# ---------------------------------------------------------------------------
# check_llm_health — TRUE respx HTTP (calls litellm.acompletion directly)
# ---------------------------------------------------------------------------


class TestOllamaOutputLimitLookup:
    """LiteLLM asks Ollama itself (``/api/show``) about a model it does not list.

    It asks ``localhost:11434`` unless it is told where the server is. With
    Ollama on another host (Docker's ``host.docker.internal``, a machine on
    the network) the lookup found nothing, and every JSON call was capped at
    the 4096-token fallback while the same model on localhost got its full
    output budget.
    """

    @respx.mock
    def test_the_configured_server_is_asked_for_the_model_limit(self):
        from app.llm import get_model_name, get_safe_max_tokens

        localhost = respx.post("http://localhost:11434/api/show").mock(
            side_effect=httpx.ConnectError("connection refused")
        )
        configured = respx.post("http://ollama.test:11434/api/show").mock(
            return_value=httpx.Response(
                200,
                json={
                    "template": "",
                    "model_info": {"qwen3.context_length": 40960},
                },
            )
        )
        cfg = LLMConfig(
            provider="ollama",
            model="qwen3:8b",
            api_key="",
            api_base="http://ollama.test:11434/",
        )

        limit = get_safe_max_tokens(get_model_name(cfg), 8192, config=cfg)

        assert limit == 8192
        assert configured.called
        assert not localhost.called
        assert configured.calls.last.request.read() == b'{"name":"qwen3:8b"}'

    @respx.mock
    def test_an_ollama_key_goes_with_the_lookup(self):
        """Ollama's hosted service answers /api/show only to a signed request."""
        from app.llm import get_model_name, get_safe_max_tokens

        configured = respx.post("https://ollama.test/api/show").mock(
            return_value=httpx.Response(
                200, json={"model_info": {"x.context_length": 40960}}
            )
        )
        cfg = LLMConfig(
            provider="ollama",
            model="qwen3:8b",
            api_key="ollama-key",
            api_base="https://ollama.test",
        )

        get_safe_max_tokens(get_model_name(cfg), 8192, config=cfg)

        assert (
            configured.calls.last.request.headers["authorization"]
            == "Bearer ollama-key"
        )

    @respx.mock
    def test_an_unreachable_server_still_gets_the_fallback(self):
        from app.llm import get_model_name, get_safe_max_tokens

        # Its own host: LiteLLM remembers an answer per model and server.
        respx.post("http://ollama-down.test:11434/api/show").mock(
            side_effect=httpx.ConnectError("connection refused")
        )
        cfg = LLMConfig(
            provider="ollama",
            model="qwen3:8b",
            api_key="",
            api_base="http://ollama-down.test:11434",
        )

        assert get_safe_max_tokens(get_model_name(cfg), 8192, config=cfg) == 4096


class TestLocalModelTimeoutOnTheWire:
    """The longer local budget has to reach the HTTP client, not stop at a kwarg.

    Each provider path in LiteLLM builds its own client. These read the timeout
    httpx was actually given for the request to the user's server.
    """

    @respx.mock
    async def test_ollama_request_waits_the_local_timeout(self):
        respx.post("http://localhost:11434/api/show").mock(
            return_value=httpx.Response(200, json=_ollama_show_response())
        )
        chat_route = respx.post("http://ollama.test:11434/api/chat").mock(
            return_value=httpx.Response(200, json=_ollama_chat_response("hi"))
        )
        cfg = LLMConfig(
            provider="ollama",
            model="llama3",
            api_key="",
            api_base="http://ollama.test:11434",
        )

        await complete("Hello", config=cfg)

        assert chat_route.calls.last.request.extensions["timeout"]["read"] == 300

    @respx.mock
    async def test_compatible_server_request_waits_the_local_timeout(self):
        route = respx.post("http://local-llm.test/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_openai_chat_completion("hi"))
        )
        cfg = LLMConfig(
            provider="openai_compatible",
            model="llama-3.1-8b",
            api_key="",
            api_base="http://local-llm.test/v1",
        )

        await complete("Hello", config=cfg)

        assert route.calls.last.request.extensions["timeout"]["read"] == 300


class TestCheckHealthTransport:
    """check_llm_health over real HTTP (bypasses the Router, hits litellm)."""

    @respx.mock
    async def test_health_success(self):
        """A 200 with content marks the provider healthy."""
        route = respx.post("http://local-llm.test/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_openai_chat_completion("pong"))
        )

        cfg = LLMConfig(
            provider="openai_compatible",
            model="llama-3.1-8b",
            api_key="",
            api_base="http://local-llm.test/v1",
        )
        res = await check_llm_health(config=cfg)

        assert res["healthy"] is True
        assert res["provider"] == "openai_compatible"
        assert route.called

    @pytest.mark.parametrize(
        "cfg",
        [
            LLMConfig(
                provider="openai_compatible",
                model="llama-3.1-8b",
                api_key="",
                api_base="http://local-llm.test/v1",
            ),
            LLMConfig(
                provider="openai",
                model="gpt-4o-mini",
                api_key="sk-test",
                api_base="http://local-llm.test/v1",
            ),
        ],
        ids=["openai_compatible", "openai_with_base_url"],
    )
    @respx.mock
    async def test_a_server_that_does_not_answer_is_tried_once(self, cfg: LLMConfig):
        """The check is one request with a 30s limit. The OpenAI client retries
        a timeout twice on its own, which made "Test connection" and every
        /status load wait three times as long for a server that is busy or
        still loading its model."""
        route = respx.post("http://local-llm.test/v1/chat/completions").mock(
            side_effect=httpx.ReadTimeout("timed out")
        )

        result = await check_llm_health(cfg)

        assert result["healthy"] is False
        assert route.call_count == 1

    @respx.mock
    async def test_health_empty_content_is_unhealthy(self):
        """A 200 with empty content is reported unhealthy (error_code set)."""
        respx.post("http://local-llm.test/v1/chat/completions").mock(
            return_value=httpx.Response(200, json=_openai_chat_completion(""))
        )

        cfg = LLMConfig(
            provider="openai_compatible",
            model="llama-3.1-8b",
            api_key="",
            api_base="http://local-llm.test/v1",
        )
        res = await check_llm_health(config=cfg)

        assert res["healthy"] is False
        assert res["error_code"] == "empty_content"

    @respx.mock
    async def test_health_failure_scrubs_api_key_from_error_detail(self):
        """A 401 yields healthy=False, an error_code, and a key-scrubbed detail.

        The fake provider echoes the configured ``sk-`` key in its error body
        (as the real OpenAI API does). With ``include_details=True`` the
        upstream message is surfaced as ``error_detail`` — but every ``sk-``
        token MUST be redacted so a Settings-page viewer can't read the key
        back out.
        """
        leaking_key = "sk-abcd1234efgh5678ijkl9012"
        respx.post("http://api.openai.test/v1/chat/completions").mock(
            return_value=httpx.Response(
                401,
                json={
                    "error": {
                        "message": (
                            f"Incorrect API key provided: {leaking_key}. "
                            "You can find your API key at ..."
                        ),
                        "type": "invalid_request_error",
                        "code": "invalid_api_key",
                    }
                },
            )
        )

        cfg = LLMConfig(
            provider="openai",
            model="gpt-4",
            api_key=leaking_key,
            api_base="http://api.openai.test/v1",
        )
        res = await check_llm_health(config=cfg, include_details=True)

        assert res["healthy"] is False
        # A provider auth failure (401) falls through to the generic failure
        # code — assert the specific value, not just "truthy", so a silent
        # rename of the code is caught.
        assert res["error_code"] == "health_check_failed"
        # The raw key must never reach the client, even partially.
        detail = res.get("error_detail") or ""
        assert leaking_key not in detail
        assert "sk-abcd1234" not in detail
        assert "<redacted>" in detail


class TestAzureFoundryTransport:
    """Wire-level coverage for the azure_foundry provider (T-05).

    The Azure tests added with the provider were pure string-mapping assertions
    -- they asserted the code does what the code does. Both B-03 (the
    ``gpt5_series/`` prefix silently degrading every capability lookup) and H-03
    (api_version and api_base derived from disagreeing predicates, producing a
    doubled ``/openai/v1/openai/v1/`` path) survived them. These assert the URL
    litellm actually puts on the wire.
    """

    @respx.mock
    async def test_foundry_openai_endpoint_hits_single_v1_path(self):
        """The service root + api_version=v1 must not double the /openai/v1 segment."""
        route = respx.post(
            "https://example.services.ai.azure.com/openai/v1/chat/completions"
        ).mock(
            return_value=httpx.Response(
                200, json=_openai_chat_completion("azure says hi", model="gpt-5-mini")
            )
        )

        cfg = LLMConfig(
            provider="azure_foundry",
            model="gpt-5-mini",
            api_key="azure-key",
            api_base="https://example.services.ai.azure.com/openai/v1/responses",
        )
        out = await complete("Hello", config=cfg)

        assert out == "azure says hi"
        assert route.called
        url = str(route.calls.last.request.url)
        # H-03: exactly one /openai/v1 segment.
        assert url.count("/openai/v1") == 1, url

    @pytest.mark.parametrize(
        ("max_tokens", "thinks"),
        [
            # A medium effort is a 2048-token thinking budget, and Anthropic
            # refuses a call whose max_tokens is not above it.
            (1500, False),
            (4096, True),
        ],
    )
    @respx.mock
    async def test_claude_on_foundry_follows_anthropic_thinking_rules(
        self, max_tokens: int, thinks: bool
    ):
        """Foundry serves Claude over Anthropic's own API, so the same two rules
        hold as for the Anthropic provider: no thinking a call can't hold, and
        no temperature beside thinking."""
        route = respx.post(
            "https://example.services.ai.azure.com/anthropic/v1/messages"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "msg_1",
                    "type": "message",
                    "role": "assistant",
                    "model": "claude-sonnet-4-5",
                    "content": [{"type": "text", "text": "hello"}],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 3, "output_tokens": 2},
                },
            )
        )
        cfg = LLMConfig(
            provider="azure_foundry",
            model="claude-sonnet-4-5",
            api_key="azure-key",
            api_base="https://example.services.ai.azure.com/anthropic",
            reasoning_effort="medium",
        )

        out = await complete(
            "Say hello", config=cfg, max_tokens=max_tokens, temperature=0.2
        )

        assert out == "hello"
        body = json.loads(route.calls.last.request.content)
        assert ("thinking" in body) is thinks
        # Thinking and a temperature never go out together.
        assert ("temperature" in body) is not thinks

    async def test_model_name_stays_in_the_litellm_registry(self):
        """B-03: the routed model string must resolve capabilities correctly.

        With the old ``azure/gpt5_series/`` prefix this fell out of
        ``litellm.get_model_info``, silently clamping max_tokens to the 4096
        default and disabling JSON mode -- so long resumes came back truncated.
        """
        from app.llm import _supports_json_mode, get_model_name, get_safe_max_tokens

        cfg = LLMConfig(
            provider="azure_foundry",
            model="gpt-5-mini",
            api_key="azure-key",
            api_base="https://example.services.ai.azure.com/openai/v1/responses",
        )
        model_name = get_model_name(cfg)

        assert model_name == "azure/gpt-5-mini"
        assert "gpt5_series" not in model_name
        assert _supports_json_mode(model_name) is True
        assert get_safe_max_tokens(model_name) > 4096

    async def test_api_version_is_not_leaked_to_other_providers(self):
        """M-01: an explicit api_version must not escape the azure_foundry branch."""
        from app.llm import _azure_foundry_api_version

        leaked = LLMConfig(
            provider="ollama",
            model="gemma3:4b",
            api_key="",
            api_base="http://localhost:11434",
            api_version="2024-10-21",
        )
        assert _azure_foundry_api_version(leaked) is None

    async def test_plain_azure_openai_host_gets_no_v1_api_version(self):
        """H-03: a non-Foundry Azure host must not claim api_version=v1.

        _normalize_api_base leaves this URL untouched (the host check fails), so
        reporting v1 would make litellm build /openai/v1/openai/v1/ and 404.
        """
        from app.llm import _azure_foundry_api_version, _normalize_api_base

        cfg = LLMConfig(
            provider="azure_foundry",
            model="gpt-4o",
            api_key="azure-key",
            api_base="https://my-resource.openai.azure.com/openai/v1",
        )
        assert _azure_foundry_api_version(cfg) is None
        assert (
            _normalize_api_base(cfg.provider, cfg.api_base, cfg.model)
            == "https://my-resource.openai.azure.com/openai/v1"
        )

    async def test_malformed_port_does_not_raise(self):
        """`urlsplit().port` raises for a non-numeric or out-of-range port.

        _normalize_api_base runs inside _build_router and check_llm_health, so
        an unhandled raise here crashes before any LLM error handling. A bad
        endpoint must fail as a provider connection error instead.
        """
        from app.llm import _normalize_api_base

        for bad in (
            "https://example.services.ai.azure.com:99999/openai/v1",
            "https://example.services.ai.azure.com:abc/openai/v1",
        ):
            out = _normalize_api_base("azure_foundry", bad, "gpt-5-mini")
            # Rebuilt from the parsed hostname with the bad port dropped. It
            # must NOT return the raw input: that path preserved userinfo and
            # reintroduced the credential leak this rebuild exists to prevent.
            assert out == "https://example.services.ai.azure.com"

    async def test_malformed_port_does_not_leak_credentials(self):
        """The malformed-port fallback must still strip userinfo."""
        from app.llm import _normalize_api_base

        out = _normalize_api_base(
            "azure_foundry",
            "https://user:secret@example.services.ai.azure.com:99999/openai/v1",
            "gpt-5-mini",
        )
        assert "secret" not in (out or "")
        assert out == "https://example.services.ai.azure.com"

    async def test_explicit_port_is_preserved(self):
        from app.llm import _normalize_api_base

        out = _normalize_api_base(
            "azure_foundry",
            "https://example.services.ai.azure.com:8443/openai/v1/responses",
            "gpt-5-mini",
        )
        assert out == "https://example.services.ai.azure.com:8443"

    async def test_userinfo_is_stripped_from_normalized_base(self):
        """L-02: credentials pasted into the URL must not be carried forward."""
        from app.llm import _normalize_api_base

        out = _normalize_api_base(
            "azure_foundry",
            "https://user:secret@example.services.ai.azure.com/openai/v1/responses",
            "gpt-5-mini",
        )
        assert out == "https://example.services.ai.azure.com"
        assert "secret" not in (out or "")
