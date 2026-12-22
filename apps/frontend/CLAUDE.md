# CLAUDE.md - Frontend (apps/frontend)

> Frontend deep-dive for Claude Code. Read the repo-root [`.claude/CLAUDE.md`](../../.claude/CLAUDE.md) and [`docs/agent/README.md`](../../docs/agent/README.md) first for project-wide context. This file goes deeper on the Next.js app only.

**Stack:** Next.js 16 (App Router, Turbopack) · React 19 · TypeScript (strict) · Tailwind CSS v4 · `components/ui` primitives, some wrapping ui-sdk (the only component toolkit). Import alias `@/*` → `apps/frontend/*`.

---

## Route / Page Map

App Router under `app/`. A `(default)` route group wraps the main app in providers; `print/*` is provider-free (server-rendered for headless-Chromium PDF capture).

| Route | File | Type | Purpose |
|-------|------|------|---------|
| `/` | `app/(default)/page.tsx` | Server | Landing — renders `<Hero/>` |
| `/dashboard` | `app/(default)/dashboard/page.tsx` | Client | Resume list, upload, delete, retry, status grid |
| `/builder` | `app/(default)/builder/page.tsx` | Client wrapper → `components/builder/resume-builder.tsx` | Master-resume editor (forms, drag-drop sections, templates, AI regenerate, cover letter / outreach) |
| `/tailor` | `app/(default)/tailor/page.tsx` | Client | Paste JD → preview/confirm tailored resume (diff modal) |
| `/queue` | `app/(default)/queue/page.tsx` | Client | Tailoring queue: add jobs, watch them run one at a time, retry a failed one, open the result |
| `/tracker` | `app/(default)/tracker/page.tsx` | Client | Kanban application tracker — 7-column board (drag/drop, bulk ops, manual add) |
| `/settings` | `app/(default)/settings/page.tsx` | Client | LLM provider/model/key, per-provider API keys, features, prompts, language, reset DB |
| `/resumes/[id]` | `app/(default)/resumes/[id]/page.tsx` | Client | View one resume, download PDF, rename, enrichment modal |
| `/print/resumes/[id]` | `app/print/resumes/[id]/page.tsx` | **Server** | Print-only resume render for PDF (reads `searchParams` for template settings + `lang`) |
| `/print/cover-letter/[id]` | `app/print/cover-letter/[id]/page.tsx` | **Server** | Print-only cover-letter render for PDF |

`app/layout.tsx` (root) wires fonts (Space Grotesk for the label face, Noto Sans SC/KR/JP as CJK fallbacks for resume content), the `theme-color` viewport meta (`lib/theme-color.ts`, kept equal to `ground` by a test) and global CSS. `app/(default)/layout.tsx` nests providers: `StatusCacheProvider` → `LanguageProvider` → `ResumePreviewProvider` → `LocalizedErrorBoundary` → `MotionProvider`; `LazyToaster` mounts inside `LanguageProvider`, beside `ResumePreviewProvider`.

> Most pages are `'use client'`. The `print/*` pages are intentionally server components and fetch from the backend directly via `API_BASE` + `lib/i18n/server.ts` (`translate`). Do not add `'use client'` to them.

---

## Directory Layout

```
app/                 # routes (see table)
components/
  ui/                # primitives: button (+ buttonClass), input, textarea, label,
                     #   dialog, confirm-dialog, link-dialog, dropdown, card,
                     #   retro-tabs, toggle-switch, segmented-control, alert,
                     #   toaster (+ lazy-toaster: sonner toasts, Swiss-styled),
                     #   brand-icon (monochrome brand marks), status-indicator,
                     #   panel-header, empty-state, page-frame, page-header,
                     #   rich-text-editor (Tiptap), rich-text-toolbar
  builder/           # builder page UI + forms/ (per-section form components)
  dashboard/         # resume list/card, upload dialog
  tailor/            # diff-preview-modal
  tracker/           # kanban-board, kanban-column, application-card,
                     #   card-detail-modal, bulk-action-bar,
                     #   manual-add-application-dialog, reorder.ts (pure planMove)
  enrichment/        # AI enrichment wizard modal/steps
  resume/            # resume render templates (single/two-column, modern) + styles/*.module.css
  preview/           # paginated A4/Letter preview (use-pagination.ts)
  home/              # hero, swiss-grid
  settings/          # chatgpt-connection, community, subscription-risk-dialog
  common/            # error-boundary, resume_previewer_context, motion-provider,
                     #   motion-features, presence (FadePresence/FadeItem),
                     #   llm-setup-alert, default-badge
lib/
  api/               # backend client (see Data Flow)
  i18n/              # translation engine (see i18n)
  context/           # status-cache, language-context
  motion.ts          # EASE_OUT_EXPO, DURATION, SPRING (the motion vocabulary)
  format-date.ts     # formatDate(value, locale) — the one date formatter
  theme-color.ts     # THEME_COLOR (= ground)
  utils/             # download, html-sanitizer, keyword-matcher, section-helpers
  types/             # template-settings
  config/version.ts  # APP_VERSION / codename
  constants/page-dimensions.ts
hooks/               # use-file-upload, use-regenerate-wizard, use-enrichment-wizard
i18n/config.ts       # locale list + names (NOTE: distinct from lib/i18n)
messages/            # ar/en/es/fr/ja/ko/pt-BR/zh JSON (see i18n)
tests/               # vitest (see Testing)
```

