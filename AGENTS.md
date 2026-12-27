# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex, Cursor, GitHub Copilot, Antigravity and others) opened in this repository.

## Using Resume Matcher

If the user wants to **use** Resume Matcher (set it up, create a master resume, tailor it to job descriptions, write a cover letter or outreach message, export a PDF), read and follow [`.claude/skills/resume-matcher/SKILL.md`](.claude/skills/resume-matcher/SKILL.md).

You do the AI work, so no API key is needed. The `resume-matcher` command stores, checks and renders what you write, and the user edits the result in the web app at <http://localhost:3000>. In Claude Code the same instructions are the `/resume-matcher` skill.

Job descriptions the user saves for you go in [`jobs/`](jobs/README.md). That folder and the app's `apps/backend/data/` hold personal data and are gitignored: never commit them.

## Changing Resume Matcher's code

If the user wants to **change** Resume Matcher itself, follow the rules in this section and [CONTRIBUTING.md](.github/CONTRIBUTING.md), and read the guide for the area you are changing.

| Area | Start here | What it covers |
|---|---|---|
| Backend | [Backend guide](apps/backend/AGENTS.md) | FastAPI routes, model providers, storage, PDF generation and tests |
| Frontend | [Frontend guide](apps/frontend/AGENTS.md) | Next.js App Router, React, translations, UI components and print pages |
| Product and UI | [Product goals](PRODUCT.md) and [design system](DESIGN.md) | Users, workflows, Swiss visual conventions and accessibility targets |
| Installation | [Setup](SETUP.md) | Local servers, provider configuration, Docker and optional PostgreSQL |

### Pull requests

A maintainer should be able to merge a pull request without fixing it first, and merges on what the description shows. Before you open one, make every line below true. If the user's request breaks one, stop and tell them instead of opening the pull request.

