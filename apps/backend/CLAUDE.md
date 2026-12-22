# CLAUDE.md - Backend (`apps/backend`)

> FastAPI backend for Resume Matcher. This file goes **deeper on the backend**.
> For project-wide context see the root [`.claude/CLAUDE.md`](../../.claude/CLAUDE.md) and [`docs/agent/README.md`](../../docs/agent/README.md).

Stack: FastAPI 0.162 · Python **3.14+** · Pydantic v2 / pydantic-settings · SQLAlchemy 2 (async) + SQLite (`aiosqlite`) · LiteLLM (multi-provider AI) · markitdown (DOCX/PDF→Markdown) · Playwright/Chromium (PDF). Managed with **uv** (`pyproject.toml`, version `1.4.0`).

---

## Architecture / Module Map

| Module | Responsibility | Key files |
|--------|----------------|-----------|
| Entry / wiring | App, lifespan, CORS, router mounting (all under `/api/v1`) | `app/main.py` |
| Settings | Env vars via `pydantic-settings`; `settings` singleton; API keys read from the encrypted `api_keys` table of the selected database (SQLite or PostgreSQL) | `app/config.py` |
| Crypto | Fernet encrypt/decrypt for API keys at rest (`data/.secret_key`, `chmod 600`, gitignored) | `app/crypto.py` |
| Config store | `config.json` I/O with the encrypted keys injected (`load_config_file`, `save_config_file`) and the key-store functions; split from `config.py` so settings never import the database | `app/config_store.py` |
| Config cache | Shared, TTL-cached (5 min) read of `data/config.json`; `get_content_language()` | `app/config_cache.py` |
| Database | Async SQLAlchemy facade (SQLite default, PostgreSQL via `DATABASE_URL`); tables `resumes`/`jobs`/`improvements`/`applications`/`api_keys`; returns plain dicts; global `db` is a proxy for the current `Database` (`set_database()` swaps it for every importer) | `app/database.py`, `app/models.py`, `app/db_engine.py`, `app/db_url.py` · [postgres-backend.md](../../docs/agent/features/postgres-backend.md) |
| Tracker | Kanban application-tracker endpoints | `app/routers/applications.py`, `app/schemas/applications.py` |
| LLM | LiteLLM wrapper: Router, retries, JSON extraction, timeouts, provider quirks | `app/llm.py` |
| PDF | Headless Chromium render of frontend `/print/*` pages; lazy browser init | `app/pdf.py` |
| Routers | HTTP endpoints (see below) | `app/routers/*.py` |
| Services | Business logic (parse, improve/diff, refine, cover-letter) | `app/services/*.py` |
| Prompts | All LLM prompt templates + placeholder validation | `app/prompts/*.py` |
| Schemas | Pydantic request/response + `ResumeData` models | `app/schemas/*.py` |
| MCP server | stdio MCP tools; the agent is the LLM, no LLM calls here | `app/mcp_server/*.py` · [mcp-server.md](../../docs/agent/features/mcp-server.md) |
| ATS parse-check | Deterministic parseability checks + round trip (no LLM) | `app/services/ats_parse/`, `app/routers/ats.py` · [ats-parse-check.md](../../docs/agent/features/ats-parse-check.md) |

`data/` holds `resume_matcher.db` (SQLite; primary store), `config.json` (non-secret config), `.secret_key` (Fernet secret for encrypted API keys), an `uploads/` dir, and possibly a legacy `database.json` (TinyDB — imported into SQLite on first startup, then renamed `database.json.migrated`). `.gitignore` ignores `*.db*`, `data/*.json`, and `data/.secret_key` (DB + config + secret never get committed), but **`uploads/` is NOT git-ignored** — don't commit user uploads. `db.reset_database()` truncates the document tables + `applications` (preserving `api_keys`) and wipes `uploads/`.