---

## Data Flow (page → hook → lib/api → backend)

All backend calls go through **`lib/api/`** — never call `fetch` to the backend directly from a component.

- `lib/api/client.ts` — single source of truth. Exports `apiFetch / apiPost / apiPatch / apiPut / apiDelete`, `API_URL`, `API_BASE`, `getUploadUrl()`.
  - Base URL: `NEXT_PUBLIC_API_URL` (default `'/'`) → `API_BASE` becomes `/api/v1`. On the **server** a `/`-relative base is rewritten to `${BACKEND_ORIGIN}/api/v1` (`INTERNAL_API_ORIGIN`, default `http://127.0.0.1:8000`, the same origin the proxy uses); browser uses the relative path (proxied by `next.config.ts` rewrites to `BACKEND_ORIGIN`).
  - **Errors:** a failed response becomes `throw await apiError(res, fallback)`: an `ApiError` with `status`, `detail` and `code`. Its message is the server's string `detail` (or a validation list's `msg`s joined), else `fallback`; raw bodies never reach the message. Check status with `err instanceof ApiError && err.status === 404`, never by matching message text. Custom classes (`LlmConfigError`, `FeaturePromptsError`, `DuplicateResumeError`, `ResumeWizardConflictError`, `QueueItemInProgressError`) are built from it where callers branch on them.
  - Default request timeout: the server's own limit for an AI operation, which `fetchSystemStatus` adopts from `GET /status` (`request_timeout_seconds`: 240s, or 300s for a local model); **240_000ms** until the status has loaded. `AbortError` → friendly "Request timed out" message.
- `lib/api/resume.ts` — resumes/jobs: upload, improve / improve.preview / improve.confirm, fetch, list, update (PATCH), PDF URLs + blob download, delete, cover-letter / outreach generate+update, rename, retry-processing, fetch JD, and the tailoring queue (add, list, retry, remove, clear).
- `lib/api/config.ts` — LLM config, `testLlmConnection`, system `/status`, feature flags, prompt config, **feature prompts** (`FeaturePromptsError` for 422 `missing_placeholders`), **per-provider API-key management** (each provider's key persists independently — switching the active provider no longer wipes another's; stored encrypted server-side), language config, `resetDatabase`. `PROVIDER_INFO` lists supported providers + default models.
- `lib/api/enrichment.ts` — AI enrichment (analyze/enhance/apply) and AI regenerate (regenerate/apply-regenerated).
- `lib/api/tracker.ts` — application-tracker CRUD/bulk over `apiFetch/apiPost/apiPatch/apiDelete`: grouped list, detail (JD + resume), manual add, status/position/notes PATCH, bulk move, delete, bulk-delete.
- `lib/api/index.ts` — barrel re-export (note: not everything is re-exported; some functions are imported from `./resume` / `./config` / `./enrichment` directly).

**Contracts:** `lib/api/*` interfaces mirror backend Pydantic schemas. See [front-end-apis.md](../../docs/agent/apis/front-end-apis.md) and [api-flow-maps.md](../../docs/agent/apis/api-flow-maps.md).

**Shared client state (React Context, not a fetch lib):**
- `StatusCacheProvider` (`lib/context/status-cache.tsx`) — caches `/status` (LLM health rechecked every 30 min), with optimistic counter updates. Use `useStatusCache()`.
- `LanguageProvider` (`lib/context/language-context.tsx`) — UI + content language, localStorage + backend sync. Use `useLanguage()`.

> The **tracker board owns its state locally** — `components/tracker/kanban-board.tsx` holds the columns in `useState` and owns the single `@dnd-kit` `DndContext`. There is **no** `TrackerProvider` / tracker context; don't look for one.

---

## i18n — READ THIS BEFORE TOUCHING TRANSLATIONS

Two distinct settings, configured independently in Settings:
- **UI language** — interface text, client-only (`uiLanguage`, localStorage).
- **Content language** — language the LLM writes resumes/cover letters in (`contentLanguage`, persisted to backend).

**Supported locales (source of truth = `i18n/config.ts`):** `en`, `es`, `zh`, `ja`, `pt`, `fr`, `ko`, `ar` — eight (the `pt` file is `messages/pt-BR.json`, imported as `pt`). An Arabic interface reads right to left: `LanguageProvider` sets `<html dir>` from `directionOf(locale)` (`i18n/config.ts`). The `docs/agent/features/i18n.md` table may lag behind; trust the code.

