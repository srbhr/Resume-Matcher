# Product

<!-- impeccable:product-schema 1 -->

> Moved here on 2026-12-14 from `.impeccable.md` (the owner's design context of 2026-10-10, with its 2026-12-14 decisions). No interview was run, because the owner asked for no questions. Lines marked *(from the code)* come from the repository, not from the owner. The visual system is in [DESIGN.md](DESIGN.md).

## Platform

web

## Users

Three overlapping audiences use the same interface:

- **Anxious job seekers.** The largest group: people tailoring resumes during an active job hunt, often in the evening or late at night. They want fast, calming, low-friction help, not AI hype or clever features they have to learn. The interface should lower their stress.
- **Tech-savvy DIY users.** Developers, designers and technical PMs who run it locally, often with Ollama. They notice craft and reward it, judge a generic SaaS look, and forgive complexity that feels intentional.
- **Students and early-career applicants.** First-time job seekers who need confidence and clarity. The interface should encourage them without being patronising or playful, and make them feel like adults using a serious tool.

## Product Purpose

The shared job: take an existing resume and a job description, and produce a tailored resume and cover letter the user can send as a PDF. Speed and trustworthiness matter more than power-user features.

## Positioning

- Runs on the user's own machine, with the user's choice of model: hosted providers or a local server such as Ollama *(from the code: LiteLLM, eight providers)*.
- A coding agent can do the AI work instead, with no API key, through the `resume-matcher` command, skill and MCP server *(from the code: AGENTS.md)*.
- In the tailor review, the user decides what the AI changes: each change can be kept or undone before saving *(from the code, 2026-12-14)*.

## Operating Context

- Usually a desktop or laptop browser, in focused sessions of 30 to 60 minutes, often in the evening. Rarely on a phone, since resume editing is desktop work, but the landing page must still read on a phone.
- The flow *(from the code)*: a master resume, a pasted job description, a preview of the changes with Keep or Undo for each, then the saved tailored resume, its PDF, a cover letter and an outreach message. A queue tailors several jobs one at a time, and a Kanban tracker follows each application.

## Capabilities and Constraints

- **Stack:** Next.js 16 (App Router), React 19, Tailwind CSS v4, TypeScript; FastAPI backend with SQLite.
- **Languages:** eight interface languages: `en`, `es`, `fr`, `ja`, `ko`, `pt-BR`, `zh` and `ar`. Arabic reads right to left; the resume and its PDF stay left to right. The language the AI writes in is a separate setting. Text length varies (es, fr and pt-BR run longest), so layouts must fit longer translations.
- **PDF:** the resume preview must render exactly like the printed PDF (headless Chromium renders the `/print` pages).
- **Performance:** first-load JS under 250 KB gzip per route. Every route meets it; `/builder` is the closest at 249.6 KB (2026-12-14).
- **Personal data:** resumes, jobs and keys are stored on the user's machine by default (SQLite in `apps/backend/data/`, gitignored; keys encrypted at rest; PostgreSQL is optional through `DATABASE_URL`). Resume and job text goes to whichever model provider the user configures.

## Brand Commitments

Name: **Resume Matcher**. Three words: **Confident · Honest · Crafted**.

- **Confident:** quiet confidence, not loud. The interface does its job and trusts the user to notice the care.
- **Honest:** no inflated copy, no AI hype, no ornament that doesn't earn its place. Status messages are direct, errors say what's wrong, buttons say what they do.
- **Crafted:** every pixel is intentional. Typography, spacing, alignment and colour reward a closer look.

It should feel like a well-designed printed object brought to the browser (a museum caption, the fabric label on a well-made jacket, a printed monograph) rather than a SaaS web app.

## Evidence on Hand

No user counts, ratings, testimonials or benchmarks are recorded. Don't invent them: the brand rules out hero metrics such as "3M+ resumes optimized" or "4.9 stars".

## Product Principles

*Derived from the brand commitments above; the owner hasn't stated these as principles.*

1. Lower the user's stress before adding features: fast, calm and predictable beats clever.
2. Say plainly what happened and what the AI changed. No hype words, no "AI ✨" badges.
3. The user stays in charge of their resume: they can see and undo what the AI changed.
4. Treat the user as an adult using a serious tool.

## Accessibility & Inclusion

WCAG 2.2 AA: 4.5:1 text contrast, full keyboard use, visible focus, ARIA on interactive elements, semantic landmarks. 44×44px is the house target size. Right-to-left reading is supported for Arabic.
