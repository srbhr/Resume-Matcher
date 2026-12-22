# CLAUDE.md - Resume Matcher

> **Context file for Claude Code.** Full documentation at [docs/agent/README.md](../docs/agent/README.md).

---

## Project Overview

Resume Matcher is an AI-powered application for tailoring resumes to job descriptions, with a Kanban Application Tracker for managing the job-application pipeline.

| Layer | Stack |
|-------|-------|
| **Backend** | FastAPI + Python 3.14+, LiteLLM (multi-provider AI) |
| **Frontend** | Next.js 16 + React 19, Tailwind CSS v4 |
| **Database** | SQLite (SQLAlchemy 2.0 async / aiosqlite) |
| **PDF** | Headless Chromium via Playwright |

---

## First Steps

Before exploring code, read [docs/agent/README.md](../docs/agent/README.md) for project orientation.

---

## Non-Negotiable Rules

1. **All frontend UI changes** MUST follow [Swiss International Style](../docs/portable/swiss-design-system/README.md) — see [tokens](../docs/portable/swiss-design-system/tokens.md), [components](../docs/portable/swiss-design-system/components.md), [anti-patterns](../docs/portable/swiss-design-system/anti-patterns.md)
2. **All Python functions** MUST have type hints
3. **Run `npm run lint`** before committing frontend changes
4. **Format only the files you changed** before committing: `npx oxfmt <files>` (from `apps/frontend`) and `uv run ruff format <files>` (from `apps/backend`). Never run a whole-repo format (`npm run format`, bare `uv run ruff format`): it rewrites files you didn't touch and buries your change in unrelated diffs
5. **Log detailed errors server-side**, return generic messages to clients
6. **Do NOT modify** `.github/workflows/` files without explicit request

---

## Essential Commands

```bash
# Backend (from repo root)
cd apps/backend
uv sync --extra dev                                  # Install Python deps (incl. test deps)
uv run uvicorn app.main:app --reload --port 8000     # FastAPI on :8000
uv run pytest                                        # Run backend tests (~2300; LLM evals excluded)

# Frontend (from repo root, in a separate terminal)
cd apps/frontend
npm install                                          # Install Node.js dependencies
npm run dev                                          # Next.js on :3000
npm run test                                         # Run frontend tests (vitest)

# Quality checks (from apps/frontend)
npm run lint          # Lint frontend
npx oxfmt <files>     # Format only the files you changed (never bare npm run format)

# Build (from apps/frontend)
npm run build
```

---

## Project Structure

```
apps/
├── backend/                 # FastAPI + Python
│   ├── app/
│   │   ├── main.py          # Entry point
│   │   ├── config.py        # Environment settings
│   │   ├── database.py      # Async SQLAlchemy/SQLite facade
│   │   ├── models.py        # SQLAlchemy ORM models (Resume/Job/Improvement/Application/ApiKey)
│   │   ├── db_engine.py     # Async + sync SQLite engines (WAL/FK pragmas)
│   │   ├── crypto.py        # Fernet encrypt/decrypt for API keys at rest
│   │   ├── llm.py           # LiteLLM wrapper
│   │   ├── routers/         # API endpoints (incl. applications.py = tracker)
│   │   ├── services/        # Business logic
│   │   ├── schemas/         # Pydantic models (incl. applications.py)
│   │   ├── prompts/         # LLM prompt templates
│   │   └── scripts/         # One-time TinyDB→SQLite migration (runs on startup)
│   └── data/                # resume_matcher.db (SQLite) + encrypted API keys + .secret_key
│
└── frontend/                # Next.js + React
    ├── app/                 # Pages (dashboard, builder, tailor, tracker, print)
    ├── components/          # UI components (incl. tracker/)
    ├── lib/                 # Utilities, API client (incl. api/tracker.ts)
    ├── hooks/               # Custom React hooks
    └── messages/            # i18n translations (ar, en, es, fr, ja, ko, pt-BR, zh)
```

