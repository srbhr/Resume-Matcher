# Resume Matcher frontend

Read the [shared project rules](../../AGENTS.md#project-rules) and [component toolkit instructions](../../AGENTS.md#ui-sdk-frontend-components) first. Use [PRODUCT.md](../../PRODUCT.md) for product goals and [DESIGN.md](../../DESIGN.md) for the Swiss design system. Paths and commands below are relative to `apps/frontend`.

The app uses Next.js App Router with Turbopack, React, strict TypeScript and Tailwind CSS v4. The [TypeScript config](tsconfig.json) maps `@/*` to this directory. Check [package.json](package.json) for dependency versions and scripts. Use the Node version in [the root .nvmrc](../../.nvmrc). After `npm install`, consult the matching Next.js guides in `node_modules/next/dist/docs/` before changing framework behavior.

## Routes and state

The [root layout](app/layout.tsx) loads fonts, the theme color and global CSS. The [default layout](app/%28default%29/layout.tsx) nests `StatusCacheProvider`, `LanguageProvider`, `ResumePreviewProvider`, `LocalizedErrorBoundary` and `MotionProvider`, in that order. `LazyToaster` sits inside the language provider. Keep print routes outside this group.

| Route | Page component | Responsibility |
|---|---|---|
| `/` | [Server](app/%28default%29/page.tsx) | Landing page with the client-side [Hero](components/home/hero.tsx) |
| `/dashboard` | [Client](app/%28default%29/dashboard/page.tsx) | List resumes, upload a master or start the wizard, retry processing and delete |
| `/resume-wizard` | [Server](app/%28default%29/resume-wizard/page.tsx) | Render the interactive [ResumeWizardPage](components/resume-wizard/resume-wizard-page.tsx) to create a master |
| `/builder` | [Client](app/%28default%29/builder/page.tsx) | Pass agent mode to [ResumeBuilder](components/builder/resume-builder.tsx) for editing, templates, previews and extra documents |
| `/tailor` | [Client](app/%28default%29/tailor/page.tsx) | Select a master, submit a job description, review a preview and confirm |
| `/queue` | [Client](app/%28default%29/queue/page.tsx) | Add, monitor and retry jobs processed one at a time by the backend |
| `/tracker` | [Server](app/%28default%29/tracker/page.tsx) | Wrap the interactive [KanbanBoard](components/tracker/kanban-board.tsx) in a wide frame |
| `/settings` | [Client](app/%28default%29/settings/page.tsx) | Configure providers, keys, features, prompts and languages, or reset data |
| `/resumes/[id]` | [Client](app/%28default%29/resumes/%5Bid%5D/page.tsx) | View, rename, enrich and download a resume |
| `/print/resumes/[id]` | [Server](app/print/resumes/%5Bid%5D/page.tsx) | Render a saved resume or a draft for Chromium |
| `/print/cover-letter/[id]` | [Server](app/print/cover-letter/%5Bid%5D/page.tsx) | Render a cover letter for Chromium |

- Read system status through [useStatusCache](lib/context/status-cache.tsx). The cache also updates resume counters and checks model health periodically.
- The [preview context](components/common/resume_previewer_context.tsx) holds shared resume state. The [tailoring run](lib/tailor/run.ts) lives in tab memory. Leaving the page preserves the current run and review choices. Reloading the tab clears them.
- The tracker board owns the columns and its single dnd-kit `DndContext`. Keep move calculations in [planMove](components/tracker/reorder.ts) and status keys in the [tracker client](lib/api/tracker.ts). Translate labels separately.

## Backend calls

Run the backend separately on port 8000 and start the frontend with `npm run dev` on port 3000. The [Next.js rewrites](next.config.ts) proxy `/api/*`, `/auth/callback`, `/docs`, `/redoc` and `/openapi.json` to `BACKEND_ORIGIN`. Avoid `app/api/` routes because they shadow the proxy. Change rewrites only when the task calls for it.

Use [lib/api/client.ts](lib/api/client.ts) and the feature clients for browser calls. With the default `NEXT_PUBLIC_API_URL` of `/`, the browser uses `/api/v1`. Server-side code resolves that path against `BACKEND_ORIGIN`, which defaults to `http://127.0.0.1:8000`. The print pages fetch directly with `API_BASE` on the server.

| Task | Starting points |
|---|---|
| Resume, job, review, queue, photos and PDF | [Resume API](lib/api/resume.ts), [progress](lib/api/progress.ts), [resume router](../backend/app/routers/resumes.py), [job and queue router](../backend/app/routers/jobs.py) |
| Provider settings, feature flags and language | [Config API](lib/api/config.ts), [ChatGPT sign-in](lib/api/chatgpt.ts). Saving provider keys uses `POST /config/api-keys` under the API base. |
| Guided resume creation and AI edits | [Wizard](lib/api/resume-wizard.ts), [enrichment and regeneration](lib/api/enrichment.ts), [writing](lib/api/writing.ts), [ATS parse check](lib/api/ats.ts) |
| Application tracking and follow-up | [Tracker API](lib/api/tracker.ts), [applications router](../backend/app/routers/applications.py) |

Keep request and response types aligned with the [backend guide](../backend/AGENTS.md) and [API contract tests](tests/api-contract.test.ts). `apiFetch` returns a response. On failure, use `throw await apiError(res, fallback)`. Branch on `ApiError.status` or `.code` and preserve typed errors where callers handle them. Never expose a raw response body in a user message.

Let `fetchSystemStatus` adopt `request_timeout_seconds` from `GET /status`. Preserve caller cancellation separately from timeout errors. Avoid shorter timeouts for AI operations. The proxy allows the backend's 30-minute maximum.

### Tailor review

Keep the master ID and job ID from the preview together with the latest preview ID and payload. Applying keywords returns a new preview. Confirm that payload unchanged and send the user's choices separately in `rejected_changes`. The master picker may have changed since preview. Retry a save with the same selection.

The [review dialog](components/tailor/diff-preview-modal.tsx) keeps changes by default. [canUndo and changeUnitKeys](lib/tailor/change-units.ts) allow Undo for the summary, added skills and work, education or project descriptions. Related moves in one list share an Undo action. Match the [backend review logic](../backend/app/services/change_review.py) and preserve choices across navigation and keyword updates. See the [Undo tests](tests/diff-preview-modal-undo.test.tsx) and [background run tests](tests/tailor-background.test.tsx).

## Languages and keyboard input

- [LanguageProvider](lib/context/language-context.tsx) stores the interface language in local storage and updates the document's `lang` and `dir`. The writing language is a separate preference cached locally and synchronized with the backend.
- [Locale configuration](i18n/config.ts) defines `en`, `es`, `zh`, `ja`, `pt`, `fr`, `ko` and `ar`. The `pt` key loads [pt-BR.json](messages/pt-BR.json). Mirror every added, renamed or removed key from [en.json](messages/en.json) in all other locale files, including [ar.json](messages/ar.json). Keep placeholders consistent.
- Use [useTranslations](lib/i18n/translations.ts) in client components. [Client messages](lib/i18n/client-messages.ts) ship English immediately and load other locales on demand. Keep the full [typed message table](lib/i18n/messages.ts) for tests and [server translation](lib/i18n/server.ts). Missing keys can break typechecking. The [parity test](tests/i18n-locale-parity.test.ts) also catches extra keys.
- Arabic mirrors the interface. Use logical start/end utilities, [inlineStep](lib/utils/keyboard.ts) for horizontal arrow keys and `data-rtl-mirror` for directional icons. Keep resume sheets, cover-letter previews and template thumbnails left to right. Preserve `unicode-bidi: plaintext` on inputs and textareas.
- When a parent handles Enter, stop Enter propagation inside the textarea so the user can insert a newline. Follow [JobInput](components/jobs/job-input.tsx). Check `isImeComposing` before treating Enter or Escape as a submit or cancel shortcut.

## Styling

Use [globals.css](app/%28default%29/css/globals.css) for the Tailwind theme, semantic tokens, layer order and ui-sdk variables. [hardware.css](app/%28default%29/css/hardware.css) owns the surfaces, corners, pressed states and lighting of keys, tiles, fields, switches and readouts. Keep the light theme. Avoid raw color values, palette utilities, stripe bands and custom shadows in components.

### Layout and controls

- Prefer [PageFrame](components/ui/page-frame.tsx) with `PageHeader`. Widths are `card` (42rem, used by Tailor), `narrow` (`max-w-4xl`), `default` (86rem) and `wide` (104rem). Home and Builder have custom shells. Tailor, Queue and Settings use compact header rows.
- Keep frames, cards, menus and dialogs square. Use the role-based shadows in the theme. Reserve `shadow-sw-xl` for the Home hero and `shadow-sw-lg` for dialogs and page frames. Use `shadow-sw-nested` for boxes inside a frame or dialog. The default [Card](components/ui/card.tsx) uses canvas. Choose `variant="raised"` for the white bordered card with a nested shadow.
- Use `font-serif` for headings, `font-sans` for body text and `font-mono` for labels and keys. The label role renders in Space Grotesk. Keep type at least `text-xs` and use spacing steps `1 2 3 4 6 8 12 16` outside shared primitives.
- Use blue for the primary action and focus, `primary-text` for blue text, ink for selected segments, lime for active or running states and `success` for completed states. Use ink on warning fills and `warning-text` for orange text. Keep steel off panel backgrounds.
- The primary [Button](components/ui/button.tsx) uses `variant="default"`. Use `buttonClass` on links instead of nesting a button. Keep the key's own shadow and radius. Use a visible focus outline on keys. A dashboard tile fills blue on hover and focus, with a white inset ring for keyboard focus.
- [SegmentedControl](components/ui/segmented-control.tsx) supports `fill`, `row`, `tile`, `steps` and `scale`. Use `scale` for the labels around the tailoring intensity knob. Use [Hint](components/ui/hint.tsx) on icon buttons and give each an accessible name.
- Use `Alert` for inline feedback, `ConfirmDialog` for choices or retryable failures and [toast](components/ui/toast.ts) for outcomes requiring no action. Keep the single shared toaster. Use `StatusIndicator`, `PanelHeader`, `EmptyState` and [formatDate](lib/format-date.ts) for their respective roles.
- Reuse an existing primitive in `components/ui/`. For a new component, follow the [root ui-sdk instructions](../../AGENTS.md) and wrap it once. Only wrappers import ui-sdk or [ui-sdk.css](components/ui/ui-sdk.css). Keep `web.css` out of global CSS. The [boundary test](tests/ui-sdk-boundary.test.ts) checks imports in app, components, hooks and lib. Do not add shadcn/ui or Base UI.

### Icons, motion and first-load cost

- Import each icon directly, for example `import { ArrowLeft } from '@/components/ui/icons/arrow-left'`. Add new mappings and drawings to [icon-set.mjs](scripts/icon-set.mjs), mark directional icons with `rtl`, then run `npm run icons`. The generator removes unused icons. Check the diff and [icon tests](tests/icons.test.tsx). Avoid barrels and Phosphor imports. Keep Lucide in resume templates and use [BrandIcon](components/ui/brand-icon.tsx) for brand marks.
- Use `import { m } from 'motion/react'` with the strict [MotionProvider](components/common/motion-provider.tsx). Preserve the Turbopack alias to `framer-motion` and keep both packages pinned together. Avoid direct `framer-motion` imports, `motion.*`, layout animation and `transition-all`.
- Use [FadePresence and FadeItem](components/common/presence.tsx) for entry and exit, [motion constants](lib/motion.ts) for timing and `useReducedMotion()` for preferences. Animate transform and opacity. The Home hero enters with CSS and links directly to Dashboard. The dashboard Tailor sheen and selected-option glimmer stop with reduced motion.
- Keep first-load JavaScript under **250 KB gzip per route**. Run `npm run build` followed by `npm run report:first-load` and compare the affected routes. Measure again after new imports or English strings. The [report](scripts/first-load-report.mjs) rounds results to one decimal place.
- Keep new ui-sdk imports lazy outside Settings. The Builder split loads after paint. [Dropdown](components/ui/dropdown.tsx) and [Hint](components/ui/hint.tsx) render native fallbacks before loading the enhanced controls. Preserve focus during the swap.

## Resume templates and PDF

- [Resume](components/dashboard/resume-component.tsx) selects the template for preview and print. Register templates in [template settings](lib/types/template-settings.ts) and the renderer. Keep each template's section markup independent even when it resembles another template. Use [section helpers](lib/utils/section-helpers.ts) for section data and the [shared base CSS](components/resume/styles/_base.module.css) for common layout.
- Keep static Fontsource Noto Serif, Sans and Mono files so the preview and Chromium share font metrics. Variable replacements can introduce uneven letter spacing in extracted PDF text. The browser can fall back to the default template if a lazy import fails. Let the server fail the export instead of silently printing the wrong layout.
- Use `gap` for flex-column spacing. Child margins at page boundaries can push a whole section onto the next page. Check [preview pagination](components/preview/use-pagination.ts) and [PDF page-break tests](../backend/tests/integration/test_pdf_page_breaks.py). The PDF adds a [running header](lib/print/running-header.ts) after page one. The preview shows page numbers below the sheets.
- Fetch a photo separately from `ResumeData` and pass the data URL as `photo`. Use [ResumePhoto and photoHeaderClass](components/resume/resume-photo.tsx) to reserve space on the configured side. The [photo tests](tests/resume-photo-templates.test.tsx) check every template.
- Render user or model HTML through [SafeHtml](components/resume/safe-html.tsx) or [sanitizeHtml](lib/utils/html-sanitizer.ts) before using `dangerouslySetInnerHTML`. Allowed tags are `strong`, `em`, `u` and `a`.

## Verification

Run `npm run lint`, `npm run typecheck` and `npm run test` before committing frontend changes. Format only changed files with `npx oxfmt <files>`. Never run `npm run format`: it rewrites every supported file, including JSON and Markdown.

- For UI changes run `npm run guard -- <path>`. The [Swiss guard](scripts/swiss-guard.mjs) scans TSX under app and components, excluding `app/print/` and `components/resume/`. The [guard test](tests/swiss-guard.test.ts) checks the allowlist in both directions. Use `npm run guard:update` only to lower counts. Review untested combinations separately from the [contrast pairs](tests/swiss-contrast.test.ts) and [shadow ranges](tests/swiss-shadows.test.ts).
- [Vitest setup](vitest.setup.ts) mocks Motion and loads the interactive versions of `ConfirmDialog`, `Dropdown` and `Hint` immediately. Query by role and accessible name, including `alertdialog` and `combobox`. The [confirmation](tests/confirm-dialog-loading.test.tsx), [dropdown](tests/dropdown-loading.test.tsx) and [hint](tests/hint-loading.test.tsx) loading tests exercise the actual lazy paths.
- For page tests, follow the [Builder fixture](tests/support/builder-page.tsx) and [MSW setup](tests/support/msw.ts) to exercise the route, layout and providers without a live backend.
- Use [Playwright](playwright.config.ts) for real focus, top-layer behavior, pointer interactions and screenshots. Run `npm run test:e2e` manually with owner approval in a checkout where no other `next dev` is using `.next`. Browser tests stay outside the [pre-push hook](../../.githooks/pre-push).

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->
