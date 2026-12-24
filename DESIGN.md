---
name: Resume Matcher
description: Swiss International Style with teenage-engineering hardware. Navy ink on a light-blue canvas, raised keys, a lime switch and lime readouts.
colors:
  ground: "#d5e7f6"
  canvas: "#e8f4fc"
  white: "#ffffff"
  ink: "#152641"
  ink-soft: "#34445e"
  steel: "#4f6079"
  paper: "#f4f9fd"
  panel: "#c4d8ea"
  panel-hover: "#b5cbe0"
  hairline: "#b9cfe3"
  key-edge: "#7d93b0"
  shade: "#8ba3c0"
  on: "#b2ec34"
  on-light: "#c3f84a"
  display: "#152641"
  display-text: "#c3f84a"
  display-ghost: "#22385c"
  icon-accent: "#ff5a1f"
  primary: "#136cfc"
  primary-hover: "#0a57d6"
  primary-text: "#0a57d6"
  success: "#127e3b"
  success-hover: "#016630"
  destructive: "#d61e21"
  destructive-hover: "#be0010"
  warning: "#f97316"
  warning-hover: "#f26a0e"
  warning-text: "#b44f02"
  info-tint: "#eff6ff"
  success-tint: "#f0fdf4"
  warning-tint: "#fff7ed"
  destructive-tint: "#fef2f2"
  highlight: "#e1fb9f"
  overlay: "rgb(0 0 0 / 0.5)"
typography:
  display:
    fontFamily: "ui-serif, Georgia, Cambria, 'Times New Roman', Times, serif"
    fontSize: "3rem"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "-0.025em"
  body:
    fontFamily: "Noto Sans Arabic, Helvetica, Arial, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: "1.25rem"
  label:
    fontFamily: "Space Grotesk, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1
    letterSpacing: "0.05em"
  key:
    fontFamily: "Space Grotesk, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    letterSpacing: "0.025em"
rounded:
  none: "0px"
  key: "3px"
  switch: "13px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "6": "24px"
  "8": "32px"
  "12": "48px"
  "16": "64px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.white}"
    typography: "{typography.key}"
    rounded: "{rounded.key}"
    padding: "8px 24px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-outline:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    typography: "{typography.key}"
    rounded: "{rounded.key}"
    padding: "8px 24px"
    height: "40px"
  button-latched:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.white}"
    rounded: "{rounded.key}"
  button-disabled:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink-soft}"
    rounded: "{rounded.key}"
  field:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.key}"
  switch-off:
    backgroundColor: "{colors.panel}"
    rounded: "{rounded.switch}"
    width: "64px"
    height: "26px"
  switch-on:
    backgroundColor: "{colors.on}"
    textColor: "{colors.ink}"
    rounded: "{rounded.switch}"
    width: "64px"
    height: "26px"
  readout:
    backgroundColor: "{colors.display}"
    textColor: "{colors.display-text}"
  card:
    backgroundColor: "{colors.white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
  page-frame:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink-soft}"
    rounded: "{rounded.none}"
  tile-highlight:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.white}"
    rounded: "{rounded.key}"
---

# Design System: Resume Matcher

## Overview

Swiss International Style with teenage-engineering hardware (v3, 2026-12-14), in colour direction B, "Cassette" (both owner decisions). Product and brand context is in [PRODUCT.md](PRODUCT.md).

The page is a drafting table: a light-blue ground with a field of small plus marks, a canvas frame in a 1px ink border, and navy ink. The controls are hardware: raised keys that press in, a slim lime switch, dark readout windows with lime digits, LEDs and bracket captions. Colour appears only where a part means something. Light theme only.

These files hold the values, so this document doesn't repeat them:

- `apps/frontend/app/(default)/css/globals.css`: every colour, shadow and motion token.
- `apps/frontend/app/(default)/css/hardware.css`: keys, key rows, tiles, steps, the switch, the fader, fields, readouts, LEDs and brackets.
- `apps/frontend/AGENTS.md` ("Styling"): the working conventions.
- The Swiss pack in `docs/portable/swiss-design-system/`: kept on the owner's machine only, because `docs/portable/` is gitignored.

`npm run guard` flags drift in the app's TSX; it skips the print pages and the resume templates. `apps/frontend/tests/swiss-contrast.test.ts` fails when one of the pairings it lists drops below WCAG AA, and `apps/frontend/tests/swiss-shadows.test.ts` fails when a shadow token leaves its role: five tokens, a short blur, translucent ink, and a wider blur the higher a surface floats. Neither test covers a pairing or an exact offset it doesn't list.