### Routers (all prefixed `/api/v1`)
- `health.py` — `GET /health` (liveness, no LLM call), `GET /status` (LLM health + DB stats).
- `config.py` — `/config/llm-api-key` (GET/PUT), `/config/llm-test` (POST live health check), `/config/features`, `/config/language`, `/config/prompts`, `/config/feature-prompts`, `/config/api-keys` (per-provider CRUD), `/config/reset` (POST; confirmation token `{"confirm": "RESET_ALL_DATA"}` in the JSON **body**, not a query param).
- `resumes.py` — the biggest router: `/resumes/upload`, `GET /resumes`, `/resumes/list`, `/resumes/improve` + `/improve/preview` + `/improve/confirm`, `PATCH /resumes/{id}`, `/{id}/pdf`, `/{id}/retry-processing`, cover-letter/outreach/title PATCH + on-demand generate, `/{id}/job-description`, `/{id}/cover-letter/pdf`, `/{id}/photo` (GET/PUT/DELETE: the optional photo for photo CVs, `services/resume_photo.py`; its own resource, never in resume JSON).
- `jobs.py` — `/jobs/upload` (batch JD text → job_ids), `GET /jobs/{id}`.
- `applications.py` — tracker card CRUD (`/applications`, `/applications/{id}`, `/bulk`, `/bulk-delete`) on the plain router, plus `POST /applications/{id}/follow-up` on `ai_router` (`AIOperationRoute`: 504 on timeout, 422 on oversized input). It drafts a follow-up email from the card's job, resume, company, role and days since applying, and saves nothing.
- `ats.py` — `POST /ats/parse-check` (upload), `POST /resumes/{id}/parse-check` (own render + round trip).
- `enrichment.py` — `/enrichment/analyze/{id}`, `/enhance`, `/apply/{id}`, `/regenerate`, `/apply-regenerated/{id}`.
- `writing.py` — `POST /writing/check` (code-rule writing score, no LLM), `POST /writing/improve` (critique-and-rewrite on unsaved Builder data; saves nothing). `resumes.py` also has `GET /resumes/improve/progress/{id}` (SSE stages of a run started with that `progress_id`) and `POST /resumes/improve/apply-keywords` (forces chosen job keywords into a preview; returns a new preview).

