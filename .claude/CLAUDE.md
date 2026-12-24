# Developing Resume Matcher

Use [AGENTS.md](../AGENTS.md) to choose between using the app and changing its code. For development, read the [contribution guide](../.github/CONTRIBUTING.md) and the guide for the area you are changing.

| Area | Start here | What it covers |
|---|---|---|
| Backend | [Backend guide](../apps/backend/CLAUDE.md) | FastAPI routes, model providers, storage, PDF generation and tests |
| Frontend | [Frontend guide](../apps/frontend/CLAUDE.md) | Next.js App Router, React, translations, UI components and print pages |
| Product and UI | [Product goals](../PRODUCT.md) and [design system](../DESIGN.md) | Users, workflows, Swiss visual conventions and accessibility targets |
| Installation | [Setup](../SETUP.md) | Local servers, provider configuration, Docker and optional PostgreSQL |

## Project rules

1. Follow the Swiss design system. Reuse [UI primitives](../apps/frontend/components/ui/) and follow the [ui-sdk boundary](../AGENTS.md#ui-sdk-frontend-components) before adding a component.
2. Type all Python function parameters and return values. Use `copy.deepcopy()` when a caller will edit a nested mutable default.
3. Run `npm run lint` before committing frontend changes.
4. Format only files you changed. Run `npx oxfmt <files>` from `apps/frontend` or `uv run ruff format <files>` from `apps/backend`. Never run `npm run format` or a bare `uv run ruff format`: they rewrite files you didn't touch.
5. Log unexpected failures on the server with enough context to diagnose them. Return a generic message to the client and preserve documented validation errors. Keep credentials and personal data out of logs and error responses.
6. Change GitHub workflows, CI/CD configuration or Docker build behavior only when explicitly requested. Never remove or disable existing tests without an explicit request.

Keep personal job descriptions, resumes, uploads and secrets out of Git. Use synthetic fixtures for tests and examples. Link shared instructions to tracked files so they work in a fresh clone. Check current behavior against the implementation and its tests when a design or product goal differs from what ships.

## Run locally

Use Python 3.14+ with uv and the Node.js version in [.nvmrc](../.nvmrc). Check [pyproject.toml](../apps/backend/pyproject.toml) and [package.json](../apps/frontend/package.json) for dependency pins. Start each server in a separate terminal from the repository root.

**Backend** on port 8000

```sh
cd apps/backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

**Frontend** on port 3000

```sh
cd apps/frontend
npm install
npm run dev
```

## Changes that cross app boundaries

- **API contracts.** Compare the [router](../apps/backend/app/routers/) and [schemas](../apps/backend/app/schemas/) with the [frontend client](../apps/frontend/lib/api/) and [contract tests](../apps/frontend/tests/api-contract.test.ts). Check the HTTP method, path, request fields, response and error codes.
- **Tailoring.** Keep [Undo eligibility](../apps/frontend/lib/tailor/change-units.ts) aligned with [server-side review](../apps/backend/app/services/change_review.py). Check both [interactive confirmation](../apps/backend/app/routers/resumes.py) and the [background queue](../apps/backend/app/services/queue_worker.py) when changing how tailored resumes are saved.
- **Storage.** SQLite is the default. `DATABASE_URL` selects PostgreSQL. Check [models](../apps/backend/app/models.py), [migrations](../apps/backend/app/schema_migrations.py) and [database operations](../apps/backend/app/database.py) together. The web app, [CLI](../apps/backend/app/mcp_server/cli.py) and [MCP server](../apps/backend/app/mcp_server/server.py) share storage.
- **PDF export.** Check [template settings](../apps/frontend/lib/types/template-settings.ts), the [print routes](../apps/frontend/app/print/) and the [Playwright renderer](../apps/backend/app/pdf.py) together.
- **Translations.** Mirror message keys across [all locale files](../apps/frontend/messages/). The UI language and AI output language are separate settings.

## Verify changes

Add a deterministic regression test for changed behavior. Document schema and prompt changes alongside the code. Use the relevant checks from the directories below.

| Directory | Checks |
|---|---|
| `apps/backend` | `uv run ruff check`, `uv run ruff format --check`, `uv run pytest` |
| `apps/frontend` | `npm run test`, `npm run typecheck`, `npm run lint`, `npm run build` |
| `apps/frontend` for UI work | `npm run guard -- <path>` and, after a production build, `npm run report:first-load` |
| Repository root | `python3 scripts/check_locale_parity.py` |

Keep the default test suites independent of live model providers. [Evaluation scorers](../apps/backend/tests/evals/README.md) run locally by default. Tests marked `eval` are opt-in, need `RM_RUN_PAID_EVAL=1` and may contact a provider.

To enable the local [pre-push hook](../.githooks/pre-push), run `git config core.hooksPath .githooks` once per clone. It runs backend Ruff checks and pytest, checks locale parity when Python 3 is available, and runs Vitest, TypeScript and the Actions lockfile check when their tools are installed. Run frontend lint and the production build separately.