Engine (no external i18n lib, plain JSON):
- `i18n/config.ts` — `locales`, `defaultLocale='en'`, `localeNames`.
- `lib/i18n/messages.ts` — static-imports every locale JSON; the critical types live here.
- `lib/i18n/translations.ts` — `useTranslations()` returns `{ t, messages, locale }`; `t('a.b.c', params)` does dot-path lookup + `{placeholder}` substitution. Missing key returns the key string (no throw).
- `lib/i18n/server.ts` — `translate(locale, key, params)` for server/print pages.

### ⚠️ CRITICAL build-breaking constraint

`lib/i18n/messages.ts`:
```ts
export type Messages = typeof en;                       // shape derived from en.json
const allMessages: Record<Locale, Messages> = { en, es, zh, ja, pt, fr, ko };
```
Because every locale is typed as `Messages` (= the exact shape of `en.json`), **every locale JSON must structurally match `en.json` exactly.** Add a key to `en.json` and the production `tsc` / `next build` FAILS until that same key path exists in `ar`, `es`, `fr`, `ja`, `ko`, `pt-BR`, and `zh`. (A real build break was caused by exactly this.)

**When editing translations:** any key you add/remove/rename in `en.json` MUST be mirrored in all 8 files (`ar`, `en`, `es`, `fr`, `ja`, `ko`, `pt-BR`, `zh`) with identical structure (`scripts/check_locale_parity.py` and `tests/i18n-locale-parity.test.ts` enforce it). `npm run dev` may tolerate drift; the build will not.

The tracker ships a `tracker.*` key tree (`columns`, `modal`, `manualAdd`, `bulk`, `errors`, `scroll`) plus `nav.applicationTracker`, present in all 8 locale files — subject to the same parity rule.

See [i18n.md](../../docs/agent/features/i18n.md), [i18n-preparation.md](../../docs/agent/features/i18n-preparation.md).

---

## Styling — Swiss International Style (MANDATORY)

All UI changes MUST follow the Swiss design system. Pack: [README](../../docs/portable/swiss-design-system/README.md) · [tokens](../../docs/portable/swiss-design-system/tokens.md) · [components](../../docs/portable/swiss-design-system/components.md) · [anti-patterns](../../docs/portable/swiss-design-system/anti-patterns.md) · [layouts](../../docs/portable/swiss-design-system/layouts.md). The rulebook is the pack plus the house conventions it now records; the rationale and decisions are in [the realignment spec](../../docs/superpowers/specs/2026-10-10-swiss-realignment-design.md).

Tailwind v4, configured **in CSS** (`app/(default)/css/globals.css`: hex values on `:root` as `--sw-*`, mapped in `@theme inline`) — there is no `tailwind.config`. PostCSS uses `@tailwindcss/postcss`. Light theme only. Use semantic tokens only; raw hex, `rgba()` and Tailwind palette scales (`blue-700`, `gray-500`) are banned outside `globals.css`.

| Token | Hex | Use |
|-------|-----|-----|
| `ground` | `#D5E7F6` | The page around the frame (`bg-ground` on `<body>` and `PageFrame`); the browser theme colour |
| `canvas` | `#E8F4FC` | Inside the frame: the working surface (`bg-canvas`) |
| `white` | `#FFFFFF` | Elevated surfaces: cards, inputs, dialogs, key faces |
| `ink` / `ink-soft` | `#152641` / `#34445E` | Headings and borders / body text |
| `steel` | `#4F6079` | Secondary text, placeholders. Never on `panel` |
| `paper`, `panel`, `panel-hover` | `#F4F9FD`, `#C4D8EA`, `#B5CBE0` | Sub-panel tint, secondary fills, hover fill |
| `hairline`, `key-edge`, `shade` | `#B9CFE3`, `#7D93B0`, `#8BA3C0` | Dividers in a key row or card; LED rims and a disabled key's border; the plus field and other quiet marks |
| `on` / `on-light` | `#B2EC34` / `#C3F84A` | Lime, always with ink text: a switch that is on (the track runs `on` to `on-light`), a lit LED, a tailored tile's initials, lit readout digits, the running progress step. Lime is on or live; what is done or added is `success` green |
| `display`, `display-text`, `display-ghost` | `#152641`, `#C3F84A`, `#22385C` | Readout window, lit digits (lime), unlit digits |
| `primary` (+`-hover`) | `#136CFC` (`#0A57D6`) | Blue: primary keys, tile highlight, focus, borders. White text on it only; as text it is under 4.5:1 on canvas |
| `primary-text` | `#0A57D6` | Blue text and links (`text-primary-text`, never `text-primary`) |
| `success` (+`-hover`) | `#127E3B` | Signal Green |
| `destructive` (+`-hover`) | `#D61E21` | Alert Red |
| `warning` (+`-hover`) | `#F97316` (`#F26A0E`) | Alert Orange fill. **Ink text only**; use `warning-text` (`#B44F02`) for orange labels and icons |
| `info-tint`, `success-tint`, `warning-tint`, `destructive-tint` | `#EFF6FF`, `#F0FDF4`, `#FFF7ED`, `#FEF2F2` | Hover fills and small tags. Alerts don't use them |
| `highlight`, `overlay` | `#E1FB9F`, `rgb(0 0 0 / 0.5)` | Keyword `<mark>`; dialog backdrop |
| `icon-accent` | `#FF5A1F` | The one orange part some icons carry (`.icon-accent`, written by `npm run icons`); never text or a fill |