### Services
- `parser.py` — `parse_document` (markitdown bytes→Markdown), `parse_resume_to_json` (LLM→`ResumeData`), `restore_dates_from_markdown` (re-inserts months the LLM drops).
- `improver.py` (largest) — keyword extraction (`_validate_keyword_result` requires the lists tailoring reads; `experience_requirements` and `education_requirements`, which tailoring never reads, are tidied to a list instead of failing the run when a model returns null or a string), **diff-based** improvement (`generate_resume_diffs` → `apply_diffs` with path allow/block-lists → `verify_diff_result`), skill-target planning (`generate_skill_target_plan`/`verify_skill_target_plan`), legacy full-output `improve_resume`, `calculate_resume_diff`. Sanitizes prompt-injection patterns in user input. Both tailoring pipelines pass `apply_diffs` the job skills the resume names nowhere (`jd_skills_missing_from_resume`, judged on the whole resume): a `replace` or `append` whose text names one is rejected and the original row stays, so such a skill can reach the skills list (`add_skill`) but never the summary or a bullet. The keyword pass and the writing loop write after that step, so both pipelines keep the text `apply_diffs` left and, once the resume is finalized, put back any summary, education description or bullet that newly names such a skill (`restore_unsupported_skill_claims`, called from `tailoring._drop_later_skill_claims`). Entries are paired with their trusted version the way `finalize_ai_resume` pairs them (`resume_preservation.pair_with_source`: by id, else identity fields, never by position), and a restored row takes its `descriptionStyles` entry back too. There a skill the grounding master names is not a claim: writing those back in is what the keyword pass is for. A resume with no structured data takes the full-output path, which has no `apply_diffs`: there the later passes are held to what `improve_resume` first wrote, the missing skills are judged against the resume's text, and a claim that first draft itself made has no source row to go back to, so the bullet (or, in running text, the sentence) that makes it is left out and a warning says so (`remove_skill_claims`, from `tailoring._full_output_skill_claims`). Both checks read the summary, every entry description, and custom sections (their text and their items' descriptions). Keyword forcing calls `apply_diffs` without the list (the user chose those keywords). The preview flow plans skill targets (`generate_skill_target_plan`), so its diffs can use `add_skill`; the queue pipeline makes no planning call, so there a job skill reaches the skills list only through an `append` or `reorder` on `additional.technicalSkills`, which the refiner's alignment check then bounds to skills the master or the job names.
- `refiner.py` — multi-pass polish: keyword injection (LLM), AI-phrase removal (local, via `refinement.py` blacklist), master-alignment validation. Driven by `RefinementConfig`.
- `writing_quality.py` (code rules, score, `fact_violations` rewrite check), `writing_loop.py` (critic + one rewrite of hard findings, run after `refine_resume` in every tailoring; Light nudge only critiques), `keyword_forcing.py` (apply-keywords placement + verification), `progress.py` (stage registry behind the SSE endpoint).
- `text_match.py` — `keyword_in_text` (whole-term match; CJK-aware, since CJK text has no spaces) and `normalize_skill_key`. The one matcher for ATS scoring, tailoring, refinement and writing checks; don't add a local `\b`/`(?<!\w)` copy.
- `cover_letter.py` — `generate_cover_letter`, `generate_outreach_message`, `generate_resume_title`; resolves custom-vs-default feature prompts at runtime.
- `change_review.py` — `keep_changes`: puts back the preview changes the user undid in the tailor review dialog (confirm's `rejected_changes`), matched by content against the diff, and refuses (422) anything it can't undo alone or a result whose diff isn't exactly the kept changes.
- `tailoring.py` — the tailoring pipeline: the preview flow (`improve_preview_flow`), the queue worker's `execute_tailoring_pipeline`, and the steps both share (job-keyword caching, ATS scoring, auxiliary messages, confirm-payload validation). The routers and MCP tools import from here; it imports no router.
- `safety_nets.py` — the post-AI safety nets (below), pinned by `tests/unit/test_safety_nets.py`.

---

## Request / Data Flow (improve = core pipeline)

`POST /resumes/improve/preview` is the canonical path:
1. Load resume + job from `db`; resolve content language (`config_cache`) and `prompt_id`.
2. `extract_job_keywords(jd)` (LLM, cached on the job by content hash).
3. If structured `processed_data` exists → **diff mode**: skill-target plan → `generate_resume_diffs` → `apply_diffs` → `verify_diff_result`. Else → fallback `improve_resume` (full-output).
4. **Local safety nets** (always run, defense-in-depth; `services/safety_nets.py`): `preserve_personal_info`, `restore_original_dates`, `restore_dates_from_markdown`, `preserve_original_skills`, `protect_custom_sections`.
5. `refine_resume` (keyword injection + AI-phrase scrub + alignment check).
6. Persist a `preview_hash` on the job. `/improve/confirm` re-validates that hash (and that `personalInfo` is unchanged) before persisting the tailored resume + an `improvements` record.

Routers call services (the pipeline is `services/tailoring.py`); services call `app/llm.py`; persistence goes through the `db` proxy. The whole preview is wrapped in an `asyncio.wait_for` for the operation budget (240s; 300s for a model on the user's own server, see Timeouts below).

---

## Prompt Management (read this before touching prompts)

Prompts are **plain Python string constants** — no Jinja, no external prompt files at runtime (`data/prompts.json` is *not* loaded by the app code paths reviewed). Layout:

| File | Holds |
|------|-------|
| `app/prompts/templates.py` | Resume parse, keyword extraction, the 4 improve variants, diff prompt, skill-target plan, cover-letter / outreach / follow-up email / title, `RESUME_SCHEMA_EXAMPLE`, `CRITICAL_TRUTHFULNESS_RULES`, `LANGUAGE_NAMES` + `get_language_name()` |
| `app/prompts/enrichment.py` | `ANALYZE_RESUME_PROMPT`, `ENHANCE_DESCRIPTION_PROMPT`, `REGENERATE_ITEM_PROMPT`, `REGENERATE_SKILLS_PROMPT` |
| `app/prompts/refinement.py` | `KEYWORD_INJECTION_PROMPT`, `AI_PHRASE_BLACKLIST`, `AI_PHRASE_REPLACEMENTS` |
| `app/prompts/writing.py` | `WRITING_RUBRIC` (copied verbatim into the resume-matcher SKILL.md; a test keeps them equal), `WRITING_CRITIQUE_PROMPT`, `WRITING_REWRITE_PROMPT`, `KEYWORD_PLACEMENT_PROMPT`, `FORCED_KEYWORDS_PREP_NOTE` |
| `app/prompts/__init__.py` | Re-exports template constants; placeholder validation |

**Loading / parameterization:** services `from app.prompts import ...` then call `PROMPT.format(**vars)`. So `{placeholder}` = a real format key, and any *literal* `{}` (e.g. JSON examples) **must be doubled `{{ }}`** — see `EXTRACT_KEYWORDS_PROMPT`, `DIFF_IMPROVE_PROMPT`, the enrichment prompts. `PARSE_RESUME_PROMPT` is the exception: it embeds the schema via `{schema}` so it does *not* double-brace.

**Improve prompt selection:** `IMPROVE_RESUME_PROMPTS` = `{nudge, keywords, full, heavy}` (`heavy` = Heavy rewrite: full CAR rewrites, new summary, bullet reorder via a deferred `reorder` diff on a description path); `IMPROVE_PROMPT_OPTIONS` is the UI list; `DEFAULT_IMPROVE_PROMPT_ID = "keywords"`. The active id comes from `config.json` `default_prompt_id` (validated against option ids) or the request's `prompt_id`. `CRITICAL_TRUTHFULNESS_RULES[id]` is injected into each improve prompt via `{critical_truthfulness_rules}`.

**Follow-up email (`FOLLOW_UP_EMAIL_PROMPT`):** inputs are `{application_context}` (Company, Role, and `Applied: N days ago` when the applied date is known), `{job_description}`, `{resume_data}` and `{output_language}`. It asks for a `Subject:` line and a 60-120 word body that restates interest, gives one evidence-backed match (with a real result when the resume has one), asks politely about the timeline, and signs off with the candidate's name. It greets a hiring contact only when the job description names one, and must not invent contacts, conversations, interviews, dates or metrics. Not user-editable. `services/cover_letter.py::generate_follow_up_email` builds it; the draft is returned to the tracker modal for the user to edit and copy, never saved.

**Cover letter default (`COVER_LETTER_PROMPT`):** under one page, 200-300 words in 3-4 paragraphs: an opening hook tied to one detail of the job description, two or three evidence-backed matches from the resume (in the job's terminology), a company-fit paragraph grounded only in what the job description states, and a specific call to action. Tone and US/UK/AU/NZ conventions are inferred from the inputs; a named greeting only when the inputs name someone ("Dear Hiring Manager" otherwise). It must not invent experience, metrics, motivations or company facts. Agent mode follows the same shape (the resume-matcher SKILL.md "Cover letter" row; a test keeps the word range in sync). Adapted from the jezweb resume-cover-letter skill.

**Custom feature prompts (user-editable):** cover-letter & outreach prompts can be overridden in `config.json` (`cover_letter_prompt`, `outreach_message_prompt`). On save (`PUT /config/feature-prompts`) they are validated by `validate_prompt_placeholders()` to contain all of `REQUIRED_FEATURE_PROMPT_PLACEHOLDERS` = `{job_description}`, `{resume_data}`, `{output_language}`; missing → HTTP 422. Empty string = "use default". At runtime `cover_letter.py::_resolve_feature_prompt` picks custom-or-default and falls back to the built-in default (with a warning) if a custom prompt fails `.format()`.

**Language:** every generative prompt takes `{output_language}` (full name from `get_language_name(code)`), so all output is produced in the configured content language (`en`/`es`/`zh`/`ja`/`pt`).

---

## LLM Integration (`app/llm.py`)

- **Provider abstraction:** LiteLLM. Providers: `openai`, `openai_compatible` (llama.cpp/vLLM/LM Studio), `anthropic`, `openrouter`, `gemini`, `deepseek`, `groq`, `ollama`. `get_model_name()` maps provider→LiteLLM prefix; `_normalize_api_base()` fixes `/v1/v1` duplication per provider. OpenRouter publishes models itself (`openrouter/auto`, `openrouter/free`): such an id gets the prefix like any other (`openrouter/openrouter/auto`), because LiteLLM removes one `openrouter/` segment; only `openrouter/<publisher>/<model>` counts as already prefixed.
- **Router:** a cached `litellm.Router` (`get_router`) rebuilt only when a config fingerprint changes. `num_retries=3` with a `RetryPolicy` (auth/bad-request/content-policy = 0 retries; timeout/500 = 2; rate-limit = 3). Cooldowns disabled (single deployment). **Transport retries live in the Router; do not re-retry them in callers.**
- **`complete()` / `complete_json()`:** `complete_json` adds app-level *content-quality* retries (malformed JSON, truncation) with temperature escalation and a JSON-mode→prompt-only fallback. JSON is parsed by the brace-balancing `_extract_json`; `_appears_truncated` is `schema_type`-aware (`resume`/`enrichment`/`diff`/`keywords`).
- **Capabilities via registry, not hardcoded:** `_supports_json_mode`, `_supports_temperature`, `get_safe_max_tokens` query `litellm.get_model_info` (with Ollama/local fallbacks). For an Ollama model LiteLLM doesn't list, that lookup is a request to Ollama's `/api/show`, which LiteLLM sends to `localhost:11434` unless given the server: `get_safe_max_tokens` passes the configured Base URL and key (`_ollama_server`), or Ollama on another host (Docker) is capped at the 4096 fallback. For an OpenRouter model LiteLLM doesn't list, `get_safe_max_tokens` reads the limit OpenRouter publishes (`_openrouter_output_limit`: one unauthenticated `GET <Base URL>/models` per Base URL per process, `top_provider.max_completion_tokens`); a failed fetch keeps the 4096 fallback and is retried after a minute. The list is read over HTTPS only: a Base URL without TLS (a local proxy) is not asked, OpenRouter's own address is (`_openrouter_api_base`). `get_safe_max_tokens` is synchronous and runs on the event loop, so that fetch is never made there: every step that asks for the limit awaits `warm_model_limits(config)` first (a worker thread; requests that arrive while it runs wait for the same fetch, so none starts a second one or goes on with the fallback), and a call that still finds no list on the loop keeps the fallback while a thread fetches it for the next. A new `get_safe_max_tokens` call site needs that await before it: `tests/unit/test_model_limits_are_warmed.py` fails without one. Routes that call no model (ATS parse-check) never wait for the list. Without it a model that reasons (nemotron-3-ultra) spent the whole 4096 on reasoning and never answered. `litellm.drop_params = True` lets unsupported params (e.g. `reasoning_effort`) be dropped silently.
- **Timeouts:** adaptive (`_calculate_timeout`): base 30s health / 120s completion / 180s JSON, scaled by token count and a provider factor (ollama 2x, openrouter 1.5x...), then capped at what is left of the operation's budget. The budget is `operation_timeout_seconds()`: `REQUEST_TIMEOUT_SECONDS` (240), or `LOCAL_LLM_TIMEOUT_SECONDS` (300) when that is longer and the model is on the user's own server (`_is_own_server`: Ollama, `openai_compatible`, OpenAI with a Base URL). A call to such a server gets the whole remaining budget, never the shorter adaptive allowance (`_call_timeout`). Read the budget through `operation_timeout_seconds()`, not `settings.request_timeout_seconds`; `GET /status` reports it as `request_timeout_seconds` and the web app waits that long.
- **A model's name is not trusted to say what it accepts:** names LiteLLM doesn't list (a preview model, a renamed deployment, a local id) get a temperature and JSON mode once the Router is built. `_route_acompletion` answers a 400 that names a parameter this module sent (`max_tokens`, `temperature`, the reasoning effort) by asking again without it, once per parameter (`_without_refused_parameter`). Ollama, the OpenAI-compatible provider and OpenAI with a Base URL send the model id whole (`_compatible_server_model_name`); native OpenAI prefixes `openai/` to a name LiteLLM cannot place. Don't add a rule that only works for names you recognise without that fallback behind it.
- **Health check is one request to the user's own server:** `check_llm_health` sends `num_retries=0` when `_is_own_server`. The OpenAI client (which serves compatible servers too) retries a timeout twice by itself, which tripled the 30s limit for "Test connection" and for every `/status` load while a local model was busy or loading. Hosted providers keep the client's own retries.
- **Reasoning models:** `<think>` tags stripped; `reasoning_content`/`thinking` used as content fallback. gpt-5 configs auto-migrate to `reasoning_effort="minimal"` once. Ollama with no effort set gets `reasoning_effort="none"` (LiteLLM sends `think: false`), because Ollama otherwise thinks by default and the thinking uses up the answer's output budget (`_reasoning_effort_kwarg`; gpt-oss excluded). Low/medium/high turn thinking back on. On Anthropic's API an effort is left out of a call whose `max_tokens` is not above the thinking budget it becomes (1024 and up; `_thinking_budget_floor`). `complete_json` lifts that floor for the retry after thinking used up the output (`thought_unasked`): a model that thought without being asked (Sonnet 5 and later, Haiku 5.5) takes an effort level with no budget, so low effort is what leaves a small call room to answer.
- **Retired OpenAI models:** `config.py` holds the one list (`_RETIRED_OPENAI_MODELS`: `gpt-5-nano` and its dated name, shut down 2026-12-11, to `gpt-6-luna`). `Settings` replaces a retired `LLM_MODEL` when it loads; `get_llm_config()` replaces a retired saved model and writes it back to `config.json`. Only for OpenAI itself (`successor_of_retired_model`): a Base URL elsewhere and other providers keep the name. Add a model here when OpenAI's deprecations page shuts down a name this app has shipped as a default.
- **Key resolution:** single source of truth is `resolve_api_key(stored, provider)`. `openai_compatible`/`ollama` deliberately **skip** the env-level `LLM_API_KEY` fallback so a paid key can't leak to a local server. Error text is scrubbed of key-like tokens (`_scrub_secrets`) before reaching clients, and every log record is too (see **Logs are redacted centrally** below).
- API keys are passed directly to LiteLLM calls (never via `os.environ`) to avoid async races.

---

## Essential Commands

```bash
cd apps/backend
uv sync                                              # install deps (creates .venv)
uv run uvicorn app.main:app --reload --port 8000     # dev server on :8000
uv run app                                           # console script (app.main:main, uses HOST/PORT/RELOAD)
uv run resume-matcher-mcp                            # MCP server over stdio (see features/mcp-server.md)
uv run ruff check                                    # lint backend
uv run ruff format <files>                           # format only the files you changed (not the whole backend)
uv run playwright install chromium                   # one-time, required for PDF endpoints
```
Config via `.env` (see `.env.example`). Interactive API docs at `/docs`.

---

## Non-Negotiable Backend Rules

1. **Type hints on every function** (params + return), incl. helpers.
2. **Log details server-side, return generic client messages.** Pattern:
   ```python
   except Exception as e:
       logger.error(f"Operation failed: {e}")
       raise HTTPException(status_code=500, detail="Operation failed. Please try again.")
   ```
3. **`copy.deepcopy()` for any mutable default / before mutating shared/cached data** (e.g. `config_cache.load_config` returns a deep copy; the resume safety-net helpers deepcopy before editing).
4. New endpoints mount under `/api/v1` via `app/routers/__init__.py`.
5. Schema/prompt changes must be reflected in the relevant `docs/agent/` doc.

---

## Key Gotchas

- **uv.lock is gitignored** (`.gitignore`), so dependency resolution isn't reproducible from VCS — rely on the exact pins in `pyproject.toml` / `requirements.txt`.
- **litellm ↔ python-dotenv trap:** litellm `<1.84.0` hard-pinned `python-dotenv==1.0.1`, which used to fight other pins. Resolved at the current pins (`litellm==1.104.2`, `python-dotenv==1.2.4`); do **not** downgrade litellm below 1.84 without re-checking dotenv.
- **LiteLLM loads on first use:** importing it costs about 1 s and 160 MB, and agent mode never calls a model. So nothing imports it at module level: inside `app/llm.py` call `_litellm()`, which imports and configures it once. `app.llm.litellm` still resolves (through a module `__getattr__`) for tests that patch it. `tests/unit/test_lazy_litellm.py` fails if the CLI, the server import, or an agent-mode `/status` loads it.
- **Logs are redacted centrally:** provider errors can echo the API key (OpenAI: `Incorrect API key provided: sk-proj-…`), and routes log exception text per rule 2. `app/__init__.py` calls `install_log_redaction()` (`app/redaction.py`), which runs `redact_credentials` over the message, traceback and stack of every log record in the process: server, CLI, MCP and scripts. So keep logging `e` as rule 2 shows; don't scrub at each call site. LiteLLM's own `SecretRedactionFilter` covers only some library loggers (`httpx`, `uvicorn`), not `app.*`. `CREDENTIAL_PATTERNS` in that module is the one list of key patterns; `llm._scrub_secrets` uses it too. Tests: `tests/unit/test_log_redaction.py`.
- **litellm model map is pinned to the bundled copy:** LiteLLM downloads its model registry from GitHub at import unless `LITELLM_LOCAL_MODEL_COST_MAP=True`; `app/__init__.py` defaults it to `True` (via `setdefault`, before any litellm import), so capability answers (`_supports_temperature`, JSON mode, max tokens) only change with a version bump. Set the env var to `False` to use the live registry. Don't import litellm from code that can run before `app` is imported. GPT-5 temperature follows LiteLLM's rule: non-default only when the effective effort (configured, else `default_reasoning_effort`) is `none` — see [`llm-integration.md`](../../docs/agent/llm-integration.md#temperature-support).
- **markitdown needs the `[pdf]` extra:** since 0.1.5 its PDF converter requires `pdfplumber` (+ Pillow, pypdfium2); with only `[docx]` PDF uploads fail with `MissingDependencyException`. Keep `pdfminer.six` pinned directly too — `parser.py` and `page_fit.py` import it.
- **Keys vs non-secret config:** API **keys** live ONLY in the encrypted `api_keys` table of the selected database (SQLite, or PostgreSQL when `DATABASE_URL` is set; per-provider, via `_PROVIDER_KEY_MAP`); `load_config_file()` (`app/config_store.py`) injects the decrypted keys into the returned dict and `save_config_file()` strips them, so secrets never round-trip to `config.json`. Non-secret provider/model/base/features stay in `config.json`. `PUT /config/llm-api-key` no longer writes any key; keys go through `PUT /config/api-keys`. `migrate_legacy_keys()` folds any legacy plaintext keys into the encrypted store (idempotent, non-clobbering). After any write to `config.json`, call `invalidate_config_cache()`.
- **Master resume invariant:** up to `MAX_MASTER_RESUMES` (5) resumes have `is_master=True`; `is_default_master` implies `is_master`. The partial unique index on `is_default_master` guarantees at most one default; application logic keeps exactly one whenever any master exists: a new master becomes the default when none exists, deleting the default promotes the earliest remaining master, and the baseline schema revision (`schema_migrations.py`) promotes the earliest master when none is default. `set_default_master_resume` (replaces `set_master_resume`) switches it. `create_resume_atomic_master` counts and inserts in one reserved write transaction (`BEGIN IMMEDIATE`, or the Postgres advisory lock) (raises `MasterResumeLimitError` at the limit) and, with `take_over_stuck_default=True`, hands the default to the new upload when the current default is stuck `failed`/`processing`; duplicates pass `False`.
- **Dates lose months:** LLMs drop month precision; `restore_dates_from_markdown` + `restore_original_dates` re-insert them. Preserve this when editing the parse/improve flow.
- **Schema changes are versioned:** `app/schema_migrations.py` records the schema version in a `schema_version` table and runs each newer revision once, in order, at first database use (API, MCP and CLI alike), serialized by SQLite `BEGIN IMMEDIATE` or a Postgres advisory lock. Revision 1 is the old idempotent startup logic; revision 2 deletes the `improvements` rows that earlier releases left behind when a tailored resume was deleted; revision 3 adds `resumes.photo`; revision 4 adds `resumes.processing_error` (why the last AI parse failed, a code from `services/processing_errors.py` that the web app explains); revision 5 adds a queued job's length options (`queue_items.max_bullets_per_entry`, `page_fit`, `max_pages`, all nullable: a job queued without them keeps every bullet); revision 6 adds `queue_items.bullet_selection`, what those options did to the finished job, shown on its queue row. Revision 7 adds `queue_items.user_details`, which of a queued job's role and company the user typed (`POST /jobs/queue` `user_details`); the worker keeps those as typed and lets tailoring correct the rest, and works it out by comparing the row with the posting whenever the column is null: a row queued before it existed, or a client that left `user_details` out of the request. An older release refuses to start on a newer database (`SchemaVersionError`). To change the schema, add the next revision and raise `SCHEMA_VERSION`; the module docstring has the rules for SQLite table rebuilds (foreign keys off *before* the transaction, a `VACUUM INTO` backup that `reset_database` must delete). Tests: `tests/unit/test_schema_migrations.py`.
- **Single-worker assumption:** caches and locks assume one uvicorn worker / cooperative async. Don't add cross-worker shared mutable state without revisiting `config_cache` and the master lock.
- **PDF needs the frontend running** (`FRONTEND_BASE_URL`, default `http://localhost:3000`) — Chromium renders `/print/*` pages. The shared browser launches on the first PDF request and closes after 5 minutes without one (`PDF_BROWSER_IDLE_SECONDS`, default 300); the next export relaunches it (about 0.4 s).
- **Improve/confirm requires a prior preview** — it validates `preview_hash`; arbitrary payloads are rejected (400).

---

## Documentation by Task

| Topic | Doc |
|-------|-----|
| Project orientation | [`docs/agent/README.md`](../../docs/agent/README.md) |
| Backend architecture / modules | [`backend-guide.md`](../../docs/agent/architecture/backend-guide.md) · [`backend-architecture.md`](../../docs/agent/architecture/backend-architecture.md) |
| LLM / multi-provider | [`llm-integration.md`](../../docs/agent/llm-integration.md) |
| Prompt pipeline (diff/retry design) | [`prompt-workflow-design.md`](../../docs/agent/architecture/prompt-workflow-design.md) |
| API contracts | [`apis/front-end-apis.md`](../../docs/agent/apis/front-end-apis.md) · [`apis/api-flow-maps.md`](../../docs/agent/apis/api-flow-maps.md) · [`apis/backend-requirements.md`](../../docs/agent/apis/backend-requirements.md) |
| Coding standards | [`coding-standards.md`](../../docs/agent/coding-standards.md) |
| Scope / principles | [`scope-and-principles.md`](../../docs/agent/scope-and-principles.md) · [`workflow.md`](../../docs/agent/workflow.md) |
| AI enrichment | [`features/enrichment.md`](../../docs/agent/features/enrichment.md) |
| JD matching | [`features/jd-match.md`](../../docs/agent/features/jd-match.md) |
| MCP server | [`features/mcp-server.md`](../../docs/agent/features/mcp-server.md) |
| ATS parse-check | [`features/ats-parse-check.md`](../../docs/agent/features/ats-parse-check.md) |
| PostgreSQL backend | [`features/postgres-backend.md`](../../docs/agent/features/postgres-backend.md) |
| Custom sections | [`features/custom-sections.md`](../../docs/agent/features/custom-sections.md) |
| i18n | [`features/i18n.md`](../../docs/agent/features/i18n.md) |
| PDF / templates | [`design/pdf-template-guide.md`](../../docs/agent/design/pdf-template-guide.md) · [`design/template-system.md`](../../docs/agent/design/template-system.md) |

---

## Testing

**Tests are in scope** (deliberate testing initiative — see [`testing-strategy.md`](../../docs/agent/testing-strategy.md) for the full assessment + roadmap). Stack: pytest + pytest-asyncio + httpx + respx; config in `[tool.pytest.ini_options]`. Run `uv run pytest` (the LLM-judge evals are excluded by default via `addopts -m "not eval"`). Coverage: `uv run --with pytest-cov pytest --cov=app --cov-report=term-missing` (ephemeral plugin, no pyproject change).

Layout (`apps/backend/tests/`):

| Dir | What | Notes |
|-----|------|-------|
| `unit/` | pure functions | diffs, `llm` provider/key helpers, parser date-restore, real-SQLite CRUD |
| `service/` | service layer, **LLM mocked** | improver diff flow, prompt construction |
| `integration/` | endpoints via httpx `ASGITransport` | config/health/jobs/resume/upload, plus `test_llm_contract.py` (real `llm.py` over `respx`) and `test_pipeline_e2e.py` (upload→tailor→render, real routers + real temp DB) |
| `evals/` | prompt quality | pure structural scorers (always run) + a gated LLM-judge (`@pytest.mark.eval`, uses the dev's own key; run with `uv run pytest -m eval`) |

Key fixtures/tools: `conftest.py::isolated_db` puts a disposable temp-file SQLite database behind the `db` proxy with `set_database()`, which reaches every module that imported `db` (for real-DB endpoint/e2e tests); `fast_busy_database` keeps real locks but shortens the busy wait. Parallel runs: `uv run pytest -n auto --maxprocesses=4 --dist loadgroup` (dev extras); the PDF tests are pinned to two xdist groups in `conftest.py` because spreading them over many workers can hang a worker's event-loop shutdown; `respx` mocks the HTTP transport so `llm.py`'s real routing runs against a fake Ollama / OpenAI server (gotcha: litellm defaults to an aiohttp transport, so tests need `disable_aiohttp_transport=True` for respx to intercept). Keep every test **anti-theater** — it must fail when its target breaks.

**Local push gate:** `.githooks/pre-push` runs this suite + a locale-parity check and blocks red pushes (`git config core.hooksPath .githooks`; see [`.githooks/README.md`](../../.githooks/README.md)). We avoid a GitHub Actions PR gate (high external-PR volume).

## Out of Scope

Without an explicit request: `.github/workflows/`, CI/CD, Docker behavior, and **removing/disabling existing tests** (adding/fixing tests is encouraged).