---

## Documentation by Task

### For Backend Changes
1. [Backend guide](../docs/agent/architecture/backend-guide.md) - Architecture, modules, services
2. [API contracts](../docs/agent/apis/front-end-apis.md) - API specifications
3. [LLM integration](../docs/agent/llm-integration.md) - Multi-provider AI support

### For Frontend Changes
1. [Frontend workflow](../docs/agent/architecture/frontend-workflow.md) - User flow, components
2. [Swiss design system pack](../docs/portable/swiss-design-system/README.md) - **REQUIRED** Swiss International Style (portable pack)
3. [Next.js performance pack](../docs/portable/nextjs-performance/README.md) - **REQUIRED** Next.js perf patterns (portable pack)
4. [Coding standards](../docs/agent/coding-standards.md) - Frontend conventions

### For Testing
1. [Testing strategy](../docs/agent/testing-strategy.md) - Current-state assessment, framework, phased plan, how to run + how we verify (anti-theater)

### For Template/PDF Changes
1. [PDF template guide](../docs/agent/design/pdf-template-guide.md) - PDF rendering
2. [Template system](../docs/agent/design/template-system.md) - Resume templates
3. [Resume templates](../docs/agent/features/resume-templates.md) - Template types & controls

### For Features
| Feature | Documentation |
|---------|---------------|
| Application tracker | [application-tracker.md](../docs/agent/features/application-tracker.md) |
| Custom sections | [custom-sections.md](../docs/agent/features/custom-sections.md) |
| Resume templates | [resume-templates.md](../docs/agent/features/resume-templates.md) |
| i18n | [i18n.md](../docs/agent/features/i18n.md) |
| AI enrichment | [enrichment.md](../docs/agent/features/enrichment.md) |
| JD matching | [jd-match.md](../docs/agent/features/jd-match.md) |
| MCP server | [mcp-server.md](../docs/agent/features/mcp-server.md) |
| ATS parse-check | [ats-parse-check.md](../docs/agent/features/ats-parse-check.md) |
| PostgreSQL backend | [postgres-backend.md](../docs/agent/features/postgres-backend.md) |

---

## Code Patterns

### Backend Error Handling
```python
except Exception as e:
    logger.error(f"Operation failed: {e}")
    raise HTTPException(status_code=500, detail="Operation failed. Please try again.")
```

### Frontend Textarea Fix
All textareas need Enter key handling:
```tsx
const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
  if (e.key === 'Enter') e.stopPropagation();
};
```

### Mutable Defaults (Python)
Always use `copy.deepcopy()` for mutable defaults:
```python
import copy
data = copy.deepcopy(DEFAULT_DATA)  # Correct
# data = DEFAULT_DATA  # Wrong - shared state bug
```

---

## Testing

Both apps have real test suites, and **tests are in scope** (deliberate testing initiative — full plan in [docs/agent/testing-strategy.md](../docs/agent/testing-strategy.md)).

| Suite | Stack | Run |
|-------|-------|-----|
| Backend | pytest + pytest-asyncio + httpx + respx | `cd apps/backend && uv run pytest` |
| Frontend | vitest + Testing Library (jsdom) | `cd apps/frontend && npm run test` |

- **Backend layers:** `tests/unit` (pure logic), `tests/service` (mocked LLM), `tests/integration` (real routers via httpx ASGI), `tests/evals` (prompt-quality scorers + a gated LLM-judge — excluded by default; run with `uv run pytest -m eval`).
- **Local push gate (not CI):** a `pre-push` hook (`.githooks/pre-push`) runs the backend suite + a locale-parity check and **blocks red pushes**. Activate once per clone: `git config core.hooksPath .githooks`. We deliberately avoid a GitHub Actions PR gate (high external-PR volume) — see [`.githooks/README.md`](../.githooks/README.md).
- Keep tests **deterministic and anti-theater**: a test must fail when its target breaks, and the default suites make no real network/LLM calls.

