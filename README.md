<div align="center">

[![Resume Matcher](assets/header.webp)](https://resumematcher.fyi/)

# Resume Matcher

[𝙹𝚘𝚒𝚗 𝙳𝚒𝚜𝚌𝚘𝚛𝚍](https://dsc.gg/resume-matcher) ✦ [𝚆𝚎𝚋𝚜𝚒𝚝𝚎](https://resumematcher.fyi/) ✦ [𝙷𝚘𝚠 𝚝𝚘 𝙸𝚗𝚜𝚝𝚊𝚕𝚕](https://resumematcher.fyi/docs/installation/) ✦ [𝙲𝚘𝚗𝚝𝚛𝚒𝚋𝚞𝚝𝚘𝚛𝚜](#contributors) ✦ [𝚂𝚙𝚘𝚗𝚜𝚘𝚛](#sponsors) ✦ [𝚃𝚠𝚒𝚝𝚝𝚎𝚛/𝚇](https://x.com/srbhrr) ✦ [𝙻𝚒𝚗𝚔𝚎𝚍𝙸𝚗](https://www.linkedin.com/company/resume-matcher/) ✦ [𝙲𝚛𝚎𝚊𝚝𝚘𝚛](https://srbhr.com)

**English** | [Español](README.es.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | [Português (BR)](README.pt-BR.md)

Free, open-source resume builder that tailors your resume (CV) to each job description. A self-hosted AI harness for Claude, ChatGPT, DeepSeek, Kimi, GLM, Gemma and other LLMs, local or remote.

![Resume Matcher Demo](assets/resume-matcher-v2.gif)

<details>
<summary>Watch the video (MP4, 60 fps)</summary>
<br>

[Download the MP4](assets/resume-matcher-v2.mp4)

</details>

</div>

<br>

<div align="center">

<a href="https://github.com/srbhr/Resume-Matcher/stargazers"><img src="assets/badges/stars.webp" alt="Stars: 30K" height="56"></a> <a href="https://github.com/srbhr/Resume-Matcher/forks"><img src="assets/badges/forks.webp" alt="Forks: 5K" height="56"></a> <a href="LICENSE"><img src="assets/badges/license.webp" alt="License: Apache-2.0" height="56"></a> <a href="https://github.com/srbhr/Resume-Matcher/releases"><img src="assets/badges/version.webp" alt="Version: 1.4 Short Circuit" height="56"></a>

<a href="https://dsc.gg/resume-matcher"><img src="assets/badges/discord.webp" alt="Join Discord" height="56"></a> <a href="https://www.linkedin.com/company/resume-matcher/"><img src="assets/badges/linkedin.webp" alt="LinkedIn" height="56"></a> <a href="https://resumematcher.fyi/"><img src="assets/badges/website.webp" alt="Website" height="56"></a> <a href="https://x.com/srbhrr"><img src="assets/badges/x.webp" alt="Twitter / X" height="56"></a>

<a href="https://trendshift.io/repositories/565" target="_blank"><img src="https://trendshift.io/api/badge/repositories/565" alt="srbhr%2FResume-Matcher | Trendshift" style="width: 250px; height: 55px;" width="250" height="55"/></a>

![Vercel OSS Program](https://vercel.com/oss/program-badge.svg)

<a href="https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37"><img src="https://exa.imgix.net/site/brand/exa-mark-email.png" alt="Exa" height="56"></a>

</div>

> \[!IMPORTANT]
>
> The project needs your help and support. If you can donate a small amount, that will help me to continue developing and improving Resume Matcher.

<div align="center">

<a href="https://github.com/sponsors/srbhr"><img src="assets/badges/sponsor.webp" alt="Sponsor on GitHub" height="56"></a> <a href="https://www.buymeacoffee.com/srbhr"><img src="assets/badges/coffee.webp" alt="Buy me a coffee" height="56"></a>

</div>

## Getting Started

You keep one master resume, and Resume Matcher tailors a copy of it to each job you apply for. To set it up, see [How to Install](#how-to-install).

### How It Works

1. **Upload** your master resume (PDF or DOCX).
2. **Paste** the job description you're targeting.
3. **Review** the AI's suggested changes and the tailored content.
4. **Generate** a cover letter and, if you want, interview prep for the role.
5. **Customize** the layout and sections to fit your style.
6. **Export** a PDF in the template you prefer.

### Built for Software Engineers

Installing Resume Matcher takes a terminal, so most of the people running it write software. It fits the way you already work:

- **It runs on your machine.** It's a FastAPI backend, a Next.js frontend and a SQLite file, run from a clone of the repo or one Docker container. There's no account to create, and your resume stays in your own database.
- **You choose the model.** Bring an API key for OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter or Groq, or run a local model with Ollama so your resume never leaves the machine.
- **Claude Code can drive it.** Through the [MCP server](SETUP.md#use-resume-matcher-from-claude-code-or-claude-desktop-mcp), Claude Code, Cursor or Codex writes the tailored resume, and Resume Matcher stores, checks and renders it without an API key of its own.
- **It sticks to your real experience.** The tailoring prompts forbid adding skills, tools, employers or metrics that aren't in your master resume.
- **The scores are plain code.** The ATS score ([`services/ats.py`](apps/backend/app/services/ats.py)) and the ATS check ([`services/ats_parse/`](apps/backend/app/services/ats_parse/)) make no LLM call. The ATS check runs your PDF through pdfminer to show what an applicant tracking system would extract.
- **The templates look like engineering resumes.** Deedy, Modern Deedy and a LaTeX-style layout sit next to single- and two-column options. Seven of the designs also come as editable pdfLaTeX projects for Overleaf in [resume-matcher-templates](https://github.com/resume-matcher/resume-matcher-templates).

### Stay Connected

[![Discord](assets/resume_matcher_discord.webp)](https://dsc.gg/resume-matcher)

Join our [Discord](https://dsc.gg/resume-matcher) for discussions, feature requests, and community support.

[![LinkedIn](assets/resume_matcher_linkedin.webp)](https://www.linkedin.com/company/resume-matcher/)

Follow us on [LinkedIn](https://www.linkedin.com/company/resume-matcher/) for updates.

![Star Resume Matcher](assets/star_resume_matcher.webp)

Star the repo to support development and get notified of new releases.

## Sponsors

![Resume Matcher sponsors](assets/sponsors.webp)

[**Apideck**](https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) and [**Exa**](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>) sponsor Resume Matcher.

<a href="https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors"><img src="assets/badges/apideck.webp" alt="Visit Apideck" height="56"></a> <a href="https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37"><img src="assets/badges/exa.webp" alt="Visit Exa" height="56"></a>

![Exa logo](https://exa.imgix.net/site/brand/exa-mark-email.png)

Sponsored by **Exa**, the search engine for AI. [Try Exa Search →](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>)

Past sponsors and programs:

- [**Vercel**](https://vercel.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors): Resume Matcher is part of the Vercel OSS Program (Summer 2025).
- [**Cubic**](https://cubic.dev?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) and [**Kilo Code**](https://kilo.ai?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors): AI code reviews on our pull requests. Kilo Code also gave coding credits.
- **OpenAI** and **Anthropic**: Resume Matcher was in their open-source programs, which gave it free credits for a limited time.

Support like this keeps Resume Matcher free. To put your company here, read the [Sponsorship Guide](https://resumematcher.fyi/docs/sponsoring/).

<a id="support-the-development-by-donating"></a>

### Support as an individual

![Support Resume Matcher](assets/supporting_resume_matcher.webp)

If Resume Matcher helped your job search, you can [sponsor on GitHub](https://github.com/sponsors/srbhr) or [buy me a coffee](https://www.buymeacoffee.com/srbhr). You'll be thanked in the README and on our website.

## Creators' Note

[![Saurabh Rai](assets/creators_note.webp)](https://srbhr.com)

Thank you for checking out Resume Matcher. If you want to connect, collaborate, or just say hi, feel free to reach out.
~ **Saurabh Rai**

<a href="https://www.linkedin.com/in/srbhr/"><img src="assets/badges/follow-linkedin.webp" alt="Follow Saurabh Rai on LinkedIn" height="56"></a> <a href="https://x.com/srbhrr"><img src="assets/badges/follow-x.webp" alt="Follow Saurabh Rai on X" height="56"></a> <a href="https://github.com/srbhr"><img src="assets/badges/follow-github.webp" alt="Follow Saurabh Rai on GitHub" height="56"></a>

## Key Features

![resume_matcher_features](assets/features.webp)

<a id="core-features"></a>

### Master Resume

Upload the resume you already have, and it becomes your master resume: the complete version every tailored copy starts from. The dashboard keeps the master and its tailored copies together.

![Dashboard with a master resume and seven tailored resumes](assets/step_2.webp)

### Resume Builder

![Resume Builder with the template picker and a live preview of a software engineer resume](assets/step_5.webp)

Paste a job description, and Resume Matcher tailors your master resume to that role. You stay in charge of the result: edit the suggested content, add or remove sections, drag sections into a new order and switch templates.

### Cover Letter Generator

Resume Matcher writes a cover letter from the job description and your resume. By default it opens with a specific hook, gives two or three examples from your experience that fit the role, explains why you fit the company from the job description, and ends with a confident call to action, aiming for 200–300 words. It adapts tone and regional conventions when your inputs give enough context.

It uses names, metrics, company research and personal motivations only when the information you supplied supports them. A custom cover-letter prompt in Settings still overrides the default. The approach is adapted from the [jezweb resume-cover-letter skill](https://github.com/jezweb/claude-skills/blob/main/plugins/writing/skills/resume-cover-letter/SKILL.md).

![Cover letter editor next to its PDF preview](assets/cover_letter.webp)

### Interview Preparation

Once you have a tailored resume, Resume Matcher can prepare you for the interview. The prep is built from that resume and the job description:

- how your background fits the role;
- questions an interviewer may ask about your resume and your projects, with points to cover in each answer;
- skill gaps worth preparing for, and how to prepare;
- talking points to bring up.

Generate it from the Interview Prep tab in the Builder, or turn on automatic generation in Settings.

### Tailoring Queue

Applying to several jobs? Paste their job descriptions on the Tailoring Queue page, and Resume Matcher tailors your master resume to each one in turn, in the background. It reads the role, company and job ID from each description without an AI call, and you can correct them. An optional pause of 0 to 60 seconds between jobs lowers the risk of hitting your provider's rate limits. Queued jobs are saved in the database, so they carry on after a restart.

### ATS Score, ATS Check & Keyword Highlighting

An applicant tracking system (ATS) is the software employers use to screen applications. Three tools show how your resume looks to one, and none of them calls an AI model:

- **Keyword highlighting:** the JD Match tab puts the job description beside your resume and highlights the keywords they share.
- **ATS score:** the same tab scores your resume out of 100: keyword match (40%), skills coverage (20%), job-title match (15%), section completeness (15%) and date consistency (10%). It lists the keywords you're missing and points out the ones your master resume already has, so you can add those without inventing anything.
- **ATS check:** the ATS Check tab renders your PDF and reads the text back the way an ATS text extractor does, then reports parseability, reading order, contact details and section headings.

[What is an ATS score?](https://resumematcher.fyi/blog/what-is-an-ats-score/) explains the formulas.

![JD Match tab with the ATS score breakdown and matching keywords highlighted](assets/keyword_highlighter.webp)

### PDF Export

Export your tailored resume and cover letter as PDFs.

### Templates

Every template exports a text-based PDF, in A4 or US Letter, that applicant tracking systems can parse. Click a preview to open its sample PDF.

<table>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/single-column.pdf"><img src="assets/pdf-templates/single-column.webp" alt="Single Column template" width="250"></a><br><b>Single Column</b><br><a href="assets/pdf-templates/single-column.pdf">View PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/two-column.pdf"><img src="assets/pdf-templates/two-column.webp" alt="Two Column template" width="250"></a><br><b>Two Column</b><br><a href="assets/pdf-templates/two-column.pdf">View PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-single-column.pdf"><img src="assets/pdf-templates/modern-single-column.webp" alt="Modern template" width="250"></a><br><b>Modern</b><br><a href="assets/pdf-templates/modern-single-column.pdf">View PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-two-column.pdf"><img src="assets/pdf-templates/modern-two-column.webp" alt="Modern Two Column template" width="250"></a><br><b>Modern Two Column</b><br><a href="assets/pdf-templates/modern-two-column.pdf">View PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/latex.pdf"><img src="assets/pdf-templates/latex.webp" alt="LaTeX template" width="250"></a><br><b>LaTeX</b><br><a href="assets/pdf-templates/latex.pdf">View PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/clean.pdf"><img src="assets/pdf-templates/clean.webp" alt="Clean template" width="250"></a><br><b>Clean</b><br><a href="assets/pdf-templates/clean.pdf">View PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid.pdf"><img src="assets/pdf-templates/vivid.webp" alt="Vivid template" width="250"></a><br><b>Vivid</b><br><a href="assets/pdf-templates/vivid.pdf">View PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid-single.pdf"><img src="assets/pdf-templates/vivid-single.webp" alt="Vivid Single Column template" width="250"></a><br><b>Vivid Single Column</b><br><a href="assets/pdf-templates/vivid-single.pdf">View PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-deedy.pdf"><img src="assets/pdf-templates/modern-deedy.webp" alt="Modern Deedy template" width="250"></a><br><b>Modern Deedy</b><br><a href="assets/pdf-templates/modern-deedy.pdf">View PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/deedy.pdf"><img src="assets/pdf-templates/deedy.webp" alt="Deedy template" width="250"></a><br><b>Deedy</b><br><a href="assets/pdf-templates/deedy.pdf">View PDF</a></td>
</tr>
</table>

### Internationalization

- **Multi-Language UI**: Interface available in English, Spanish, Chinese, Japanese, Brazilian Portuguese, French, Korean and Arabic (right to left)
- **Multi-Language Content**: Generate resumes and cover letters in your preferred language

### Roadmap

If you have any suggestions or feature requests, please feel free to open an issue on GitHub or discuss it on our [Discord](https://dsc.gg/resume-matcher) server.

- AI Canvas for crafting impactful, metric-driven resume content
- Email template generator for job applications
- Multi-job description optimization

## Resume Guides for Software Engineers

The [Resume Matcher blog](https://resumematcher.fyi/blog/) has writing guides for developers, from a first internship resume to a FAANG application:

- [Software engineer resume](https://resumematcher.fyi/blog/software-engineer-resume/): a one-page template, two annotated examples and advice for each section
- [Computer science resume](https://resumematcher.fyi/blog/computer-science-resume/): for students and new grads, built from projects and internships
- [FAANG resume](https://resumematcher.fyi/blog/faang-resume/): what Google, Meta and Amazon say they screen for, from their own careers pages
- [LaTeX resume](https://resumematcher.fyi/blog/latex-resume/): Jake's, sb2nov and Awesome-CV, Overleaf, and how a parser reads the PDF
- [Open source resume builders](https://resumematcher.fyi/blog/open-source-resume-builders/): Reactive Resume, RenderCV, YAMLResume, Awesome-CV and others compared
- [Master resume](https://resumematcher.fyi/blog/master-resume/): the one complete resume you tailor each application from
- [Tailor your resume to a job description](https://resumematcher.fyi/blog/how-to-match-your-resume-to-a-job-description/): the method, step by step
- [Private AI resume tailoring with Ollama](https://resumematcher.fyi/blog/local-ai-resume-tailoring-ollama/): keep your resume on your own machine
- [What is an ATS score?](https://resumematcher.fyi/blog/what-is-an-ats-score/): how resume checkers calculate a score, with Resume Matcher's formulas
- [ChatGPT prompts for resume tailoring](https://resumematcher.fyi/blog/tailor-resume-with-chatgpt-claude/): prompts for ChatGPT and Claude that don't invent experience

<a id="how-to-install"></a>

## How to Install

![Installation](assets/how_to_install_resumematcher.webp)

<a id="prerequisites"></a>

You need Python 3.14+, Node.js 26.15.1 (pinned in `.nvmrc`) and [uv](https://docs.astral.sh/uv/getting-started/installation/). For full setup, Windows 11 and troubleshooting, see **[SETUP.md](SETUP.md)** (English) or: [Español](SETUP.es.md), [简体中文](SETUP.zh-CN.md), [日本語](SETUP.ja.md), [Português (BR)](SETUP.pt-BR.md).

### Quick Start

Fastest for MacOS, WSL and Ubuntu users:

```bash
# Clone the repository
git clone https://github.com/srbhr/Resume-Matcher.git
cd Resume-Matcher

# Backend (Terminal 1)
cd apps/backend
cp .env.example .env        # Configure your AI provider
uv sync                      # Install dependencies
uv run app

# Frontend (Terminal 2)
cd apps/frontend
npm install
npm run dev
```

Open **<http://localhost:3000>** and configure your AI provider in Settings. On Windows 11, see [Windows 11 Setup](SETUP.md#windows-11-setup).

### Supported AI Providers

| Provider | Local/Cloud | Notes |
|----------|-------------|-------|
| **Your coding agent** | Local | No API key. Claude Code, Codex, Cursor or Copilot does the AI work, and Resume Matcher stores, checks and renders the result. [Setup](SETUP.md#use-resume-matcher-with-a-coding-agent) |
| **Ollama** | Local | Free, runs on your machine |
| **Claude subscription (via Claude Code)** | Cloud (via local CLI) | No API key. Anthropic doesn't allow third-party apps to route requests through Claude Free, Pro or Max plans, and this option may count as one. [Read before using it](SETUP.md#option-d-your-claude-subscription-via-claude-code) |
| **ChatGPT plan (Sign in with ChatGPT)** | Cloud | Community-built. Uses your ChatGPT Plus or Pro plan, no API key. [Setup](SETUP.md#option-c-your-chatgpt-plan-sign-in-with-chatgpt) |
| **OpenAI**, **Anthropic**, **Google Gemini**, **OpenRouter**, **DeepSeek**, **Groq** | Cloud | Needs an API key. [Setup](SETUP.md#configuring-your-ai-provider) |

### Docker Deployment

Official images for `linux/amd64` and `linux/arm64` are published as `ghcr.io/srbhr/resume-matcher` and `srbhr/resume-matcher`:

```bash
docker run --name resume-matcher \
  -p 127.0.0.1:3000:3000 \
  -v resume-data:/app/backend/data \
  ghcr.io/srbhr/resume-matcher:latest
```

Open <http://localhost:3000>. [SETUP.md](SETUP.md#docker-deployment) covers Docker Compose, pinning a version, Ollama in Docker and opening the app from another device.

### Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | FastAPI, Python 3.14+, LiteLLM |
| Frontend | Next.js 16, React 19, TypeScript |
| Database | SQLite by default, optional PostgreSQL (SQLAlchemy 2.0) |
| Styling | Tailwind CSS 4, Swiss International Style |
| PDF | Headless Chromium via Playwright |

## Join Us and Contribute

![how to contribute](assets/how_to_contribute.webp)

We welcome contributions from everyone! Whether you're a developer, designer, or just someone who wants to help out. All the contributors are listed in the [about page](https://resumematcher.fyi/about/) on our website and on the GitHub Readme here.

Check out the roadmap if you would like to work on the features that are planned for the future. If you have any suggestions or feature requests, please feel free to open an issue on GitHub and discuss it on our [Discord](https://dsc.gg/resume-matcher) server.

<a id="contributors"></a>

## Contributors

![Contributors](assets/contributors.webp)

<a href="https://github.com/srbhr/Resume-Matcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=srbhr/Resume-Matcher" />
</a>

<br/>

<details>
  <summary><kbd>Star History</kbd></summary>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
    <img width="100%" src="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
  </picture>
</details>

## Used in Research

Researchers have used or cited earlier versions of Resume Matcher in hiring studies:

- [Two Tickets are Better than One](https://proceedings.mlr.press/v267/cohen25a.html) (ICML 2025) scored resumes with it.
- [The Value of Non-Traditional Credentials in the Labor Market](https://arxiv.org/abs/2405.00247) (preprint) scored candidate profiles with it.
- [PopResume](https://aclanthology.org/2026.emnlp-main.2/) (EMNLP 2026) cites its scoring approach.

To cite Resume Matcher, use [CITATION.cff](CITATION.cff) or GitHub's "Cite this repository" button.

## Resume Matcher is a part of [Vercel Open Source Program](https://vercel.com/oss)

![Vercel OSS Program](https://vercel.com/oss/program-badge.svg)