Conventions:
- **Geometry:** frames, cards, menus and dialogs are square (`rounded-none`). Alerts and toasts are the one soft card: white, 8px corners, a hairline border and the tone's round mark (`.notice-card` and `.tone-mark` in `hardware.css`; no tint, no coloured border). Keys, key rows, tiles and fields have 3px corners (`--sw-radius-key`), set only in `app/(default)/css/hardware.css`, never with a `rounded-*` utility. **1px ink borders** (`border border-ink`) on controls, fields, cards and dialogs; 2px on emphasised cards.
- **Hardware (v3, 2026-12-14):** `app/(default)/css/hardware.css` holds every raised and recessed part, with its gradient and composite shadow: `.key` (+ `key-primary`, `key-destructive`, `key-success`, `key-warning`, `key-grey`), `.key-row`, `.key-tile`, `.key-chrome`, `.step`, `.switch`, `.knob`, `.chip`, `.notice`, `.notice-card`, `.tone-mark`, `.fader`, `.field`, `.readout`, `.led`, `.bracket`. Components put these classes on; never add a `shadow-*`, `ring-*` or `rounded-*` utility to a key, since a utility would replace its edge or corners. Latched, disabled and pressed looks follow `aria-checked`, `:disabled` and `:active`, so they can't drift from state. A key drawn as a link is excluded from the link colour reset in `globals.css`.
- **Shadows are roles: sharp offsets in translucent ink with a short blur (owner decision, 2026-12-22; never a solid block, never a wide soft glow):** ink at 14 to 36%, the edge fading over 1 to 4px, cast down and to the right. For what floats or presses: `shadow-sw-sm` controls (via `Button`/`buttonClass`) · `shadow-sw-default` dropdown menus, listboxes, popovers, toasts · `shadow-sw-lg` dialogs and `PageFrame` · `shadow-sw-xl` home hero frame only. For what is nested: `shadow-sw-nested` (4px, the faint one) on every card, alert, panel, box or section inside a `PageFrame` or a dialog (choice cards, stat boxes, form section boxes, toggle cards, tracker cards, and the resume and cover-letter sheets, whose edge the trim marks carry). Nothing nested takes a floating shadow, and sibling boxes match, so a neighbour with no shadow gets the nested one too. `Card variant="raised"` and `ToggleSwitch variant="card"` already use it. No `shadow-md`, no `shadow-[…]`. Buttons are raised keys (`Button`/`buttonClass`): they stand on a sharp 3px under-edge, go 2px down at once when pressed and take 100ms to come back; the key's composite shadow lives in `hardware.css`, not in a token. `tests/swiss-shadows.test.ts` pins the five tokens.
- **Fonts, as rendered:** `font-sans` is Helvetica/Arial (body, `ink-soft`); `font-mono` is the label-face role and resolves to Space Grotesk, which is *not* a monospace; `font-serif` is Tailwind's default stack. No Geist. Type floor is `text-xs`; page H1 is `text-4xl md:text-5xl` serif bold uppercase; section headers are sentence case.
- **Spacing:** 4px scale: `1, 2, 3, 4, 6, 8, 12, 16`. No `5, 7, 9, 10, 11, 14`, no half-steps outside `components/ui/**`.
- **Selection is ink, blue is action, lime is on:** a selected segment or key is latched down in ink with white text; a switch that is on is the lime track with ink text (`ToggleSwitch`). Colour direction B, "Cassette" (owner pick, 2026-12-14), built on the owner's palette (`#136CFC`, `#152641`, `#C3F84A`, `#E8F4FC`): lime also lights LEDs and readout digits, and a tailored tile's initials are lime or navy, picked by resume id (masters keep blue). No stripe bands anywhere (owner ruling). `SegmentedControl` variants: `fill` (separate keys), `row` (one key bar), `tile` (keycaps), `steps` (a level meter).
- **Clickable tile highlight (owner decision, round 2):** a dashboard tile highlights on hover and keyboard focus with a full `bg-primary` fill and white text, and **no ink outline**. Keyboard focus keeps the fill and adds a 2px inset white ring (`focus-visible:ring-2 ring-inset ring-white`). It replaces the earlier white-lift tile treatment.
- **ui-sdk sits behind `components/ui`:** it is the only component toolkit (no shadcn, no Base UI). Only `components/ui/*` wrappers import `@ui-sdk/react/*`; pages and features import the wrapper. See the ui-sdk note in the root `AGENTS.md`.
- **ui-sdk's runtime is about 16 KB gzip of first-load JS** on a route that doesn't already load it up front. Only /settings does (its Tabs); /builder loads its resizable split after paint. So a ui-sdk wrapper goes up front only on /settings, and everywhere else behind a lazy boundary (`next/dynamic`, a dialog loaded when opened). Check `npm run report:first-load` by route name after each one. `Dropdown` and `Hint` paint a native control first (a select, a `title`) and swap in ui-sdk's Select and Tooltip after paint, waiting while focus is inside. A hint on an icon button is `<Hint label={…}>` around it, never a bare `title`.
- **Use the primitives** in `components/ui/**` and don't restyle them at call sites. A `<Link>` that looks like a button takes `buttonClass({ variant, size })`, never a `<Button>` inside a `<Link>`. Pages use `PageFrame` (`width`: `narrow` = `max-w-4xl` for single-column form pages, `default` = `max-w-[86rem]`, `wide` = `max-w-[104rem]`; it stands on the plus field unless `ground="none"`; no crop marks, and no grid behind the resume sheet) + `PageHeader` (builder and tracker use a compact single-row header on purpose); alerts are `Alert`; an outcome the user doesn't act on ("Resume downloaded") is a toast: `toast.success(…)` imported from `components/ui/toast` (it loads sonner on the first toast, keeping it out of first-load JS), never from `sonner`, so toasts have one home (the mounted `Toaster` styles every toast in the shared sonner instance; a second `<Toaster />` from `sonner` would add another stack in sonner's default look). Choices and retryable errors stay `ConfirmDialog`; persistent status is `StatusIndicator` (`SpinnerGap` only for work in flight); panels open with `PanelHeader`; empty lists use `EmptyState`. Dates go through `formatDate(value, locale)`.
- **Focus:** keys, key rows, tiles and switches `focus-visible:outline-2 outline-offset-2 outline-primary` (a ring is a box-shadow and would replace a key's edge); other controls `focus-visible:ring-2 ring-primary ring-offset-2 ring-offset-canvas`; fields `focus-visible:border-primary ring-1 ring-primary`. Never a bare `focus:`.
- **Right to left:** write start and end, never left and right: `ms`/`me`, `ps`/`pe`, `start-`/`end-`, `text-start`/`text-end`, `border-s`/`border-e`, and `inset-inline-*` in CSS (the guard's `physical-side` rule flags the rest). What pictures the printed sheet stays left to right (`dir="ltr"`): the resume root, the cover-letter preview, the template thumbnails; the PDFs are never mirrored. Arrow keys along a row go through `inlineStep` (`lib/utils/keyboard.ts`), so ArrowLeft moves forward right to left. An icon that points along the line is marked `rtl` in `scripts/icon-set.mjs`, which writes `data-rtl-mirror`; anything with that attribute flips by CSS (`EmptyState`'s arrow field too). A caret drawn by rotating `CaretDown` adds `rtl:rotate-90` to its `-rotate-90`. Shadows and the press-in are lighting, so they don't mirror. Resume text is often in another language than the interface, so `Input` and `Textarea` set `unicode-bidi: plaintext`: each line takes its own text's direction and an empty field the page's (`dir="auto"` would read an empty field as left to right and push an Arabic placeholder left). The rich-text editor is `dir="auto"`.
- **Legacy names:** don't use the shadcn-era `bg-background`, `steel-grey`, `paper-tint`, `muted-foreground`, `secondary`, `muted`; the guard's `legacy-token` rule flags them (renames are in the pack's anti-patterns).

**Swiss guard.** Run `npm run guard -- <path>` on what you touched; it prints `file:line [rule]` with a fix hint. `tests/swiss-guard.test.ts` ratchets the counts in `tests/swiss-guard.allowlist.json`: it fails when a count rises (new drift) and when one falls without the allowlist being lowered. Lower the allowlist with `npm run guard:update`, which refuses increases. Fix drift; never raise the allowlist. `components/resume/**` and `app/print/**` are out of its scope.

**Motion.** `import { m } from 'motion/react'` only; `LazyMotion` runs in `strict` mode, so `motion.*` throws and the guard's `motion-import` rule flags it (never import `framer-motion` directly; see the alias gotcha below). `MotionProvider` lives in `app/(default)/layout.tsx` and never in `app/print/**`. Use `FadePresence` and `FadeItem` (`components/common/presence.tsx`) for alerts and list items; an `Alert` slides in by itself (`.notice`), so wrap it in `FadePresence` only when it also goes away. `Dialog` animates itself, and `Dropdown`'s list fades with CSS. Take durations, the curve and the spring from `lib/motion.ts`. Motion is feedback only: press-in on hover, `transform`/`opacity` for presence, surfaces snap, no `transition-all`, no `layout`. There are two exceptions, both stopped by reduced motion: the dashboard Tailor button's soft white sheen (`.key-chrome`, every 8s, under the label, no glow; owner call, 2026-12-22), and the glimmer on the chosen option (owner call, 2026-12-18): a latched key, or a key row's chosen option, has a band of light sweep across it every 4s on `ease-in-out` (`hardware.css`). Read reduced motion with `useReducedMotion()`, never raw `matchMedia`. The home hero entrance is plain CSS (`.hero-enter`).

Resume render templates have their own CSS modules in `components/resume/styles/` (`_tokens.css`, `swiss-single`, `swiss-two-column`, `modern`, `modern-two-column`). Template types/settings: `lib/types/template-settings.ts`. The Serif/Sans/Mono choices render in Noto Serif, Noto Sans and Noto Sans Mono, loaded by `components/dashboard/resume-component.tsx` from static `@fontsource/*` files so the preview and the PDF use the same fonts, never OS fonts; keep them static (Chromium writes variable fonts into PDFs as Type 3 fonts with uneven letter spacing). See [resume-templates.md](../../docs/agent/features/resume-templates.md), [template-system.md](../../docs/agent/design/template-system.md), [pdf-template-guide.md](../../docs/agent/design/pdf-template-guide.md), [adding-resume-templates.md](../../docs/agent/features/adding-resume-templates.md).

---

## Essential Commands

```bash
# from apps/frontend
npm install
npm run dev       # next dev --turbopack (:3000)
npm run build     # next build  (runs tsc — i18n shape drift fails HERE)
npm run start
npm run lint      # oxlint + oxfmt --check (JS/TS files)
npm run typecheck # tsc --noEmit
npx oxfmt <files> # format only the files you changed
npm run format    # oxfmt on EVERY supported file, incl. JSON and Markdown — don't use it for a change
npm run test      # vitest run (includes the Swiss guard and contrast tests)
npm run test:e2e  # Playwright browser specs in e2e/: ONLY by hand, after the owner approves
npm run guard     # Swiss drift report; `npm run guard -- <path>` to filter
npm run guard:update  # lower the guard allowlist (refuses increases)
npm run icons     # write components/ui/icons for the icons the app imports
npm run report:first-load  # first-load JS per route, after a build
```

Backend must run separately on :8000 (see root CLAUDE.md). Frontend proxies `/api/*`, `/docs`, `/redoc`, `/openapi.json` to `BACKEND_ORIGIN` via `next.config.ts` rewrites. **Do not create `app/api/` routes** — filesystem routes shadow the proxy.

---

## Non-Negotiable Frontend Rules

1. All UI MUST follow Swiss International Style (links above). `rounded-none`, 1px ink borders, sharp translucent shadows by role, semantic tokens, shared primitives, and a clean `npm run guard -- <path>` on what you touched.
2. Run `npm run lint` before committing frontend changes, and format only the files you changed with `npx oxfmt <files>`. Never run `npm run format` for a change: bare `oxfmt` rewrites every supported file (JSON and Markdown too, which `lint` doesn't even check), so files you never touched end up in your diff.
3. Any `en.json` key change MUST be mirrored across all 8 locale files (see i18n) or the build breaks.
4. **Textarea Enter-key pattern** — confirmed in code (e.g. `app/(default)/tailor/page.tsx`): when a textarea sits inside a dialog/form that submits on Enter, stop propagation:
   ```tsx
   const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
     if (e.key === 'Enter') e.stopPropagation();
   };
   ```
5. All backend access via `lib/api/*` (never raw `fetch` to the backend in components).
6. Sanitize user/LLM HTML with `sanitizeHtml` (`lib/utils/html-sanitizer.ts`, DOMPurify, whitelist `strong/em/u/a`) before `dangerouslySetInnerHTML`.
7. Next.js perf patterns are required reading: [nextjs-performance pack](../../docs/portable/nextjs-performance/README.md) + [checklist](../../docs/portable/nextjs-performance/checklist.md).

---

## Key Gotchas

- **Resume templates repeat their markup on purpose:** each template in `components/resume/` carries its own full section rendering, so blocks of it look duplicated across templates. That is by design (owner decision). Don't extract shared components or "deduplicate" them, even when a code-quality tool flags it.
- **Photo CVs:** every template takes a `photo` prop (a data URL from `GET /resumes/{id}/photo`, never part of `ResumeData`) and shows it with `ResumePhoto` plus `photoHeaderClass(photo, centred)` from `components/resume/resume-photo.tsx`, which put it in the header's top corner at 35:45 and make room for it: right by default, left when the settings' `photoSide` says so (the resume root's `data-photo-side`, read by `_base.module.css`). A new template does the same; `tests/resume-photo-templates.test.tsx` checks every template in `TEMPLATE_OPTIONS`.
- **In a resume template, space a flex column's items with `gap`, never margins:** Chromium mis-paginates a flex column whose items have margins. When an item's bottom margin crosses the page end, the PDF moves the whole section to the next page and leaves a blank gap. So `.resume-items` (`_base.module.css`), deedy's `.entries`, and the two-column templates' `.mainColumn`/`.sidebarColumn` zero their children's margins and widen the gap to match. Test: `apps/backend/tests/integration/test_pdf_page_breaks.py`.
- **Icons are the v3 set (owner decision, 2026-12-14): solid shapes on a 24 grid after a Braun icon sheet**, drawn in `scripts/icon-set.mjs` with the helpers in `scripts/icon-geometry.mjs` (rect, circle, line, polyline, arc bands; `cut()` makes a hole, which shows whatever is behind the icon). A few carry one orange part (`.icon-accent`, the `icon-accent` token): the live item of a queue, Follow's plus. Import each icon from its own file, `import { ArrowLeft } from '@/components/ui/icons/arrow-left';` (the file is the export's name in kebab case: `FileIcon` from `…/file-icon`). `ICONS` in the set maps each file to a drawing; several files can share one, and `mirror` flips one. After importing a new icon, add its line to `ICONS` (and a drawing if none fits) and run `npm run icons` (it writes the file, removes unused ones, and fails on a missing drawing or a path that doesn't match the name). `tests/icons.test.tsx` fails while the folder is out of date, and checks every drawing's compiled fill against painting its shapes in order (a hole over two overlapping solids would stay filled). They work in server and client components. Don't add an index that re-exports them, and don't bring back `@phosphor-icons/react`: Turbopack puts every module behind an index on every route (measured: about 14 KB gzip per route). The guard's `lucide-import` rule flags `lucide-react` everywhere except `components/resume/**`: the printed templates still use `lucide-react` (and keep it in the bundle). Brand marks (AI providers, LinkedIn, GitHub, Discord) are `<BrandIcon name="…" />` from `components/ui/brand-icon.tsx`, never drawn into the icon set.
- **The AI-call timeout comes from the backend** (`apiFetch` default: `GET /status` `request_timeout_seconds`, 240s until it loads). Don't pass a shorter one for improve/regenerate flows, and don't add a frontend setting that has to match the backend. The proxy's `proxyTimeout` (`next.config.ts`) is fixed at the backend's 30-minute upper bound so it is never the first to give up.
- **`print/*` pages are server components** that read template settings from `searchParams` and call the backend via internal origin — keep them server-side.
- Two i18n locations exist: `i18n/` (config) and `lib/i18n/` (engine). Don't confuse them.
- **`motion/react` is aliased to `framer-motion` for Turbopack** (`turbopack.resolveAlias` in `next.config.ts`). Without it `import { m } from 'motion/react'` pulls in most of framer-motion and defeats `LazyMotion`'s lazy chunk (about +43 KB gzip per product route). Keep the alias, and keep `framer-motion` and `motion` pinned together. Details and the budget (250 KB gzip per route; every route is under it, /builder by about 0.9 KB after the v3 icon set (2026-12-14), so new builder code goes behind a lazy boundary; `messages/en.json` is in the chunk every route loads, so each new English string counts against /builder too) are in [first-load-js.md](../../docs/agent/architecture/first-load-js.md).
- **Linting is Oxlint** (`.oxlintrc.json`, migrated from the old `eslint-config-next` setup: Next.js core-web-vitals, React/React Compiler hooks rules, jsx-a11y subset, TypeScript recommended). Only listed rules run (`correctness` category off). `react/set-state-in-effect` stays off (existing effects sync props/DOM measurements). Formatting is Oxfmt (`.oxfmtrc.json`, migrated from Prettier with the same options except `endOfLine`, now `lf`; import and Tailwind class sorting off) and is enforced by the `oxfmt --check` half of `npm run lint`. Oxlint honours `eslint-disable` comments; new ones use `oxlint-disable-next-line <rule> -- <reason>` (three intentional `new Date()` render reads carry `react/purity` disables).

---

## Testing

`vitest` (jsdom) + Testing Library. Config `vitest.config.ts`, setup `vitest.setup.ts` (auto-cleanup; a global mock of `motion/react` that renders `m.*` as plain DOM and presence as a passthrough, so tests see the final state immediately; and `ConfirmDialog` swapped for its loaded dialog, so a confirm opens in the same render as the click. A confirm is ui-sdk's AlertDialog: query it with `getByRole('alertdialog')`. `tests/confirm-dialog-loading.test.tsx` covers the real lazy shell; likewise `Dropdown` is its loaded form, ui-sdk's Select, so query a select as `getByRole('combobox', { name: label })` and read its value as its text. `tests/dropdown-loading.test.tsx` covers the native select it paints first, and `e2e/select.spec.ts` its layout and colours. `Hint` is likewise its loaded form, ui-sdk's Tooltip, so find a hinted icon button by its name (`getByRole('button', { name })`), not `getByTitle`; `tests/hint-loading.test.tsx` covers the native title it paints first. ui-sdk tells a Tab from a click only from a tick after the first tooltip mounts, so a spec that opens one by keyboard waits a tick first, as `tests/tooltip.test.tsx` does). Run `npm run test` (or `./node_modules/.bin/vitest run`). **Tests are in scope** (see [testing-strategy.md](../../docs/agent/testing-strategy.md)); keep them deterministic and anti-theater (a test must fail when its target breaks).

Specs (`tests/`):
- **i18n** — `i18n-utils.test.ts` (`getNestedValue` dot-path + `applyParams` substitution), `i18n-locale-parity.test.ts` (every `messages/*.json` must structurally match `en.json` — the in-suite guard for the build break).
- **lib/utils** — `keyword-matcher.test.ts`, `section-helpers.test.ts`, `html-sanitizer.test.ts` (XSS whitelist), `download-utils.test.ts`.
- **lib/api** — `api-client.test.ts` (URL resolution, timeout/AbortError; `fetch` stubbed).
- **components** — `diff-preview-modal.test.tsx`, `regenerate-wizard.test.tsx`, plus behaviour specs for the shared primitives: `dialog`, `dropdown`, `segmented-control`, `toggle-tabs`, `button`, `card`, `alert-status`, `panel-empty`, `page-frame`, `presence`, `reduced-motion`.
- **icons** — `brand-icon.test.tsx` (every mark is single-colour `currentColor`), `builder-brand-marks.test.tsx` (the outreach preview shows LinkedIn and the project form GitHub as brand marks).
- **Swiss design** — `swiss-guard.test.ts` (the count ratchet over `tests/swiss-guard.allowlist.json`), `swiss-guard-rules.test.ts` (every rule flags what it should and allows what it should), `swiss-contrast.test.ts` (parses the `--sw-*` hex from `globals.css` and asserts WCAG 2.2 AA for every text and text-on-fill pairing, 3:1 for meaningful graphics, and that `THEME_COLOR` equals `ground`), `swiss-shadows.test.ts` (parses the `--shadow-sw-*` tokens: exactly five, each blurred by at most 36px in ink at 14 to 36%, wider from `nested` up to `xl`, and no solid `--sw-shade` block under a part in `hardware.css`). Changing a token so a pairing falls below its threshold, or turning a shadow into a solid block, fails the test.

Pure logic (i18n, utils, api) is tested directly with stubbed `fetch`/`t`; component specs render via Testing Library. Page specs (`builder.flow`, `builder.identity`, `builder.agent`) render the real route inside its real layout with MSW answering the network (`tests/support/builder-page.tsx`, `tests/support/msw.ts`); only `next/navigation` is mocked. The locale-parity spec mirrors `scripts/check_locale_parity.py` (which the pre-push hook also runs without Node). The local `pre-push` gate runs this vitest suite too when Node is available — `git config core.hooksPath .githooks`; see [`.githooks/README.md`](../../.githooks/README.md).

**Browser specs (`e2e/`, Playwright).** For what jsdom can't show: focus, the top layer, inertness, real pointer hits, pixels. `Dialog` is a native modal `<dialog>`, and jsdom has no `showModal()` (`vitest.setup.ts` polyfills only `open`), so `e2e/dialog.spec.ts` is its contract. Run `npm run test:e2e` **only by hand, after the owner approves**. It is never in the pre-push hook. The specs stub every `/api/v1` call and point the backend at a closed port, but the rule holds anyway. Stop any other `next dev` first (both use `.next`). Screenshot baselines are per platform (`*-chromium-darwin.png`).

---

## Documentation by Task

| Task | Docs |
|------|------|
| Frontend architecture / user flow | [frontend-architecture.md](../../docs/agent/architecture/frontend-architecture.md), [frontend-workflow.md](../../docs/agent/architecture/frontend-workflow.md) |
| Coding conventions | [coding-standards.md](../../docs/agent/coding-standards.md) |
| API contracts | [front-end-apis.md](../../docs/agent/apis/front-end-apis.md), [api-flow-maps.md](../../docs/agent/apis/api-flow-maps.md) |
| Scope / principles / process | [scope-and-principles.md](../../docs/agent/scope-and-principles.md), [workflow.md](../../docs/agent/workflow.md) |
| Swiss design system (MANDATORY) | [pack README](../../docs/portable/swiss-design-system/README.md), [tokens](../../docs/portable/swiss-design-system/tokens.md), [components](../../docs/portable/swiss-design-system/components.md), [anti-patterns](../../docs/portable/swiss-design-system/anti-patterns.md), [layouts](../../docs/portable/swiss-design-system/layouts.md) |
| Swiss realignment (decisions, tokens, phases) | [swiss-realignment-design.md](../../docs/superpowers/specs/2026-10-10-swiss-realignment-design.md) |
| First-load JS budget and the Motion alias | [first-load-js.md](../../docs/agent/architecture/first-load-js.md) |
| Next.js performance (REQUIRED) | [pack README](../../docs/portable/nextjs-performance/README.md), [checklist](../../docs/portable/nextjs-performance/checklist.md) |
| i18n | [i18n.md](../../docs/agent/features/i18n.md), [i18n-preparation.md](../../docs/agent/features/i18n-preparation.md) |
| Resume templates / PDF | [resume-templates.md](../../docs/agent/features/resume-templates.md), [template-system.md](../../docs/agent/design/template-system.md), [pdf-template-guide.md](../../docs/agent/design/pdf-template-guide.md), [adding-resume-templates.md](../../docs/agent/features/adding-resume-templates.md) |
| Custom sections | [custom-sections.md](../../docs/agent/features/custom-sections.md) |
| AI enrichment | [enrichment.md](../../docs/agent/features/enrichment.md) |
| JD matching | [jd-match.md](../../docs/agent/features/jd-match.md) |

---

## Out of Scope (do not modify without explicit request)

- `.github/workflows/`, CI/CD, Docker behavior
- Existing tests (no removal/disabling)
- `next.config.ts` rewrites / proxy behavior unless the task is about it