---

## Design System Quick Reference

| Element | Value |
|---------|-------|
| Ground around the frame (`ground`, theme colour) | `#D5E7F6` |
| Canvas inside the frame (`canvas`) | `#E8F4FC` |
| White (cards, inputs, dialogs, key faces) | `#FFFFFF` |
| Ink (headings, borders) | `#152641` |
| Body text (`ink-soft`) | `#34445E` |
| Steel (secondary text; never on `panel`) | `#4F6079` |
| `paper` / `panel` / `panel-hover` | `#F4F9FD` / `#C4D8EA` / `#B5CBE0` |
| Hardware: `hairline` / `key-edge` / `shade` | `#B9CFE3` / `#7D93B0` / `#8BA3C0` |
| Icon accent (`icon-accent`, one orange part of a few icons) | `#FF5A1F` |
| Lime (`on` → `on-light`, ink text): what is on or running (switch on, lit LEDs and digits, the running step, tailored initials); done is `success` green | `#B2EC34` → `#C3F84A` |
| Readout (`display` / `display-text`) | `#152641` / `#C3F84A` |
| Blue (`primary`: fills, focus) / `primary-text` (blue text, links) | `#136CFC` / `#0A57D6` |
| Signal Green (`success`) | `#127E3B` |
| Alert Orange (`warning` fill, ink text only) | `#F97316` |
| `warning-text` (orange labels and icons) | `#B44F02` |
| Alert Red (`destructive`) | `#D61E21` |
| Tints (`info`/`success`/`warning`/`destructive`-tint): hover fills and small tags, not alerts | `#EFF6FF` / `#F0FDF4` / `#FFF7ED` / `#FEF2F2` |
| Headers font | `font-serif` (Tailwind default stack) |
| Body font | `font-sans` (Helvetica, Arial) |
| Label / metadata font | `font-mono` (resolves to Space Grotesk) |
| Borders | Square frames, cards, menus, dialogs; 3px keys, tiles and fields (only in `hardware.css`); 1px ink controls; alerts and toasts are a white card with 8px corners in a hairline and a round tone mark (`.notice-card`, `.tone-mark`) |
| Hardware | `app/(default)/css/hardware.css`: raised keys, key rows, lime switch, fader, readout, LED, bracket |
| Shadows | Sharp offsets in translucent ink with a short blur, by role, never a solid block or a soft glow: `shadow-sw-sm` (2px) small controls, `-default` (4px) menus, popovers and toasts, `-lg` (8px) dialogs and `PageFrame`, `-xl` (12px) the home hero frame only, `-nested` (4px, fainter) every card, box or alert inside a frame or dialog |
| Motion | `import { m } from 'motion/react'` only; feedback only, except the chosen option's glimmer and the dashboard Tailor button's soft sheen (`hardware.css`) |
| Drift guard | `cd apps/frontend && npm run guard -- <path>` |

Full token set and rules: [Swiss design system pack](../docs/portable/swiss-design-system/README.md); frontend specifics in [`apps/frontend/CLAUDE.md`](../apps/frontend/CLAUDE.md).

---

## Definition of Done

Before completing a task:

- [ ] Code compiles without errors
- [ ] Backend tests pass (`uv run pytest`); frontend tests pass (`npm run test`)
- [ ] `npm run lint` passes
- [ ] UI changes follow Swiss International Style
- [ ] Python functions have type hints
- [ ] Schema/prompt changes documented
- [ ] New behavior covered by a deterministic test (it must fail if the behavior breaks)

---

## Out of Scope

Do NOT modify without explicit request:
- `.github/workflows/` files
- CI/CD configuration
- Docker build behavior
- Existing tests (removal/disabling)

---

> **Full agent documentation**: [docs/agent/README.md](../docs/agent/README.md)
