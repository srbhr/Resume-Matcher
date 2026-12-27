# Resume Matcher backend

Read the [shared development guide](../../AGENTS.md#project-rules) for repository rules and the [setup guide](../../SETUP.md) for installation and deployment. Paths and commands below are relative to `apps/backend/`.

## Run and check

Use Python 3.14+ and uv. [pyproject.toml](pyproject.toml) defines the dependencies, command entry points, Ruff rules and pytest defaults. See [.env.example](.env.example) for settings.

```bash
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000/docs` for the live API schema. `uv run app` uses the configured host, port and reload settings. PDF export needs the frontend running at `FRONTEND_BASE_URL`. The renderer tries installed Chrome first. Run `uv run playwright install chromium` for the Playwright fallback and browser tests.

Run the following checks from a separate terminal in the same directory.

```bash
uv run ruff check
uv run ruff format --check
uv run pytest
```

Use `uv run ruff format <changed-files>` to format only the files you edited. When changing dependencies, keep [requirements.txt](requirements.txt) in sync with the direct dependencies. Follow the regeneration instructions in [requirements-lock.txt](requirements-lock.txt) for the Docker lockfile and run [the dependency checks](tests/unit/test_requirements_lock.py). Keep the PDF and DOCX extras for MarkItDown and the direct pdfminer.six pin.

## Where to make changes

[app/main.py](app/main.py) mounts the routers exported by [app/routers/__init__.py](app/routers/__init__.py). New API routes belong under `/api/v1`. Paths such as `/resumes` and `/jobs` below are relative to this prefix. The ChatGPT sign-in callback is mounted separately at `/auth/callback`.

| Task | Start here | Contract |
|---|---|---|
| Health and settings | [health](app/routers/health.py), [config](app/routers/config.py), [ChatGPT](app/routers/chatgpt.py) | `GET /health` checks liveness without a model call. `GET /status` reports provider health, database statistics and the operation timeout. |
| Import and edit | [resumes](app/routers/resumes.py), [parser](app/services/parser.py), [wizard](app/routers/resume_wizard.py) | Upload a PDF or DOCX, or create a master through `/resume-wizard/turn` and `/resume-wizard/finalize`. [Photos](app/services/resume_photo.py) have their own resource at `/resumes/{resume_id}/photo`. |
| Jobs and queue | [jobs](app/routers/jobs.py), [worker](app/services/queue_worker.py) | `/jobs/upload` stores job descriptions. `/jobs/queue` supports adding, listing, retrying and removing work. The `user_details` list identifies which fields the user entered. Preserve the corresponding `role` and `company` values. |
| Application tracker | [applications](app/routers/applications.py), [schemas](app/schemas/applications.py) | Card CRUD and bulk operations use the plain router. The AI router drafts a follow-up email without saving or sending it. |
| Content changes | [enrichment](app/routers/enrichment.py), [writing](app/routers/writing.py) | Separate preview and apply operations for enrichment. `/writing/check` uses local rules. `/writing/improve` works on unsaved Builder data. |
| ATS and PDF | [ATS routes](app/routers/ats.py), [parse checks](app/services/ats_parse/__init__.py), [renderer](app/pdf.py) | Parse checks work on an upload or a rendered resume without calling a model. Playwright launches Chromium on demand to render the frontend's `/print/*` pages. The shared browser closes after `PDF_BROWSER_IDLE_SECONDS` of inactivity. Under the [desktop app](../desktop/README.md), which sets `PDF_RENDER_URL`, `render_resume_pdf` sends the page to the app to print and starts no browser. |

Keep request and response types in [app/schemas](app/schemas/). Put shared logic in [app/services](app/services/) so HTTP handlers and agent tools can call it without importing each other's routers. Check the [frontend API client](../frontend/lib/api/) and integration tests when changing a contract.

### Agent tools

The [CLI](app/mcp_server/cli.py) runs the [MCP server](app/mcp_server/server.py) in memory. Both use the same [tool implementations](app/mcp_server/tools/). The calling agent supplies the writing. The tools validate, store, score and render it without making model calls.

- `uv run resume-matcher --help` lists tools. `uv run resume-matcher <tool> --help` shows the argument schema.
- `uv run resume-matcher-mcp` serves MCP over stdio. Keep diagnostics off stdout.
- Check the [resume-matcher skill](../../.claude/skills/resume-matcher/SKILL.md), [CLI tests](tests/integration/test_cli.py) and [MCP tests](tests/integration/test_mcp_server.py) whenever a tool changes.

## Tailoring and review

The interactive flow uses [resumes.py](app/routers/resumes.py), [tailoring.py](app/services/tailoring.py) and the [database](app/database.py). Keep the following steps separate.

1. **Preview.** `POST /resumes/improve/preview` loads the resume and job, resolves the prompt and content language, and reuses job keywords only while the job content hash matches. Length options can select a shorter source before rewriting. Use that same source when comparing and confirming the result.
2. **Rewrite and verify.** For structured data, `improve_preview_flow` plans skill targets and uses [the improver](app/services/improver.py) to generate, apply and verify diffs. Unstructured input falls back to a full rewrite. Preserve source fields, run the configured [refinement](app/services/refiner.py) and [writing checks](app/services/writing_loop.py), then finalize the result. Light nudge critiques without rewriting in the writing loop.
3. **Register.** `db.register_preview` stores a [TailoringPreview](app/models.py) in `tailoring_previews`, including payload and input hashes, expiry and any condensed source. Return `preview_id` and `preview_expires_at` with a null `resume_id`. The saved tailored resume comes later.
4. **Apply keywords if requested.** `POST /resumes/improve/apply-keywords` verifies the current preview, accepts terms from this job and requires user confirmation for terms absent from the master. Use the new preview ID and payload in subsequent requests.
5. **Confirm.** Send the latest registered preview payload unchanged to `POST /resumes/improve/confirm` with the user's choices in `rejected_changes`. `db.claim_preview` uses the preview ID or a compatibility lookup by source, job and payload hash. It checks for a saved response before processing a fresh claim. Fresh claims validate the inputs and expiry and prevent concurrent confirmation.
6. **Save once.** After applying the user's choices, `db.complete_preview` commits the tailored resume, improvements and response together. A matching retry reuses the response. A retry with different choices conflicts. Cover letters, outreach and interview prep default to off. Creating a tracker card is best effort.

[Selective Undo](app/services/change_review.py) works for the summary, added technical skills and supported work, education and project descriptions. Keep related moves together. The final diff must contain exactly the retained changes. Keep this behavior aligned with [the frontend's eligibility rules](../frontend/lib/tailor/change-units.ts).

| Confirmation result | HTTP status |
|---|---|
| Missing registered preview or mismatched payload hash | 400 |
| Expired, stale, busy or conflicting preview | 409, with `Retry-After` for a busy claim |
| Unsupported or inconsistent Undo selection | 422 with `changes_not_undoable` |

Use [confirmation transaction tests](tests/integration/test_confirmation_transactions.py) and [change review tests](tests/unit/test_change_review.py) to cover retries and rejected edits. `GET /resumes/improve/progress/{progress_id}` streams [progress events](app/services/progress.py).

**Direct saves and the queue** use `execute_tailoring_pipeline` through `POST /resumes/improve` or the queue worker. They skip the interactive skill-planning and confirmation steps and save directly. The worker claims one item at a time and respects the configured cooldown. Test both paths when changing shared logic.

### Protect the candidate's facts

- Retain the [safety checks](app/services/safety_nets.py) for contact details, dates, original skills and custom sections. Restore month precision from the source when parsing and rewriting.
- Check unsupported job skills against the entire resume before selecting bullets. A skill added to a skills list cannot justify a new claim in a summary or experience bullet. Check later keyword and writing passes too. For full rewrites, remove unsupported claims that have no source row to restore and return a warning. See [the regression cases](tests/integration/test_unsupported_skill_claims.py).
- Use [resume preservation](app/services/resume_preservation.py) to pair entries by ID or identity fields. Restoring a row must restore its description styles too. Use [text_match.py](app/services/text_match.py) for CJK-aware keyword matching and skill normalization.

## Prompts and language

- [Prompt templates](app/prompts/templates.py) use Python `.format()`. Double literal braces in template text. Pass schema examples through placeholders such as `{schema}`. The improve options are `nudge`, `keywords` (default), `full` and `heavy`. Keep each option's truthfulness rules aligned with its prompt.
- The UI and writing languages are separate. [SUPPORTED_LANGUAGES](app/routers/config.py) and `LANGUAGE_NAMES` cover `en`, `es`, `zh`, `ja`, `pt` (Brazilian Portuguese), `fr`, `ko` and `ar`. Use [get_content_language](app/config_cache.py) for generated content and `get_language_name` for the prompt.
- Custom cover-letter and outreach templates go through `PUT /config/feature-prompts`. [Validation](app/prompts/__init__.py) requires `{job_description}`, `{resume_data}` and `{output_language}` in nonempty overrides. Blank text restores the default. [The generator](app/services/cover_letter.py) falls back to the built-in prompt if formatting fails. Follow-up drafts use a separate built-in prompt.
- Keep [the writing rubric](app/prompts/writing.py) synchronized with the agent skill. [The parity test](tests/unit/test_writing_rubric_parity.py) compares the text verbatim. The default cover letter targets 200–300 words on one page. Base claims, metrics and named greetings on the supplied material. Check the [cover-letter tests](tests/service/test_cover_letter.py) when changing sign-offs or custom prompts.
- Document changes to prompts and schemas in the tracked guide or skill that consumes them.

## Model calls and credentials

[Settings](app/config.py) defines `llm_provider`. [app/llm.py](app/llm.py) routes OpenAI, OpenAI-compatible servers, Azure Foundry (`azure_foundry`), Anthropic, OpenRouter, Gemini, DeepSeek, Groq and Ollama through LiteLLM. [Claude CLI](app/claude_cli.py) and [signed-in ChatGPT](app/chatgpt_inference.py) have dedicated transports. In `agent` mode, the app makes no model calls.

- Keep LiteLLM lazy. Use `_litellm()` inside the adapter. [Package initialization](app/__init__.py) selects the bundled model registry by default. [Lazy-loading tests](tests/unit/test_lazy_litellm.py) cover CLI startup, imports and agent mode.
- Use `get_model_name` to handle prefixes. Compatible servers can use namespaced IDs. OpenRouter's own `openrouter/auto` needs a second routing prefix because LiteLLM strips one. Keep retired-model substitutions scoped to native OpenAI so local deployments retain their names. Check the [provider tests](tests/unit/test_llm_providers.py).
- The cached Router owns transport retries. Avoid retry loops in callers. `complete_json` handles malformed or truncated content and JSON-mode fallback. Preserve the adapter's handling of unrecognized model names, refused parameters and reasoning budgets.
- Await `warm_model_limits(config)` before `get_safe_max_tokens` in the same function. [A test checks the ordering](tests/unit/test_model_limits_are_warmed.py). Keep remote OpenRouter lookups off the event loop and use the configured Ollama host for model metadata.
- [AIOperationRoute](app/ai_budget.py) bounds POST handlers on routers using it. Use `operation_timeout_seconds()` and `remaining_timeout()` throughout a run. Nested work shares the earliest deadline. A server the user runs gets the longer of `REQUEST_TIMEOUT_SECONDS` and `LOCAL_LLM_TIMEOUT_SECONDS`. The route maps input-limit errors to 422 and deadlines to 504.
- **Save provider keys with `POST /api/v1/config/api-keys`.** `PUT /api/v1/config/llm-api-key` saves settings and can verify ownership of a key for a changed endpoint. It does not store the key. Preserve [endpoint binding checks](tests/integration/test_config_key_endpoint_binding.py).
- Use `resolve_api_key`. The modes `openai_compatible`, `ollama`, `claude_cli`, `chatgpt` and `agent` skip the `LLM_API_KEY` fallback. Pass credentials per request and avoid process-wide environment changes.
- [config_store.py](app/config_store.py) merges decrypted provider keys on load and strips them before saving `config.json`. Call `invalidate_config_cache()` after writes. The [cache](app/config_cache.py) assumes a single Uvicorn worker. Revisit its invalidation strategy before adding workers.

## Storage and migrations

[Database engines](app/db_engine.py) use SQLite by default and PostgreSQL when `DATABASE_URL` is configured. The async engine handles documents. The synchronous engine handles the [encrypted](app/crypto.py) `api_keys` table. Use the shared `db` proxy so tests can replace the database via `set_database()`.

- Keep local data, provider credentials, `.secret_key`, legacy files and uploads out of Git. [The backend ignore rules](.gitignore) include `data/uploads/`. Startup imports legacy TinyDB data into SQLite when applicable and migrates plaintext keys to the encrypted store.
- Use `create_resume_atomic_master` to check `MAX_MASTER_RESUMES` and insert in one transaction. Keep exactly one default whenever masters exist. Duplicates pass `take_over_stuck_default=False`. Deleting the default promotes the earliest remaining master. See [multi-master tests](tests/integration/test_multi_master_api.py).
- [Schema migrations](app/schema_migrations.py) run on first database use across API, CLI and MCP. SQLite uses `BEGIN IMMEDIATE` and PostgreSQL uses a per-schema advisory lock. Add the next revision to `MIGRATIONS`, increment `SCHEMA_VERSION` and extend [migration tests](tests/unit/test_schema_migrations.py). For a SQLite table rebuild, follow the module's backup and foreign-key rules before starting the transaction.
- `POST /config/reset` requires `{"confirm":"RESET_ALL_DATA"}` in the body. Reset clears document, preview, queue and tracker rows and removes uploads. It preserves provider keys. Never exercise a reset against user data.

## Backend conventions

1. Type every function's parameters and return value, including helpers.
2. Deep-copy mutable defaults and shared cached data before mutation.
3. Keep persistence behind the database layer. Keep API validation in Pydantic models and routers.
4. Add deterministic tests that fail when the changed behavior breaks.
5. Log unexpected failures server-side and return a generic message to clients. Keep actionable validation errors intact. Use [central log redaction](app/redaction.py) and avoid logging credentials or raw resume content.

## Tests

[Shared fixtures](tests/conftest.py) isolate the data directory and block unexpected network calls. Use `isolated_db` for SQLite-backed endpoint tests and `fast_busy_database` for lock contention. PostgreSQL tests require a disposable `TEST_DATABASE_URL`.

| Suite | Use it for |
|---|---|
| [Unit](tests/unit/) | Helpers, diffs, provider behavior and database operations |
| [Service](tests/service/) | Prompt construction and business logic with mocked model calls |
| [Integration](tests/integration/) | Real routers via HTTPX ASGI transport. [Provider contract tests](tests/integration/test_llm_contract.py) use respx to exercise the adapter without a live provider. |
| [Evals](tests/evals/) | Structural scorers run by default. `RM_RUN_PAID_EVAL=1 uv run pytest tests/evals -m eval` opts into model-judge tests that can call a provider. Without the variable they skip. |

For parallel runs, use `uv run pytest -n auto --maxprocesses=4 --dist loadgroup`. Keep the PDF test groups together so Playwright can shut down cleanly. Browser tests need Chromium and server tests need permission to bind local sockets.

See the [pre-push hook](../../.githooks/pre-push) for the exact checks and [hook setup](../../.githooks/README.md) to enable them in a clone.