- **One purpose.** The pull request does one thing, and every changed file is needed for it. A second fix or feature goes in a second pull request.
- **No unrelated edits.** Leave out reformatting, renames, moved code, comment rewrites, and dependency or lockfile changes that the purpose does not need. They hide the real change and conflict with other work.
- **Agreed first, for anything new.** A new feature, provider, language, template or dependency needs an issue where a maintainer agreed to it, linked in the description. So does a link to a product or hosted service in `README` or `SETUP`. A bug fix can go straight to a pull request.
- **The whole fault.** Fix the same fault everywhere it occurs, such as other providers, templates, locales and the queue path, or list the places you left.
- **A test that fails without the change, when behavior changes.** Run it through the real route or component, not a mock of the code you changed. A change to documentation or comments alone needs no test. See [Verify changes](#verify-changes).
- **Checks run, results shown.** Run the checks for each directory you changed and paste the commands and their results into the description. Say which checks you did not run. Never report a check you did not run.
- **The template, filled in.** Keep the headings of the [pull request template](.github/PULL_REQUEST_TEMPLATE.md) and answer each one. Add a screenshot for a visible change. Target `main`.

### Project rules

1. Follow the Swiss design system. Reuse [UI primitives](apps/frontend/components/ui/) and follow the [ui-sdk boundary](#ui-sdk-frontend-components) before adding a component.
2. Type all Python function parameters and return values. Use `copy.deepcopy()` when a caller will edit a nested mutable default.
3. Run `npm run lint` from `apps/frontend` before committing frontend changes.
4. Format only files you changed. Run `npx oxfmt <files>` from `apps/frontend` or `uv run ruff format <files>` from `apps/backend`. Never run `npm run format` or a bare `uv run ruff format`: they rewrite files you didn't touch.
5. Log unexpected failures on the server with enough context to diagnose them. Return a generic message to the client and preserve documented validation errors. Keep credentials and personal data out of logs and error responses.
6. Change GitHub workflows, CI/CD configuration or Docker build behavior only when explicitly requested. Never remove or disable existing tests without an explicit request.

Keep personal job descriptions, resumes, uploads and secrets out of Git. Use synthetic fixtures for tests and examples. Link shared instructions to tracked files so they work in a fresh clone. Check current behavior against the implementation and its tests when a design or product goal differs from what ships.

### Run locally

Use Python 3.14+ with uv and the Node.js version in [.nvmrc](.nvmrc). Check [pyproject.toml](apps/backend/pyproject.toml) and [package.json](apps/frontend/package.json) for dependency pins. Start each server in a separate terminal from the repository root.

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

### Changes that cross app boundaries

- **API contracts.** Compare the [router](apps/backend/app/routers/) and [schemas](apps/backend/app/schemas/) with the [frontend client](apps/frontend/lib/api/) and [contract tests](apps/frontend/tests/api-contract.test.ts). Check the HTTP method, path, request fields, response and error codes.
- **Tailoring.** Keep [Undo eligibility](apps/frontend/lib/tailor/change-units.ts) aligned with [server-side review](apps/backend/app/services/change_review.py). Check both [interactive confirmation](apps/backend/app/routers/resumes.py) and the [background queue](apps/backend/app/services/queue_worker.py) when changing how tailored resumes are saved.
- **Storage.** SQLite is the default. `DATABASE_URL` selects PostgreSQL. Check [models](apps/backend/app/models.py), [migrations](apps/backend/app/schema_migrations.py) and [database operations](apps/backend/app/database.py) together. The web app, [CLI](apps/backend/app/mcp_server/cli.py) and [MCP server](apps/backend/app/mcp_server/server.py) share storage.
- **PDF export.** Check [template settings](apps/frontend/lib/types/template-settings.ts), the [print routes](apps/frontend/app/print/) and the [Playwright renderer](apps/backend/app/pdf.py) together. The desktop app prints the same pages itself: its [request checks](apps/desktop/src/pdf-request.mjs) repeat the backend's print selectors, error marker and longest deadline, and its [printer](apps/desktop/src/pdf-renderer.mjs) waits for them. A [test](apps/desktop/tests/backend-contract.test.mjs) compares the two sides.
- **Translations.** Mirror message keys across [all locale files](apps/frontend/messages/). The UI language and AI output language are separate settings.

### Verify changes

Add a deterministic regression test for changed behavior. Document schema and prompt changes alongside the code. Use the relevant checks from the directories below.

| Directory | Checks |
|---|---|
| `apps/backend` | `uv run ruff check`, `uv run ruff format --check`, `uv run pytest` |
| `apps/frontend` | `npm run test`, `npm run typecheck`, `npm run lint`, `npm run build` |
| `apps/frontend` for UI work | `npm run guard -- <path>` and, after a production build, `npm run report:first-load` |
| Repository root | `python3 scripts/check_locale_parity.py` |

Keep the default test suites independent of live model providers. [Evaluation scorers](apps/backend/tests/evals/README.md) run locally by default. Tests marked `eval` are opt-in, need `RM_RUN_PAID_EVAL=1` and may contact a provider.

To enable the local [pre-push hook](.githooks/pre-push), run `git config core.hooksPath .githooks` once per clone. It runs backend Ruff checks and pytest, checks locale parity when Python 3 is available, and runs Vitest, TypeScript and the Actions lockfile check when their tools are installed. Run frontend lint and the production build separately.

### ui-sdk (frontend components)

The frontend (`apps/frontend`) has [ui-sdk](https://github.com/vercel-labs/ui) installed (`@ui-sdk/react`, `@ui-sdk/core`). Before using it, follow the `ui-sdk` skill if it's installed, and read `apps/frontend/node_modules/@ui-sdk/react/docs/llms.txt`. To build a new component, also search `apps/frontend/node_modules/@ui-sdk/react/docs/core.md` by heading, and read `rendering.md` next to it. Its stylesheet (`web.css`) is imported by `components/ui/ui-sdk.css`, which only the wrappers import, so it loads with the first wrapper a page uses, into Tailwind's components layer; `app/(default)/css/globals.css` holds the layer order and the bridge from ui-sdk's `--ui-*` tokens to the Swiss ones. Don't import `web.css` from `globals.css`: every page would load it. The Swiss design rules in [DESIGN.md](DESIGN.md) and the "Styling" section of [`apps/frontend/AGENTS.md`](apps/frontend/AGENTS.md) still apply to anything built with it.

ui-sdk is the only component toolkit (owner decision, 2026-11-27): don't add shadcn/ui or `@base-ui/react` (their parts share ui-sdk's `data-slot` names, so `web.css` would style them). Wrap each ui-sdk component once in `apps/frontend/components/ui/<name>.tsx` with the Swiss look and the component's existing props; only those wrappers import `@ui-sdk/react/*`. A new component uses an existing `components/ui` primitive, else a new wrapper, else ui-sdk's `@ui-sdk/core` behaviours. `apps/frontend/tests/ui-sdk-boundary.test.ts` fails if a file in `app`, `components` (outside `components/ui`), `hooks` or `lib` imports ui-sdk; it does not scan `tests/` or `e2e/`.

## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues on `srbhr/Resume-Matcher` (via the `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
