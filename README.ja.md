<div align="center">

[![Resume Matcher](assets/header.webp)](https://resumematcher.fyi/)

# Resume Matcher

[English](README.md) | [Español](README.es.md) | [简体中文](README.zh-CN.md) | **日本語** | [Português (BR)](README.pt-BR.md)

[𝙹𝚘𝚒𝚗 𝙳𝚒𝚜𝚌𝚘𝚛𝚍](https://dsc.gg/resume-matcher) ✦ [𝚆𝚎𝚋𝚜𝚒𝚝𝚎](https://resumematcher.fyi/) ✦ [𝙷𝚘𝚠 𝚝𝚘 𝙸𝚗𝚜𝚝𝚊𝚕𝚕](https://resumematcher.fyi/docs/installation/) ✦ [𝙲𝚘𝚗𝚝𝚛𝚒𝚋𝚞𝚝𝚘𝚛𝚜](#contributors) ✦ [𝚂𝚙𝚘𝚗𝚜𝚘𝚛](#sponsors) ✦ [𝚃𝚠𝚒𝚝𝚝𝚎𝚛/𝚇](https://x.com/srbhrr) ✦ [𝙻𝚒𝚗𝚔𝚎𝚍𝙸𝚗](https://www.linkedin.com/company/resume-matcher/) ✦ [𝙲𝚛𝚎𝚊𝚝𝚘𝚛](https://srbhr.com)

無料のオープンソース履歴書ビルダー。求人票ごとに履歴書（レジュメ）を最適化します。Claude、ChatGPT、DeepSeek、Kimi、GLM、Gemma などのローカル／リモート LLM に対応した、セルフホスト型の AI ツールです。

![Resume Matcher Demo](assets/resume-matcher-v2.gif)

<details>
<summary>動画を見る（MP4、60 fps）</summary>
<br>

[MP4 をダウンロード](assets/resume-matcher-v2.mp4)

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
> 本プロジェクトには皆さまの支援が必要です。少額でもご寄付いただけると、Resume Matcher の開発と改善を続ける力になります。

<div align="center">

<a href="https://github.com/sponsors/srbhr"><img src="assets/badges/sponsor.webp" alt="Sponsor on GitHub" height="56"></a> <a href="https://www.buymeacoffee.com/srbhr"><img src="assets/badges/coffee.webp" alt="Buy me a coffee" height="56"></a>

</div>

## はじめに

マスター履歴書を 1 つ用意すれば、Resume Matcher が応募する求人ごとにそのコピーを最適化します。セットアップは [インストール方法](#how-to-install) を参照してください。

### 仕組み

1. **アップロード**：マスター履歴書（PDF / DOCX）
2. **貼り付け**：応募先の求人票（Job Description）
3. **確認**：AI が提案した変更と最適化した内容
4. **生成**：カバーレターと、必要に応じて面接準備
5. **調整**：レイアウトやセクションを好みに合わせてカスタマイズ
6. **書き出し**：好みのテンプレートで PDF を出力

### ソフトウェアエンジニアのために

Resume Matcher のインストールにはターミナルが必要なので、使っている人の多くはソフトウェアを書く人です。普段の開発スタイルにそのまま馴染みます：

- **自分のマシンで動く。** FastAPI のバックエンド、Next.js のフロントエンド、SQLite ファイルだけです。リポジトリをクローンするか、Docker コンテナを 1 つ起動します。アカウント登録は不要で、履歴書は自分のデータベースに保存されます。
- **モデルは自分で選ぶ。** OpenAI、Anthropic、Gemini、DeepSeek、OpenRouter、Groq の API キーを使うか、Ollama でローカルモデルを動かせば、履歴書がマシンの外に出ることはありません。
- **Claude Code から操作できる。** [MCP サーバー](SETUP.ja.md#claude-code--claude-desktop-から-resume-matcher-を使うmcp)を使えば、Claude Code、Cursor、Codex が最適化した履歴書を書き、Resume Matcher が保存・チェック・レンダリングを担当します。LLM の API キーは不要です。
- **実際の経歴だけを使う。** 最適化用のプロンプトは、マスター履歴書にないスキル、ツール、会社名、数値の追加を禁止しています。
- **スコアは読めるコード。** ATS スコア（[`services/ats.py`](apps/backend/app/services/ats.py)）と ATS チェック（[`services/ats_parse/`](apps/backend/app/services/ats_parse/)）は LLM を呼び出しません。ATS チェックは pdfminer で PDF を読み取り、応募者追跡システム（ATS）が抽出する内容を表示します。
- **エンジニアらしいテンプレート。** 1 カラム・2 カラムに加えて、Deedy、Modern Deedy、LaTeX 風のレイアウトがあります。うち 7 つのデザインは、Overleaf で編集できる pdfLaTeX プロジェクトとして [resume-matcher-templates](https://github.com/resume-matcher/resume-matcher-templates) でも公開しています。

### コミュニティ

[![Discord](assets/resume_matcher_discord.webp)](https://dsc.gg/resume-matcher)

ディスカッション、要望、サポートは [Discord](https://dsc.gg/resume-matcher) へ。

[![LinkedIn](assets/resume_matcher_linkedin.webp)](https://www.linkedin.com/company/resume-matcher/)

最新情報は [LinkedIn](https://www.linkedin.com/company/resume-matcher/) でも発信しています。

![Star Resume Matcher](assets/star_resume_matcher.webp)

Star を付けていただけると開発の励みになります（リリース通知も受け取れます）。

<a id="sponsors"></a>

## スポンサー

![Resume Matcher sponsors](assets/sponsors.webp)

[**Apideck**](https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) と [**Exa**](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>) が Resume Matcher のスポンサーです。

<a href="https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors"><img src="assets/badges/apideck.webp" alt="Visit Apideck" height="56"></a> <a href="https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37"><img src="assets/badges/exa.webp" alt="Visit Exa" height="56"></a>

![Exa logo](https://exa.imgix.net/site/brand/exa-mark-email.png)

Sponsored by **Exa**, the search engine for AI. [Try Exa Search →](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>)

過去のスポンサーとプログラム：

- [**Vercel**](https://vercel.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors)：Resume Matcher は Vercel OSS プログラム（Summer 2025）に参加しています。
- [**Cubic**](https://cubic.dev?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) と [**Kilo Code**](https://kilo.ai?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors)：プルリクエストの AI コードレビュー。Kilo Code からはコーディングクレジットも提供いただきました。
- **OpenAI** と **Anthropic**：Resume Matcher は両社のオープンソースプログラムに参加し、期間限定で無料クレジットを受けました。

こうした支援が Resume Matcher を無料に保っています。企業として掲載をご希望の場合は [Sponsorship Guide](https://resumematcher.fyi/docs/sponsoring/) をご覧ください。

<a id="support-the-development-by-donating"></a>

### 個人として支援する

![Support Resume Matcher](assets/supporting_resume_matcher.webp)

Resume Matcher が就職活動の役に立ったなら、[GitHub でスポンサーになる](https://github.com/sponsors/srbhr)か[コーヒーをおごる](https://www.buymeacoffee.com/srbhr)ことで支援できます。README とウェブサイトで感謝の意をお伝えします。

## 制作者ノート

[![Saurabh Rai](assets/creators_note.webp)](https://srbhr.com)

Resume Matcher をご覧いただきありがとうございます。つながりやコラボレーション、あるいは挨拶だけでも、お気軽にご連絡ください。
~ **Saurabh Rai**

<a href="https://www.linkedin.com/in/srbhr/"><img src="assets/badges/follow-linkedin.webp" alt="Follow Saurabh Rai on LinkedIn" height="56"></a> <a href="https://x.com/srbhrr"><img src="assets/badges/follow-x.webp" alt="Follow Saurabh Rai on X" height="56"></a> <a href="https://github.com/srbhr"><img src="assets/badges/follow-github.webp" alt="Follow Saurabh Rai on GitHub" height="56"></a>

## 主な機能

![resume_matcher_features](assets/features.webp)

<a id="コア機能"></a>

### マスター履歴書

手元の履歴書をアップロードすると、それがマスター履歴書になります。最適化したコピーはすべて、この完全版から作られます。ダッシュボードには、マスター履歴書とその最適化コピーがまとめて表示されます。

![Dashboard with a master resume and seven tailored resumes](assets/step_2.webp)

### 履歴書ビルダー

![Resume Builder with the template picker and a live preview of a software engineer resume](assets/step_5.webp)

求人票を貼り付けると、Resume Matcher がマスター履歴書をその職種に合わせて最適化します。仕上げはあなた次第です。提案内容の編集、セクションの追加や削除、ドラッグでの並べ替え、テンプレートの切り替えができます。

### カバーレター生成

Resume Matcher は求人票と履歴書からカバーレターを書きます。標準では、具体的な書き出しで始め、職種に合う経験の例を 2〜3 個挙げ、求人票をもとにその会社に合う理由を説明し、自信のある行動喚起で締めくくります。長さの目安は 200〜300 語です。入力から十分な文脈が得られる場合は、トーンや地域ごとの慣習にも合わせます。

名前、数値、企業研究、個人的な動機は、入力した情報で裏付けられる場合にだけ使います。設定でカスタムのカバーレター用プロンプトを指定している場合は、引き続きそちらが優先されます。この書き方は [jezweb の resume-cover-letter スキル](https://github.com/jezweb/claude-skills/blob/main/plugins/writing/skills/resume-cover-letter/SKILL.md) をもとにしています。

![Cover letter editor next to its PDF preview](assets/cover_letter.webp)

### 面接準備

最適化した履歴書ができたら、Resume Matcher で面接の準備もできます。準備内容は、その履歴書と求人票をもとに作られます：

- 経歴がその職種にどう合うか
- 履歴書やプロジェクトについて面接官が聞きそうな質問と、各回答で押さえるポイント
- 準備しておきたいスキルのギャップと、その準備方法
- 面接で伝えたいポイント

履歴書ビルダーの「面接準備」タブから生成するか、設定で自動生成をオンにしてください。

### カスタマイズキュー

複数の求人に応募するなら、「カスタマイズキュー」ページに求人票をまとめて貼り付けてください。Resume Matcher がバックグラウンドで 1 件ずつ、マスター履歴書を最適化します。職種名、会社名、求人 ID は AI を使わずに各求人票から読み取り、あとから修正できます。求人ごとに 0〜60 秒の待機時間を任意で入れると、プロバイダのレート制限にかかるリスクを下げられます。キューに入った求人はデータベースに保存されるので、再起動後も処理が続きます。

### ATS スコア・ATS チェック・キーワードハイライト

応募者追跡システム（ATS）は、企業が応募書類の選考に使うソフトウェアです。次の 3 つのツールで、ATS から履歴書がどう見えるかを確認できます。どれも AI モデルを呼び出しません：

- **キーワードハイライト**：「JD一致」タブで求人票と履歴書を並べ、共通のキーワードをハイライトします。
- **ATS スコア**：同じタブで履歴書を 100 点満点で採点します。内訳はキーワード一致（40%）、スキルの網羅（20%）、職種名の一致（15%）、セクションの充足（15%）、日付形式の一貫性（10%）です。不足しているキーワードを一覧にし、そのうちマスター履歴書にすでにあるものを示すので、事実を足さずに追加できます。
- **ATS チェック**：「ATSチェック」タブで PDF を生成し、ATS のテキスト抽出と同じように文字を読み戻して、読み取りやすさ、読み順、連絡先、セクション見出しを報告します。

計算式は [What is an ATS score?](https://resumematcher.fyi/blog/what-is-an-ats-score/)（英語）で説明しています。

![JD Match tab with the ATS score breakdown and matching keywords highlighted](assets/keyword_highlighter.webp)

### PDF 出力

最適化した履歴書とカバーレターを PDF として出力できます。

### テンプレート

どのテンプレートも、ATS が読み取れるテキストベースの PDF を A4 または US Letter で出力します。プレビューをクリックすると、サンプル PDF が開きます。

<table>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/single-column.pdf"><img src="assets/pdf-templates/single-column.webp" alt="Single Column template" width="250"></a><br><b>Single Column</b><br><a href="assets/pdf-templates/single-column.pdf">PDF を見る</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/two-column.pdf"><img src="assets/pdf-templates/two-column.webp" alt="Two Column template" width="250"></a><br><b>Two Column</b><br><a href="assets/pdf-templates/two-column.pdf">PDF を見る</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-single-column.pdf"><img src="assets/pdf-templates/modern-single-column.webp" alt="Modern template" width="250"></a><br><b>Modern</b><br><a href="assets/pdf-templates/modern-single-column.pdf">PDF を見る</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-two-column.pdf"><img src="assets/pdf-templates/modern-two-column.webp" alt="Modern Two Column template" width="250"></a><br><b>Modern Two Column</b><br><a href="assets/pdf-templates/modern-two-column.pdf">PDF を見る</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/latex.pdf"><img src="assets/pdf-templates/latex.webp" alt="LaTeX template" width="250"></a><br><b>LaTeX</b><br><a href="assets/pdf-templates/latex.pdf">PDF を見る</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/clean.pdf"><img src="assets/pdf-templates/clean.webp" alt="Clean template" width="250"></a><br><b>Clean</b><br><a href="assets/pdf-templates/clean.pdf">PDF を見る</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid.pdf"><img src="assets/pdf-templates/vivid.webp" alt="Vivid template" width="250"></a><br><b>Vivid</b><br><a href="assets/pdf-templates/vivid.pdf">PDF を見る</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid-single.pdf"><img src="assets/pdf-templates/vivid-single.webp" alt="Vivid Single Column template" width="250"></a><br><b>Vivid Single Column</b><br><a href="assets/pdf-templates/vivid-single.pdf">PDF を見る</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-deedy.pdf"><img src="assets/pdf-templates/modern-deedy.webp" alt="Modern Deedy template" width="250"></a><br><b>Modern Deedy</b><br><a href="assets/pdf-templates/modern-deedy.pdf">PDF を見る</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/deedy.pdf"><img src="assets/pdf-templates/deedy.webp" alt="Deedy template" width="250"></a><br><b>Deedy</b><br><a href="assets/pdf-templates/deedy.pdf">PDF を見る</a></td>
</tr>
</table>

### 国際化

- **多言語 UI**：英語・スペイン語・中国語・日本語・ポルトガル語（ブラジル）・フランス語・韓国語・アラビア語（右から左）に対応
- **多言語コンテンツ**：希望言語で履歴書とカバーレターを生成

### ロードマップ

提案や機能要望があれば、GitHub に Issue を立てるか、[Discord](https://dsc.gg/resume-matcher) でご相談ください。

- キーワードの視覚的ハイライト
- 定量的でインパクトのある内容を作る AI Canvas
- 複数求人票の同時最適化

## ソフトウェアエンジニア向け履歴書ガイド

[Resume Matcher ブログ](https://resumematcher.fyi/blog/)（英語）では、初めてのインターン応募から FAANG への応募まで、開発者向けの履歴書ガイドを公開しています：

- [Software engineer resume](https://resumematcher.fyi/blog/software-engineer-resume/)：1 ページのテンプレート、注釈付きの例 2 つ、セクションごとの書き方
- [Computer science resume](https://resumematcher.fyi/blog/computer-science-resume/)：学生・新卒向け。プロジェクトとインターン経験で書く履歴書
- [FAANG resume](https://resumematcher.fyi/blog/faang-resume/)：Google、Meta、Amazon が自社の採用ページで挙げている選考基準
- [LaTeX resume](https://resumematcher.fyi/blog/latex-resume/)：Jake's、sb2nov、Awesome-CV、Overleaf、そしてパーサーが PDF をどう読むか
- [Open source resume builders](https://resumematcher.fyi/blog/open-source-resume-builders/)：Reactive Resume、RenderCV、YAMLResume、Awesome-CV などの比較
- [Master resume](https://resumematcher.fyi/blog/master-resume/)：すべての応募のもとになる、完全版の履歴書
- [Tailor your resume to a job description](https://resumematcher.fyi/blog/how-to-match-your-resume-to-a-job-description/)：求人票に合わせて最適化する手順
- [Private AI resume tailoring with Ollama](https://resumematcher.fyi/blog/local-ai-resume-tailoring-ollama/)：履歴書を自分のマシンから出さずに最適化する
- [What is an ATS score?](https://resumematcher.fyi/blog/what-is-an-ats-score/)：履歴書チェッカーのスコアの計算方法と Resume Matcher の計算式
- [ChatGPT prompts for resume tailoring](https://resumematcher.fyi/blog/tailor-resume-with-chatgpt-claude/)：経歴を捏造しない ChatGPT・Claude 用プロンプト

<a id="how-to-install"></a>

## インストール方法

![Installation](assets/how_to_install_resumematcher.webp)

<a id="前提条件"></a>

Python 3.14+、Node.js 26.15.1（`.nvmrc` で固定）、[uv](https://docs.astral.sh/uv/getting-started/installation/) が必要です。セットアップの全手順、Windows 11、トラブルシューティングは **[SETUP.ja.md](SETUP.ja.md)** を参照してください（[English](SETUP.md) / [Español](SETUP.es.md) / [简体中文](SETUP.zh-CN.md) / [Português (BR)](SETUP.pt-BR.md) も利用できます）。

### クイックスタート

MacOS / WSL / Ubuntu で最も手早い手順：

```bash
# リポジトリをクローン
git clone https://github.com/srbhr/Resume-Matcher.git
cd Resume-Matcher

# バックエンド（ターミナル 1）
cd apps/backend
cp .env.example .env        # AI プロバイダを設定
uv sync                      # 依存関係をインストール
uv run app

# フロントエンド（ターミナル 2）
cd apps/frontend
npm install
npm run dev
```

**<http://localhost:3000>** を開き、Settings で AI プロバイダを設定してください。Windows 11 では [Windows 11 でのセットアップ](SETUP.ja.md#windows-11-setup) を参照してください。

### 対応 AI プロバイダ

| プロバイダ | ローカル/クラウド | 備考 |
|------------|-------------------|------|
| **コーディングエージェント** | ローカル | API キー不要。Claude Code、Codex、Cursor、Copilot が AI の作業を行い、Resume Matcher が結果を保存・チェック・レンダリングします。[セットアップ（英語）](SETUP.md#use-resume-matcher-with-a-coding-agent) |
| **Ollama** | ローカル | 無料。手元のマシンで動作 |
| **Claude サブスクリプション（Claude Code 経由）** | クラウド（ローカル CLI 経由） | API キー不要。Anthropic はサードパーティ製アプリが Claude Free / Pro / Max プラン経由でリクエストを送ることを認めておらず、このオプションもそれに該当する可能性があります。[使う前に読む（英語）](SETUP.md#option-d-your-claude-subscription-via-claude-code) |
| **ChatGPT プラン（Sign in with ChatGPT）** | クラウド | コミュニティ製。ChatGPT Plus または Pro のプランを使い、API キーは不要。[セットアップ](SETUP.ja.md#option-c-your-chatgpt-plan-sign-in-with-chatgpt) |
| **OpenAI**、**Anthropic**、**Google Gemini**、**OpenRouter**、**DeepSeek**、**Groq** | クラウド | API キーが必要。[セットアップ](SETUP.ja.md#configuring-your-ai-provider) |

### Docker デプロイ

`linux/amd64` と `linux/arm64` 向けの公式イメージを `ghcr.io/srbhr/resume-matcher` と `srbhr/resume-matcher` として公開しています：

```bash
docker run --name resume-matcher \
  -p 127.0.0.1:3000:3000 \
  -v resume-data:/app/backend/data \
  ghcr.io/srbhr/resume-matcher:latest
```

<http://localhost:3000> を開いてください。Docker Compose は [SETUP.ja.md](SETUP.ja.md#docker-deployment) で、バージョンの固定、Docker での Ollama、他のデバイスからのアクセスは [SETUP.md](SETUP.md#docker-deployment)（英語）で説明しています。

### 技術スタック

| コンポーネント | 技術 |
|----------------|------|
| バックエンド | FastAPI、Python 3.14+、LiteLLM |
| フロントエンド | Next.js 15、React 19、TypeScript |
| データベース | TinyDB（JSON ファイル保存） |
| スタイリング | Tailwind CSS 4、Swiss International Style |
| PDF | Playwright による Headless Chromium |

## 参加・コントリビュート

![how to contribute](assets/how_to_contribute.webp)

どなたでもコントリビュート歓迎です。開発者・デザイナー・ユーザーを問わず、協力してくれる方を募集しています。コントリビューター一覧は、公式サイトの [about ページ](https://resumematcher.fyi/about/) と GitHub README に掲載されています。

ロードマップも参考にしてください。提案や機能要望があれば、GitHub で Issue を作成し、[Discord](https://dsc.gg/resume-matcher) でも議論できます。

<a id="contributors"></a>

## コントリビューター

![Contributors](assets/contributors.webp)

<a href="https://github.com/srbhr/Resume-Matcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=srbhr/Resume-Matcher" />
</a>

<br/>

<details>
  <summary><kbd>Star の推移</kbd></summary>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
    <img width="100%" src="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
  </picture>
</details>

## 研究での利用

採用に関する研究で、Resume Matcher の過去のバージョンが使用または引用されています：

- [Two Tickets are Better than One](https://proceedings.mlr.press/v267/cohen25a.html)（ICML 2025）：履歴書のスコア付けに使用。
- [The Value of Non-Traditional Credentials in the Labor Market](https://arxiv.org/abs/2405.00247)（プレプリント）：候補者プロフィールのスコア付けに使用。
- [PopResume](https://aclanthology.org/2026.emnlp-main.2/)（EMNLP 2026）：スコア付けの手法を引用。

Resume Matcher を引用する場合は、[CITATION.cff](CITATION.cff) または GitHub の「Cite this repository」ボタンをご利用ください。

## Resume Matcher は [Vercel Open Source Program](https://vercel.com/oss) の一部です

![Vercel OSS Program](https://vercel.com/oss/program-badge.svg)