**References:** a printed monograph (Lars Müller, Phaidon), a 1970s technical manual cover, a museum exhibit caption, a linen book jacket, and teenage-engineering hardware.

**Anti-references:**

- Generic SaaS resume builders (Resume.io, Zety): pastel palettes, rounded everything, decorative icons, "AI ✨" badges.
- The Vercel/Linear/Stripe template look.
- Glassmorphism, gradient text, neon on dark, pastel cyan or purple AI palettes.
- Hero-metric templates, card carousels and identical icon-headed cards.

## Colors

### Primary

Blue `primary` (`#136CFC`) is for action: the one primary key in a region, focus outlines, the highlight on a clickable tile, and borders. It carries white text only. As text, blue uses `primary-text` (`#0A57D6`), because `#136CFC` is 4.10:1 on the canvas.

### Secondary

Lime `on` and `on-light` mean "on". They light a switch that is on (the track runs from `on` to `on-light`), a lit LED, lit readout digits (`display-text` on `display`), and a tailored resume tile's initials square. Tailored tiles alternate lime and navy by resume id, and master resumes keep blue. Lime always carries ink text. Lime is for what is on or running right now, never for what is merely done: a finished step, an added line and a success are the normal `success` green.

### Neutral

- `ground` is the page around the frame and the browser's theme colour.
- `canvas` is the working surface inside the frame.
- `white` marks raised surfaces: cards, fields, dialogs and key faces. The page itself is never pure white.
- `ink` is for headings and borders. `ink-soft` is body text. `steel` is secondary text and placeholders, and is never set on `panel`.
- `paper`, `panel` and `panel-hover` are sub-panel tints and secondary fills.
- `hairline` divides the parts of a key row or a card. `key-edge` draws LED rims and a disabled key's border. `shade` draws the plus field, the ruler ticks and other quiet marks.

Semantic colours carry meaning only:

- `success` and `destructive` take white text.
- `warning` is a fill with ink text only. Orange labels and icons use `warning-text`.
- The `*-tint` colours are hover fills and small tags. Alerts don't use them.
- `highlight` marks matched keywords.
- `icon-accent` is the one orange part some icons carry (the live item in a queue, Follow's plus), and is never text or a fill.

### Named Rules

- **No stripe bands, anywhere** (owner ruling, 2026-12-14).
- **One primary action per region.** If a screen has two blue keys, one of them is wrong.
- **No gradients on surfaces or text in the app.** The only gradients there are the lighting on keys, key rows, the switch, the fader and a picked chip in `hardware.css`. Resume templates are outside this rule: `modern-two-column` fades the accent line under the name with one.
- **Semantic tokens only.** Raw hex, `rgba()` and Tailwind palette scales are banned outside `globals.css`.

## Typography

Three faces, each with one role:

- **Headers: `font-serif`** (Tailwind's default serif stack). A page title is `text-4xl md:text-5xl`, bold, uppercase and tight. Section headers are in sentence case.
- **Body: `font-sans`** (Helvetica, Arial), in `ink-soft`. Noto Sans Arabic comes first in the stack, for Arabic text.
- **Labels, keys and metadata: `font-mono`.** This is a role name, not a monospace face: it renders in Space Grotesk. Labels are `text-xs`, uppercase and `tracking-wider`, in `steel`; keys are `text-sm`, uppercase and `tracking-wide`.

### Hierarchy

Hierarchy comes from weight and size, not from colour or boxes. A section header is 2.5 to 3 times the body size, in bold. The smallest type allowed is `text-xs`.

### Named Rules

- **The three faces are settled** (2026-10-10). Don't add a typeface.
- For any new type choice, these families are banned: Inter, Roboto, Open Sans, DM Sans/Serif, Plus Jakarta Sans, Outfit, Fraunces, Newsreader, Playfair Display, Cormorant, IBM Plex, Instrument, and Geist.
- The printed resume has its own type (Noto Serif, Sans and Mono, from static files). It belongs to the templates, not to this system.

## Layout

- **Page shell:** a page is a `PageFrame`: canvas, a 1px ink border and a `shadow-sw-lg`, standing on the plus field. Home and the builder draw their own frame instead: the hero under `shadow-sw-xl`, the builder at full height.
  - The plus field is drawn by `Crosses` at a 24px pitch with 5px arms, in `shade`, from the `md` breakpoint up.
  - The frame comes in four widths: `card` (42rem) for one focused task (Tailor), `narrow` (`max-w-4xl`) for single-column forms, `default` (86rem) and `wide` (104rem).
  - Pages open with `PageHeader`. The builder and the tracker use a compact single-row header on purpose (owner decision), because the work area needs the height. Tailor, the queue and Settings draw the same compact row themselves, without `PageHeader`.
- **Spacing** follows a 4px scale: `1 2 3 4 6 8 12 16`.
- **Composition is asymmetric.** Text aligns to the start of the line, and whitespace varies to show hierarchy. Not everything needs a card.
- **Right to left.** Arabic mirrors the interface:
  - Write start and end, never left and right: `ms`/`me`, `ps`/`pe`, `start-`/`end-`, `text-start`/`text-end`, `border-s`/`border-e`, and `inset-inline-*` in CSS. The guard's `physical-side` rule flags the rest.
  - Whatever pictures the printed sheet stays left to right (`dir="ltr"`): the resume, the cover-letter preview and the template thumbnails. PDFs are never mirrored.
  - Arrow keys along a row follow reading order (`inlineStep`).
  - Icons that point along the line flip (`data-rtl-mirror`).
  - Shadows and the press-in are lighting, so they don't flip.

## Elevation & Depth

Shadows are sharp offsets in translucent navy ink, cast down and to the right, with a short blur that fades the edge (owner decision, 2026-12-22: the strong offset shadow, softened and see-through; it was a solid block until 2026-12-21, then a soft glow for a day). The offset grows with the role:

| Token | Offset, blur | Use |
|---|---|---|
| `shadow-sw-sm` | 2px, 1px | small controls |
| `shadow-sw-default` | 4px, 2px | menus, listboxes, popovers, toasts |
| `shadow-sw-lg` | 8px, 3px | dialogs and `PageFrame` |
| `shadow-sw-xl` | 12px, 4px | the home hero frame only |
| `shadow-sw-nested` | 4px, 1px, fainter | every card, panel or box inside a frame or dialog, the resume sheet included |

Keys carry their own composite shadow, set in `hardware.css`: a sharp 3px under-edge in translucent ink, cast down and to the right, with a 1px blur. A key goes 2px down at once when pressed and comes back up over 100ms, and a latched key stays down in ink.

### Named Rules

- **Sharp, but never a solid block.** A shadow keeps its offset shape, lets the page show through, and fades over 1 to 4px at its edge. No wide, soft glows.
- **Nothing nested takes a floating shadow,** and sibling boxes match.
- **Never** use `shadow-md` or `shadow-[…]`, and never put a `shadow-*`, `ring-*` or `rounded-*` utility on a key.

## Shapes

- Frames, cards, menus and dialogs are square. Alerts and toasts are the one soft card: 8px corners in a hairline (`.notice-card` in `hardware.css`).
- Keys, key rows, tiles and fields have 3px corners. That radius is set only in `hardware.css`, never with a `rounded-*` utility.
- The switch is a 64×26 pill. LEDs are round. Readout windows and steps have 2px corners.
- Borders are 1px ink on controls, fields, cards and dialogs, a hairline on alerts, and 2px on emphasised cards.

## Components

All of these live in `apps/frontend/components/ui/`. Use them as they are; don't restyle them where they're used.

### Buttons

A button is a raised key (`Button`, or `buttonClass` for a link):

- **Variants:** `default` (the blue primary key), outline (white), secondary (grey), success, warning, destructive, `outline-destructive`, ghost and link.
- **Sizes:** `sm` is 32px, the default 40px, `lg` 48px. The `icon` and `icon-sm` sizes reach a hit area of at least 44px; `icon-xs` is 24px with a 32px hit area.
- **States:**
  - Press, latch and disable follow `:active`, `aria-checked`/`aria-pressed` and `:disabled`, so the look can't drift from the state.
  - Focus is a 2px blue outline, never a ring, because a ring is a box-shadow and would replace the key's edge.

### Selection

- **Segmented controls** (`SegmentedControl`) come as `fill` (separate keys), `row` (one key bar), `tile` (keycaps), `steps` (a level meter) and `scale` (names placed around a knob). A selected segment is latched in ink with white text.
- **The knob** (`Knob`) sets the tailoring intensity and nothing else: one solid ink disc, with no edge or gradient, and one thin pointer line out to its rim in the chosen level's colour: green, yellow, orange or red (`--sw-level-1` to `-4`). The disc is the one neumorphic part: it stands off the page on a soft pair of shadows, light above and to the left, dark below and to the right. The levels' names stand round it, two a side, with no dots. Each name is a radio of a `scale` segmented control. The pointer follows the finger while dragged and springs to its level on release.
- **Chips** (`.chip`) pick keywords: grey with a plus while off, lime with a tick once picked.
- **Switches** (`ToggleSwitch`) are lime with ink text when on, and panel blue when off. The knob gives under the finger, then snaps across in 140ms, with a short vibration on phones that offer it.

### Cards / Containers

- **Cards** (`Card`) are square. The default is plain canvas; `variant="raised"` is the white card with a 1px ink border and `shadow-sw-nested`.
- **Clickable tiles** fill with `primary` and white text on hover and keyboard focus, with no ink outline. Keyboard focus adds a 2px inset white ring (owner decision, round 2).

### Inputs / Fields

- **Fields** are white with 3px corners and a shallow inset, and focus to a blue border.
- **Input and Textarea** set `unicode-bidi: plaintext`, so each line takes its own text's direction and an empty field takes the page's.

### Readouts, LEDs and brackets

- **Readouts:** dark `display` windows with lime digits and unlit ghost digits.
- **LEDs:** lime when lit.
- **Brackets:** label a group with a caption at its start and an aside at its end.

### Feedback

- **Toasts** (`toast.success(…)` from `apps/frontend/components/ui/toast.ts`) report outcomes the user doesn't act on.
- **`ConfirmDialog`** handles choices and errors the user can retry.
- **`Alert`** is for alerts: a white card with soft corners, and the tone's round mark beside the message (`.tone-mark`: blue, green, orange or red, the shape of a progress step). The card has no tint and no coloured border. Toasts share the look (`NOTICE` in `components/ui/notice.ts`), and both slide and fade in; wrap an alert in `FadePresence` when it also goes away.
- **The tailoring review** (`components/tailor/diff-preview-modal.tsx`) continues the progress steps as a checklist: a thin bar of what is kept, one round mark per group down a thin line, and a small tone mark beside each change. It has no boxes.
- **Progress steps** are round marks on a 2px line: green once done, ink while running, an outline ahead. The bar above them is 6px with no outline, and only its running block is lime. The running step's findings appear under it and go when it ends; its rows fade in, and no height animates.
- **`StatusIndicator`** is for persistent status, and **`EmptyState`** for empty lists.

### Icons

The v3 set: solid shapes on a 24px grid, after a Braun icon sheet, drawn in `apps/frontend/scripts/icon-set.mjs` and written by `npm run icons`. Import one file per icon. Brand marks are `BrandIcon`. Phosphor is gone, and `lucide-react` is only in the printed resume templates.

### Motion

Motion is feedback, never decoration:

- **Durations** come from `apps/frontend/lib/motion.ts`:
  - 100ms for a press and for swapping content
  - 120ms for an exit, and for a menu opening (80ms closing)
  - 150ms for list items
  - 200ms for surfaces such as dialogs and alerts
  - 600ms for a score counting to its new value
- **Curve and spring:** one curve (`ease-out-expo`) and one critically damped spring.
- **Rules:**
  - Use only `transform` and `opacity` for route transitions and for elements entering or leaving the page. A key press can also change the shadow, background and text colour over 100ms.
  - No `transition-all`, no layout animation and no bounce.
  - Honour reduced motion.
- **The two decorative loops.** The dashboard's Tailor button has one soft sheen of white light cross it every 8s (`.key-chrome`): it passes under the label, has no dark edges and no glow around it. And the chosen option glimmers: a latched key, or a key row's chosen option, has a soft band of light sweep across its face every 4s (`ease-in-out`, not the house curve), set in `hardware.css`. Reduced motion stops both.

## Do's and Don'ts

### Do:

- **Do** use semantic tokens and the `apps/frontend/components/ui` primitives.
- **Do** keep one primary action per region.
- **Do** write start and end, and keep the printed sheet left to right.
- **Do** run `npm run guard -- <path>` on what you touched.
- **Do** keep every text pairing at WCAG 2.2 AA; the contrast test enforces the pairings it lists.

### Don't:

- **Don't** use stripe bands, side-stripe accent borders, gradient text, glassmorphism or decorative blur.
- **Don't** round frames, cards, menus or dialogs, or round anything with a `rounded-*` utility.
- **Don't** use solid, wide soft or `shadow-[…]` shadows, or a floating shadow on a nested box.
- **Don't** open a label with `// `.
- **Don't** put a card inside a card (a box inside a frame or dialog takes `shadow-sw-nested` instead).
- **Don't** use decorative icons, bare emoji, `✨` badges, hero metrics, card carousels or identical icon-headed cards.
- **Don't** use `left`/`right` utilities, or mirror the resume or PDF.
- **Don't** import `motion.*` or `framer-motion` (write `import { m } from 'motion/react'`), the Phosphor icon package, or `lucide-react` outside `apps/frontend/components/resume/`.
- **Don't** put a pure white page background behind the frame.
