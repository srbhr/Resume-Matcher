<div align="center">

[![Resume Matcher](assets/header.webp)](https://resumematcher.fyi/)

# Resume Matcher

[English](README.md) | [Español](README.es.md) | **简体中文** | [日本語](README.ja.md) | [Português (BR)](README.pt-BR.md)

[𝙹𝚘𝚒𝚗 𝙳𝚒𝚜𝚌𝚘𝚛𝚍](https://dsc.gg/resume-matcher) ✦ [𝚆𝚎𝚋𝚜𝚒𝚝𝚎](https://resumematcher.fyi/) ✦ [𝙷𝚘𝚠 𝚝𝚘 𝙸𝚗𝚜𝚝𝚊𝚕𝚕](https://resumematcher.fyi/docs/installation/) ✦ [𝙲𝚘𝚗𝚝𝚛𝚒𝚋𝚞𝚝𝚘𝚛𝚜](#contributors) ✦ [𝚂𝚙𝚘𝚗𝚜𝚘𝚛](#sponsors) ✦ [𝚃𝚠𝚒𝚝𝚝𝚎𝚛/𝚇](https://x.com/srbhrr) ✦ [𝙻𝚒𝚗𝚔𝚎𝚍𝙸𝚗](https://www.linkedin.com/company/resume-matcher/) ✦ [𝙲𝚛𝚎𝚊𝚝𝚘𝚛](https://srbhr.com)

免费开源简历生成器：根据每一份职位描述（JD）定制你的简历。自托管的 AI 工具，支持 Claude、ChatGPT、DeepSeek、Kimi、GLM、Gemma 等本地或云端 LLM。

![Resume Matcher Demo](assets/resume-matcher-v2.gif)

<details>
<summary>观看视频（MP4，60 fps）</summary>
<br>

[下载 MP4](assets/resume-matcher-v2.mp4)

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
> 本项目需要你的帮助与支持。如果你能捐赠一点点，就能帮助我持续开发和改进 Resume Matcher。

<div align="center">

<a href="https://github.com/sponsors/srbhr"><img src="assets/badges/sponsor.webp" alt="Sponsor on GitHub" height="56"></a> <a href="https://www.buymeacoffee.com/srbhr"><img src="assets/badges/coffee.webp" alt="Buy me a coffee" height="56"></a>

</div>

## 快速开始

你只需维护一份主简历，Resume Matcher 会针对你投递的每个职位定制一份副本。安装方法见：[如何安装](#how-to-install)。

### 工作流程

1. **上传**你的主简历（PDF 或 DOCX）
2. **粘贴**你要投递的职位描述（JD）
3. **审阅**AI 建议的修改与定制内容
4. **生成**求职信，并可按需生成面试准备
5. **自定义**版式与章节，匹配你的风格
6. **导出**为你选定模板的 PDF

### 为软件工程师打造

安装 Resume Matcher 需要用到终端，所以大多数使用者本身就是写代码的人。它贴合你已有的工作方式：

- **在你自己的电脑上运行。** FastAPI 后端、Next.js 前端和一个 SQLite 文件。克隆仓库，或启动一个 Docker 容器即可。无需注册账号，简历只保存在你自己的数据库里。
- **模型由你选择。** 使用 OpenAI、Anthropic、Gemini、DeepSeek、OpenRouter 或 Groq 的 API Key，或通过 Ollama 运行本地模型，让简历始终不离开你的电脑。
- **可以由 Claude Code 驱动。** 通过 [MCP 服务器](SETUP.zh-CN.md#在-claude-code-或-claude-desktop-中使用-resume-matchermcp)，Claude Code、Cursor 或 Codex 负责撰写定制简历，Resume Matcher 负责保存、检查和渲染，无需 LLM API Key。
- **只基于你的真实经历。** 定制提示词禁止添加主简历中没有的技能、工具、公司或量化数据。
- **评分逻辑是可读的代码。** ATS 评分（[`services/ats.py`](apps/backend/app/services/ats.py)）和 ATS 检查（[`services/ats_parse/`](apps/backend/app/services/ats_parse/)）都不调用 LLM。ATS 检查用 pdfminer 读取你的 PDF，展示招聘系统（ATS）能提取到的内容。
- **模板就是工程师常用的样式。** 除了单栏和双栏模板，还有 Deedy、Modern Deedy 和 LaTeX 风格版式。其中七套设计另有可编辑的 pdfLaTeX 项目，可直接导入 Overleaf：[resume-matcher-templates](https://github.com/resume-matcher/resume-matcher-templates)。

### 保持联系

[![Discord](assets/resume_matcher_discord.webp)](https://dsc.gg/resume-matcher)

加入我们的 [Discord](https://dsc.gg/resume-matcher)，参与讨论、功能需求与社区支持。

[![LinkedIn](assets/resume_matcher_linkedin.webp)](https://www.linkedin.com/company/resume-matcher/)

关注我们的 [LinkedIn](https://www.linkedin.com/company/resume-matcher/) 获取更新。

![Star Resume Matcher](assets/star_resume_matcher.webp)

给仓库点 Star 来支持开发，并及时获取新版本通知。

<a id="sponsors"></a>

## 赞助商

![Resume Matcher sponsors](assets/sponsors.webp)

[**Apideck**](https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) 和 [**Exa**](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>) 赞助了 Resume Matcher。

<a href="https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors"><img src="assets/badges/apideck.webp" alt="Visit Apideck" height="56"></a> <a href="https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37"><img src="assets/badges/exa.webp" alt="Visit Exa" height="56"></a>

![Exa logo](https://exa.imgix.net/site/brand/exa-mark-email.png)

Sponsored by **Exa**, the search engine for AI. [Try Exa Search →](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>)

过往赞助商与计划：

- [**Vercel**](https://vercel.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors)：Resume Matcher 是 Vercel OSS 计划（Summer 2025）的一员。
- [**Cubic**](https://cubic.dev?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) 和 [**Kilo Code**](https://kilo.ai?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors)：为我们的 Pull Request 提供 AI 代码审查。Kilo Code 还提供了编码积分。
- **OpenAI** 和 **Anthropic**：Resume Matcher 曾加入它们的开源计划，并在限定时间内获得免费额度。

正是这些支持让 Resume Matcher 保持免费。如果希望你的公司出现在这里，请阅读 [Sponsorship Guide](https://resumematcher.fyi/docs/sponsoring/)。

<a id="support-the-development-by-donating"></a>

### 以个人身份支持

![Support Resume Matcher](assets/supporting_resume_matcher.webp)

如果 Resume Matcher 帮助了你的求职，你可以[在 GitHub 上赞助](https://github.com/sponsors/srbhr)或[请我喝杯咖啡](https://www.buymeacoffee.com/srbhr)。你会在 README 和我们的网站上获得鸣谢。

## 创作者留言

[![Saurabh Rai](assets/creators_note.webp)](https://srbhr.com)

感谢您关注 Resume Matcher。如果您想联系、合作或只是打个招呼，请随时联系我。
~ **Saurabh Rai**

<a href="https://www.linkedin.com/in/srbhr/"><img src="assets/badges/follow-linkedin.webp" alt="Follow Saurabh Rai on LinkedIn" height="56"></a> <a href="https://x.com/srbhrr"><img src="assets/badges/follow-x.webp" alt="Follow Saurabh Rai on X" height="56"></a> <a href="https://github.com/srbhr"><img src="assets/badges/follow-github.webp" alt="Follow Saurabh Rai on GitHub" height="56"></a>

## 主要功能

![resume_matcher_features](assets/features.webp)

<a id="核心能力"></a>

### 主简历

上传你现有的简历，它就成为你的主简历：每一份定制副本都从这份完整版本开始。仪表板会把主简历和它的定制副本放在一起。

![Dashboard with a master resume and seven tailored resumes](assets/step_2.webp)

### 简历生成器

![Resume Builder with the template picker and a live preview of a software engineer resume](assets/step_5.webp)

粘贴职位描述，Resume Matcher 就会把你的主简历定制为适合该岗位的版本。结果由你掌控：编辑建议内容、添加或移除章节、拖拽调整章节顺序，或切换模板。

### 求职信生成器

Resume Matcher 会根据职位描述和你的简历撰写求职信。默认写法是：用具体的开头吸引注意，举出两三个与岗位相关的经历示例，结合职位描述说明你为何适合这家公司，最后以自信的行动号召收尾，篇幅目标为 200–300 词。当输入提供了足够的背景时，它还会调整语气并遵循当地惯例。

只有当你提供的信息能够支持时，它才会使用人名、数据、公司调研和个人动机。你在设置中自定义的求职信提示词仍会覆盖默认写法。这一写法改编自 [jezweb 的 resume-cover-letter skill](https://github.com/jezweb/claude-skills/blob/main/plugins/writing/skills/resume-cover-letter/SKILL.md)。

![Cover letter editor next to its PDF preview](assets/cover_letter.webp)

### 面试准备

有了定制简历后，Resume Matcher 还能帮你准备面试。准备内容基于该简历和职位描述生成：

- 你的背景与岗位的匹配情况；
- 面试官可能针对你的简历和项目提出的问题，以及每个回答要覆盖的要点；
- 值得提前准备的技能差距，以及准备方法；
- 可以主动提及的要点。

在简历生成器的「面试准备」标签页中生成，或在设置中开启自动生成。

### 定制队列

要同时投递多个职位？把它们的职位描述粘贴到「定制队列」页面，Resume Matcher 会在后台依次为每个职位定制你的主简历。它无需调用 AI 就能从每份描述中识别职位名称、公司和职位 ID，你也可以修改。可选的 0 到 60 秒间隔能降低触发服务商速率限制的风险。排队中的任务保存在数据库里，重启后会继续处理。

### ATS 评分、ATS 检查与关键词高亮

招聘系统（ATS，Applicant Tracking System）是企业用来筛选求职申请的软件。下面三个工具能让你看到简历在 ATS 眼中的样子，而且都不调用 AI 模型：

- **关键词高亮**：「JD 匹配」标签页把职位描述和你的简历并排显示，并高亮共同的关键词。
- **ATS 评分**：同一标签页给出满分 100 的评分：关键词匹配（40%）、技能覆盖（20%）、职位名称匹配（15%）、板块完整度（15%）和日期格式一致性（10%）。它会列出你缺失的关键词，并指出其中主简历里已有的那些，方便你直接加回来，不会编造内容。
- **ATS 检查**：「ATS 检查」标签页会生成你的 PDF，像 ATS 的文本提取器那样把文字读回来，然后报告可读性、阅读顺序、联系方式和板块标题。

[什么是 ATS 分数？](https://resumematcher.fyi/zh/blog/what-is-an-ats-score/)讲了具体公式。

![JD Match tab with the ATS score breakdown and matching keywords highlighted](assets/keyword_highlighter.webp)

### PDF 导出

将定制后的简历与求职信导出为 PDF。

### 模板

每个模板都会导出基于文本、ATS 可以解析的 PDF，支持 A4 或 US Letter。点击预览图即可打开示例 PDF。

<table>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/single-column.pdf"><img src="assets/pdf-templates/single-column.webp" alt="Single Column template" width="250"></a><br><b>Single Column</b><br><a href="assets/pdf-templates/single-column.pdf">查看 PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/two-column.pdf"><img src="assets/pdf-templates/two-column.webp" alt="Two Column template" width="250"></a><br><b>Two Column</b><br><a href="assets/pdf-templates/two-column.pdf">查看 PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-single-column.pdf"><img src="assets/pdf-templates/modern-single-column.webp" alt="Modern template" width="250"></a><br><b>Modern</b><br><a href="assets/pdf-templates/modern-single-column.pdf">查看 PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-two-column.pdf"><img src="assets/pdf-templates/modern-two-column.webp" alt="Modern Two Column template" width="250"></a><br><b>Modern Two Column</b><br><a href="assets/pdf-templates/modern-two-column.pdf">查看 PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/latex.pdf"><img src="assets/pdf-templates/latex.webp" alt="LaTeX template" width="250"></a><br><b>LaTeX</b><br><a href="assets/pdf-templates/latex.pdf">查看 PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/clean.pdf"><img src="assets/pdf-templates/clean.webp" alt="Clean template" width="250"></a><br><b>Clean</b><br><a href="assets/pdf-templates/clean.pdf">查看 PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid.pdf"><img src="assets/pdf-templates/vivid.webp" alt="Vivid template" width="250"></a><br><b>Vivid</b><br><a href="assets/pdf-templates/vivid.pdf">查看 PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid-single.pdf"><img src="assets/pdf-templates/vivid-single.webp" alt="Vivid Single Column template" width="250"></a><br><b>Vivid Single Column</b><br><a href="assets/pdf-templates/vivid-single.pdf">查看 PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-deedy.pdf"><img src="assets/pdf-templates/modern-deedy.webp" alt="Modern Deedy template" width="250"></a><br><b>Modern Deedy</b><br><a href="assets/pdf-templates/modern-deedy.pdf">查看 PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/deedy.pdf"><img src="assets/pdf-templates/deedy.webp" alt="Deedy template" width="250"></a><br><b>Deedy</b><br><a href="assets/pdf-templates/deedy.pdf">查看 PDF</a></td>
</tr>
</table>

### 国际化

- **多语言 UI**：界面支持英语、西班牙语、中文、日语、巴西葡萄牙语、法语、韩语与阿拉伯语（从右到左）
- **多语言内容**：可按你偏好的语言生成简历与求职信

### 路线图

如果你有建议或功能需求，欢迎在 GitHub 提 Issue，或加入我们的 [Discord](https://dsc.gg/resume-matcher) 讨论。

- 可视化关键词高亮
- 用于打造量化、可落地简历内容的 AI 画布（AI Canvas）
- 多职位描述联合优化

## 软件工程师简历指南

[Resume Matcher 博客](https://resumematcher.fyi/zh/blog/)为开发者准备了简历写作指南，从第一份实习简历到 FAANG 投递：

- [软件工程师简历](https://resumematcher.fyi/zh/blog/software-engineer-resume/)：一页简历模板、两份带注解的范例和各部分写法
- [计算机专业简历](https://resumematcher.fyi/zh/blog/computer-science-resume/)：写给在校生和应届生，用项目和实习经历撑起简历
- [FAANG 简历](https://resumematcher.fyi/zh/blog/faang-resume/)：Google、Meta 和 Amazon 在自家招聘页面上说明的筛选标准
- [LaTeX 简历](https://resumematcher.fyi/zh/blog/latex-resume/)：Jake's、sb2nov 和 Awesome-CV 模板、Overleaf，以及解析器如何读取 PDF
- [开源简历生成器](https://resumematcher.fyi/zh/blog/open-source-resume-builders/)：Reactive Resume、RenderCV、YAMLResume、Awesome-CV 等工具对比
- [主简历](https://resumematcher.fyi/zh/blog/master-resume/)：一份完整的简历，每次投递都从它定制
- [根据职位描述定制简历](https://resumematcher.fyi/zh/blog/how-to-match-your-resume-to-a-job-description/)：分步骤的方法
- [用 Ollama 在本地私密定制简历](https://resumematcher.fyi/zh/blog/local-ai-resume-tailoring-ollama/)：简历始终留在你自己的电脑上
- [什么是 ATS 分数？](https://resumematcher.fyi/zh/blog/what-is-an-ats-score/)：简历检测工具怎么算分，附 Resume Matcher 的公式
- [用 ChatGPT 定制简历的提示词](https://resumematcher.fyi/zh/blog/tailor-resume-with-chatgpt-claude/)：适用于 ChatGPT 和 Claude、不编造经历的提示词

<a id="how-to-install"></a>

## 如何安装

![Installation](assets/how_to_install_resumematcher.webp)

<a id="前置条件"></a>

你需要 Python 3.14+、Node.js 26.15.1（在 `.nvmrc` 中固定）和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。完整的安装步骤、Windows 11 与故障排查请查看 **[安装文档](SETUP.zh-CN.md)**（也提供 [English](SETUP.md) / [Español](SETUP.es.md) / [日本語](SETUP.ja.md) / [Português (BR)](SETUP.pt-BR.md)）。

### 快速开始

适用于 MacOS、WSL 与 Ubuntu 的最快方式：

```bash
# 克隆仓库
git clone https://github.com/srbhr/Resume-Matcher.git
cd Resume-Matcher

# 后端（终端 1）
cd apps/backend
cp .env.example .env        # 配置你的 AI 提供商
uv sync                      # 安装依赖
uv run app

# 前端（终端 2）
cd apps/frontend
npm install
npm run dev
```

打开 **<http://localhost:3000>**，并在 Settings 中配置你的 AI 提供商。Windows 11 用户请参阅 [Windows 11 安装](SETUP.zh-CN.md#windows-11-setup)。

### 支持的 AI 提供商

| 提供商 | 本地/云 | 说明 |
|--------|---------|------|
| **你的编码智能体** | 本地 | 无需 API Key。由 Claude Code、Codex、Cursor 或 Copilot 完成 AI 工作，Resume Matcher 负责保存、检查和渲染结果。[配置（英文）](SETUP.md#use-resume-matcher-with-a-coding-agent) |
| **Ollama** | 本地 | 免费，在你的机器上运行 |
| **Claude 订阅（通过 Claude Code）** | 云（通过本地 CLI） | 无需 API Key。Anthropic 不允许第三方应用通过 Claude Free、Pro 或 Max 订阅转发请求，而此选项可能属于这种情况。[使用前请先阅读（英文）](SETUP.md#option-d-your-claude-subscription-via-claude-code) |
| **ChatGPT 订阅（Sign in with ChatGPT）** | 云 | 社区贡献。使用你的 ChatGPT Plus 或 Pro 订阅，无需 API Key。[配置](SETUP.zh-CN.md#option-c-your-chatgpt-plan-sign-in-with-chatgpt) |
| **OpenAI**、**Anthropic**、**Google Gemini**、**OpenRouter**、**DeepSeek**、**Groq** | 云 | 需要 API Key。[配置](SETUP.zh-CN.md#configuring-your-ai-provider) |

### Docker 部署

官方镜像支持 `linux/amd64` 和 `linux/arm64`，发布为 `ghcr.io/srbhr/resume-matcher` 和 `srbhr/resume-matcher`：

```bash
docker run --name resume-matcher \
  -p 127.0.0.1:3000:3000 \
  -v resume-data:/app/backend/data \
  ghcr.io/srbhr/resume-matcher:latest
```

打开 <http://localhost:3000>。[安装文档](SETUP.zh-CN.md#docker-deployment) 介绍了 Docker Compose；[SETUP.md](SETUP.md#docker-deployment)（英文）还介绍了如何固定版本、在 Docker 中使用 Ollama 以及从其他设备访问。

### 技术栈

| 组件 | 技术 |
|------|------|
| 后端 | FastAPI、Python 3.14+、LiteLLM |
| 前端 | Next.js 15、React 19、TypeScript |
| 数据库 | TinyDB（JSON 文件存储） |
| 样式 | Tailwind CSS 4、Swiss International Style |
| PDF | Playwright 驱动的无头 Chromium |

## 参与贡献

![how to contribute](assets/how_to_contribute.webp)

我们欢迎所有人的贡献！无论你是开发者、设计师，还是希望帮忙的用户。所有贡献者都会展示在我们官网的 [about 页面](https://resumematcher.fyi/about/)，也会显示在 GitHub README 中。

如果你希望参与未来规划的功能，可以先看看路线图。若你有建议或功能需求，欢迎在 GitHub 提 Issue，并在我们的 [Discord](https://dsc.gg/resume-matcher) 讨论。

<a id="contributors"></a>

## 贡献者

![Contributors](assets/contributors.webp)

<a href="https://github.com/srbhr/Resume-Matcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=srbhr/Resume-Matcher" />
</a>

<br/>

<details>
  <summary><kbd>Star 历史</kbd></summary>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
    <img width="100%" src="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
  </picture>
</details>

## 研究中的使用

研究人员在招聘相关研究中使用或引用过 Resume Matcher 的早期版本：

- [Two Tickets are Better than One](https://proceedings.mlr.press/v267/cohen25a.html)（ICML 2025）用它为简历评分。
- [The Value of Non-Traditional Credentials in the Labor Market](https://arxiv.org/abs/2405.00247)（预印本）用它为候选人档案评分。
- [PopResume](https://aclanthology.org/2026.emnlp-main.2/)（EMNLP 2026）引用了它的评分方法。

如需引用 Resume Matcher，请使用 [CITATION.cff](CITATION.cff) 或 GitHub 的「Cite this repository」按钮。

## Resume Matcher 是 [Vercel Open Source Program](https://vercel.com/oss) 的一部分

![Vercel OSS Program](https://vercel.com/oss/program-badge.svg)
