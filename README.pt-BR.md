<div align="center">

[![Resume Matcher](assets/header.webp)](https://resumematcher.fyi/)

# Resume Matcher

[𝙹𝚘𝚒𝚗 𝙳𝚒𝚜𝚌𝚘𝚛𝚍](https://dsc.gg/resume-matcher) ✦ [𝚆𝚎𝚋𝚜𝚒𝚝𝚎](https://resumematcher.fyi/) ✦ [𝙷𝚘𝚠 𝚝𝚘 𝙸𝚗𝚜𝚝𝚊𝚕𝚕](https://resumematcher.fyi/docs/installation/) ✦ [𝙲𝚘𝚗𝚝𝚛𝚒𝚋𝚞𝚝𝚘𝚛𝚜](#contributors) ✦ [𝚂𝚙𝚘𝚗𝚜𝚘𝚛](#sponsors) ✦ [𝚃𝚠𝚒𝚝𝚝𝚎𝚛/𝚇](https://x.com/srbhrr) ✦ [𝙻𝚒𝚗𝚔𝚎𝚍𝙸𝚗](https://www.linkedin.com/company/resume-matcher/) ✦ [𝙲𝚛𝚎𝚊𝚝𝚘𝚛](https://srbhr.com)

[English](README.md) | [Español](README.es.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | **Português (BR)**

Gerador de currículos (CV) gratuito e de código aberto que adapta o seu currículo a cada descrição de vaga. Uma camada de IA auto-hospedada para Claude, ChatGPT, DeepSeek, Kimi, GLM, Gemma e outros LLMs, locais ou remotos.

![Resume Matcher Demo](assets/resume-matcher-v2.gif)

<details>
<summary>Assistir ao vídeo (MP4, 60 fps)</summary>
<br>

[Baixar o MP4](assets/resume-matcher-v2.mp4)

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
> O projeto precisa da sua ajuda e do seu apoio. Se você puder doar um valor pequeno, isso me ajuda a continuar desenvolvendo e melhorando o Resume Matcher.

<div align="center">

<a href="https://github.com/sponsors/srbhr"><img src="assets/badges/sponsor.webp" alt="Sponsor on GitHub" height="56"></a> <a href="https://www.buymeacoffee.com/srbhr"><img src="assets/badges/coffee.webp" alt="Buy me a coffee" height="56"></a>

</div>

## Primeiros passos

Você mantém um currículo mestre, e o Resume Matcher adapta uma cópia dele para cada vaga a que você se candidata. Para instalar, veja [Como instalar](#how-to-install).

### Como funciona

1. **Envie** o seu currículo mestre (PDF ou DOCX).
2. **Cole** a descrição da vaga que você tem em mente.
3. **Revise** as mudanças sugeridas pela IA e o conteúdo adaptado.
4. **Gere** uma carta de apresentação e, se quiser, a preparação para a entrevista.
5. **Personalize** o layout e as seções ao seu gosto.
6. **Exporte** um PDF no template de sua preferência.

### Feito para engenheiros de software

Instalar o Resume Matcher exige um terminal, então a maioria de quem o usa escreve software. Ele se encaixa no jeito como você já trabalha:

- **Roda na sua máquina.** Um backend FastAPI, um frontend Next.js e um arquivo SQLite. Clone o repositório ou suba um único contêiner Docker. Você não cria conta, e o seu currículo fica no seu próprio banco de dados.
- **Você escolhe o modelo.** Use uma chave de API da OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter ou Groq, ou rode um modelo local com o Ollama para que o seu currículo nunca saia da máquina.
- **O Claude Code pode operá-lo.** O [servidor MCP](SETUP.pt-BR.md#use-resume-matcher-from-claude-code-or-claude-desktop-mcp) permite que o Claude Code, o Cursor ou o Codex escrevam o currículo adaptado enquanto o Resume Matcher armazena, verifica e renderiza o resultado, sem chave de API de LLM.
- **Ele se prende à sua experiência real.** Os prompts de adaptação proíbem acrescentar habilidades, ferramentas, empregadores ou métricas que não estejam no seu currículo mestre.
- **As pontuações são código simples.** A pontuação ATS ([`services/ats.py`](apps/backend/app/services/ats.py)) e a verificação ATS ([`services/ats_parse/`](apps/backend/app/services/ats_parse/)) não fazem nenhuma chamada a LLM. A verificação ATS passa o seu PDF pelo pdfminer para mostrar o que um sistema de rastreamento de candidatos (ATS) extrairia.
- **Os templates parecem currículos de engenharia.** Deedy, Modern Deedy e um layout no estilo LaTeX ficam ao lado de opções de coluna única e de duas colunas. Sete dos designs também estão disponíveis como projetos pdfLaTeX editáveis para o Overleaf em [resume-matcher-templates](https://github.com/resume-matcher/resume-matcher-templates).

### Fique por dentro

[![Discord](assets/resume_matcher_discord.webp)](https://dsc.gg/resume-matcher)

Entre no nosso [Discord](https://dsc.gg/resume-matcher) para discussões, pedidos de recursos e suporte da comunidade.

[![LinkedIn](assets/resume_matcher_linkedin.webp)](https://www.linkedin.com/company/resume-matcher/)

Siga-nos no [LinkedIn](https://www.linkedin.com/company/resume-matcher/) para novidades.

![Star Resume Matcher](assets/star_resume_matcher.webp)

Dê uma estrela no repositório para apoiar o desenvolvimento e ser avisado de novas versões.

<a id="sponsors"></a>

## Patrocinadores

![Resume Matcher sponsors](assets/sponsors.webp)

A [**Apideck**](https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) e a [**Exa**](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>) patrocinam o Resume Matcher.

<a href="https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors"><img src="assets/badges/apideck.webp" alt="Visit Apideck" height="56"></a> <a href="https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37"><img src="assets/badges/exa.webp" alt="Visit Exa" height="56"></a>

![Exa logo](https://exa.imgix.net/site/brand/exa-mark-email.png)

Sponsored by **Exa**, the search engine for AI. [Try Exa Search →](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>)

Patrocinadores e programas anteriores:

- [**Vercel**](https://vercel.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors): o Resume Matcher faz parte do programa Vercel OSS (Summer 2025).
- [**Cubic**](https://cubic.dev?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) e [**Kilo Code**](https://kilo.ai?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors): revisões de código com IA nos nossos pull requests. A Kilo Code também ofereceu créditos de programação.
- **OpenAI** e **Anthropic**: o Resume Matcher participou dos programas de código aberto delas, que deram créditos gratuitos por um tempo limitado.

Esse apoio mantém o Resume Matcher gratuito. Para colocar a sua empresa aqui, leia o [Guia de Patrocínio](https://resumematcher.fyi/docs/sponsoring/).

<a id="support-the-development-by-donating"></a>

### Apoie como pessoa física

![Support Resume Matcher](assets/supporting_resume_matcher.webp)

Se o Resume Matcher ajudou na sua busca por emprego, você pode [patrocinar no GitHub](https://github.com/sponsors/srbhr) ou [me pagar um café](https://www.buymeacoffee.com/srbhr). Você será agradecido no README e no nosso site.

## Nota do criador

[![Saurabh Rai](assets/creators_note.webp)](https://srbhr.com)

Obrigado por conhecer o Resume Matcher. Se você quiser se conectar, colaborar ou só dar um oi, fique à vontade para entrar em contato.
~ **Saurabh Rai**

<a href="https://www.linkedin.com/in/srbhr/"><img src="assets/badges/follow-linkedin.webp" alt="Follow Saurabh Rai on LinkedIn" height="56"></a> <a href="https://x.com/srbhrr"><img src="assets/badges/follow-x.webp" alt="Follow Saurabh Rai on X" height="56"></a> <a href="https://github.com/srbhr"><img src="assets/badges/follow-github.webp" alt="Follow Saurabh Rai on GitHub" height="56"></a>

## Principais recursos

![resume_matcher_features](assets/features.webp)

<a id="recursos-essenciais"></a>

### Currículo mestre

Envie o currículo que você já tem, e ele vira o seu currículo mestre: a versão completa de onde sai cada cópia adaptada. O Painel mostra o currículo mestre e as cópias adaptadas juntos.

![Dashboard with a master resume and seven tailored resumes](assets/step_2.webp)

### Construtor de currículos

![Resume Builder with the template picker and a live preview of a software engineer resume](assets/step_5.webp)

Cole uma descrição de vaga, e o Resume Matcher adapta o seu currículo mestre a essa função. Quem decide o resultado é você: edite o conteúdo sugerido, adicione ou remova seções, arraste as seções para outra ordem e troque de template.

### Gerador de cartas de apresentação

O Resume Matcher escreve uma carta de apresentação a partir da descrição da vaga e do seu currículo. Por padrão, ela abre com um gancho específico, traz dois ou três exemplos da sua experiência que combinam com a vaga, explica por que você combina com a empresa com base na descrição da vaga e termina com uma chamada para ação confiante, buscando ter entre 200 e 300 palavras. Ela adapta o tom e as convenções regionais quando as informações fornecidas dão contexto suficiente.

Ela só usa nomes, métricas, pesquisa sobre a empresa e motivações pessoais quando as informações que você forneceu os sustentam. Um prompt personalizado de carta de apresentação em Configurações continua substituindo o padrão. A abordagem é adaptada da [skill resume-cover-letter da jezweb](https://github.com/jezweb/claude-skills/blob/main/plugins/writing/skills/resume-cover-letter/SKILL.md).

![Cover letter editor next to its PDF preview](assets/cover_letter.webp)

### Preparação para entrevistas

Com um currículo adaptado em mãos, o Resume Matcher pode preparar você para a entrevista. A preparação é feita a partir desse currículo e da descrição da vaga:

- como a sua experiência se encaixa na vaga;
- perguntas que o entrevistador pode fazer sobre o seu currículo e os seus projetos, com os pontos a cobrir em cada resposta;
- lacunas de habilidades que vale a pena preparar, e como prepará-las;
- pontos para você levantar na conversa.

Gere a preparação na aba Preparação para entrevista do Construtor, ou ative a geração automática em Configurações.

### Fila de personalização

Vai se candidatar a várias vagas? Cole as descrições delas na página Fila de personalização, e o Resume Matcher adapta o seu currículo mestre a cada uma, uma de cada vez, em segundo plano. Ele lê o cargo, a empresa e o ID da vaga de cada descrição sem chamar IA, e você pode corrigi-los. Um intervalo opcional de 0 a 60 segundos entre as vagas reduz o risco de atingir os limites de taxa do seu provedor. As vagas na fila ficam salvas no banco de dados, então continuam depois de uma reinicialização.

### Pontuação ATS, verificação ATS e destaque de palavras-chave

Um sistema de rastreamento de candidatos (ATS, na sigla em inglês) é o software que as empresas usam para triar candidaturas. Três ferramentas mostram como o seu currículo aparece para um deles, e nenhuma chama um modelo de IA:

- **Destaque de palavras-chave:** a aba Análise de vaga (JD Match) mostra a descrição da vaga ao lado do seu currículo e destaca as palavras-chave em comum.
- **Pontuação ATS:** a mesma aba dá ao seu currículo uma nota de 0 a 100: correspondência de palavras-chave (40%), cobertura de habilidades (20%), correspondência do título da vaga (15%), completude das seções (15%) e consistência das datas (10%). Ela lista as palavras-chave que faltam e aponta as que o seu currículo mestre já tem, para que você possa incluí-las sem inventar nada.
- **Verificação ATS:** a aba Verificação ATS (ATS Check) renderiza o seu PDF e lê o texto de volta do mesmo jeito que o extrator de texto de um ATS, e depois informa a legibilidade para o parser, a ordem de leitura, os dados de contato e os títulos das seções.

[O que é uma pontuação ATS?](https://resumematcher.fyi/blog/what-is-an-ats-score/) explica as fórmulas.

![JD Match tab with the ATS score breakdown and matching keywords highlighted](assets/keyword_highlighter.webp)

### Exportação em PDF

Exporte o seu currículo adaptado e a sua carta de apresentação em PDF.

### Templates

Todo template exporta um PDF baseado em texto, em A4 ou US Letter, que os sistemas de rastreamento de candidatos conseguem interpretar. Clique em uma prévia para abrir o PDF de exemplo.

<table>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/single-column.pdf"><img src="assets/pdf-templates/single-column.webp" alt="Single Column template" width="250"></a><br><b>Single Column</b><br><a href="assets/pdf-templates/single-column.pdf">Ver PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/two-column.pdf"><img src="assets/pdf-templates/two-column.webp" alt="Two Column template" width="250"></a><br><b>Two Column</b><br><a href="assets/pdf-templates/two-column.pdf">Ver PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-single-column.pdf"><img src="assets/pdf-templates/modern-single-column.webp" alt="Modern template" width="250"></a><br><b>Modern</b><br><a href="assets/pdf-templates/modern-single-column.pdf">Ver PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-two-column.pdf"><img src="assets/pdf-templates/modern-two-column.webp" alt="Modern Two Column template" width="250"></a><br><b>Modern Two Column</b><br><a href="assets/pdf-templates/modern-two-column.pdf">Ver PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/latex.pdf"><img src="assets/pdf-templates/latex.webp" alt="LaTeX template" width="250"></a><br><b>LaTeX</b><br><a href="assets/pdf-templates/latex.pdf">Ver PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/clean.pdf"><img src="assets/pdf-templates/clean.webp" alt="Clean template" width="250"></a><br><b>Clean</b><br><a href="assets/pdf-templates/clean.pdf">Ver PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid.pdf"><img src="assets/pdf-templates/vivid.webp" alt="Vivid template" width="250"></a><br><b>Vivid</b><br><a href="assets/pdf-templates/vivid.pdf">Ver PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/vivid-single.pdf"><img src="assets/pdf-templates/vivid-single.webp" alt="Vivid Single Column template" width="250"></a><br><b>Vivid Single Column</b><br><a href="assets/pdf-templates/vivid-single.pdf">Ver PDF</a></td>
<td align="center" width="33%"><a href="assets/pdf-templates/modern-deedy.pdf"><img src="assets/pdf-templates/modern-deedy.webp" alt="Modern Deedy template" width="250"></a><br><b>Modern Deedy</b><br><a href="assets/pdf-templates/modern-deedy.pdf">Ver PDF</a></td>
</tr>
<tr>
<td align="center" width="33%"><a href="assets/pdf-templates/deedy.pdf"><img src="assets/pdf-templates/deedy.webp" alt="Deedy template" width="250"></a><br><b>Deedy</b><br><a href="assets/pdf-templates/deedy.pdf">Ver PDF</a></td>
</tr>
</table>

### Internacionalização

- **Interface multilíngue**: interface disponível em inglês, espanhol, chinês, japonês, português do Brasil, francês, coreano e árabe (da direita para a esquerda)
- **Conteúdo multilíngue**: gere currículos e cartas de apresentação no idioma de sua preferência

### Roadmap

Se você tiver sugestões ou pedidos de recursos, fique à vontade para abrir uma issue no GitHub ou conversar no nosso servidor do [Discord](https://dsc.gg/resume-matcher).

- AI Canvas para criar conteúdo de currículo impactante e orientado por métricas
- Gerador de templates de e-mail para candidaturas
- Otimização para várias descrições de vaga

## Guias de currículo para engenheiros de software

O [blog do Resume Matcher](https://resumematcher.fyi/blog/) tem guias de escrita para desenvolvedores, do currículo do primeiro estágio a uma candidatura para a FAANG:

- [Currículo de engenheiro de software](https://resumematcher.fyi/blog/software-engineer-resume/): um template de uma página, dois exemplos comentados e conselhos para cada seção
- [Currículo de ciência da computação](https://resumematcher.fyi/blog/computer-science-resume/): para estudantes e recém-formados, construído a partir de projetos e estágios
- [Currículo para a FAANG](https://resumematcher.fyi/blog/faang-resume/): o que Google, Meta e Amazon dizem que avaliam, segundo as próprias páginas de carreiras
- [Currículo em LaTeX](https://resumematcher.fyi/blog/latex-resume/): Jake's, sb2nov e Awesome-CV, Overleaf, e como um parser lê o PDF
- [Geradores de currículo de código aberto](https://resumematcher.fyi/blog/open-source-resume-builders/): Reactive Resume, RenderCV, YAMLResume, Awesome-CV e outros comparados
- [Currículo mestre](https://resumematcher.fyi/blog/master-resume/): o currículo completo a partir do qual você adapta cada candidatura
- [Adapte o seu currículo a uma descrição de vaga](https://resumematcher.fyi/blog/how-to-match-your-resume-to-a-job-description/): o método, passo a passo
- [Adaptação de currículo com IA privada usando o Ollama](https://resumematcher.fyi/blog/local-ai-resume-tailoring-ollama/): mantenha o seu currículo na sua própria máquina
- [O que é uma pontuação ATS?](https://resumematcher.fyi/blog/what-is-an-ats-score/): como os verificadores de currículo calculam uma pontuação, com as fórmulas do Resume Matcher
- [Prompts do ChatGPT para adaptar currículos](https://resumematcher.fyi/blog/tailor-resume-with-chatgpt-claude/): prompts para ChatGPT e Claude que não inventam experiência

<a id="how-to-install"></a>

## Como instalar

![Installation](assets/how_to_install_resumematcher.webp)

<a id="pré-requisitos"></a>

Você precisa de Python 3.14+, Node.js 26.15.1 (fixada em `.nvmrc`) e [uv](https://docs.astral.sh/uv/getting-started/installation/). Para a instalação completa, o Windows 11 e a solução de problemas, veja **[SETUP.pt-BR.md](SETUP.pt-BR.md)**. Também disponível em [English](SETUP.md), [Español](SETUP.es.md), [简体中文](SETUP.zh-CN.md) e [日本語](SETUP.ja.md).

### Início rápido

O mais rápido para usuários de MacOS, WSL e Ubuntu:

```bash
# Clone o repositório
git clone https://github.com/srbhr/Resume-Matcher.git
cd Resume-Matcher

# Backend (Terminal 1)
cd apps/backend
cp .env.example .env        # Configure seu provedor de IA
uv sync                      # Instala as dependências
uv run app

# Frontend (Terminal 2)
cd apps/frontend
npm install
npm run dev
```

Abra **<http://localhost:3000>** e configure o seu provedor de IA em Configurações. No Windows 11, veja [Instalação no Windows 11](SETUP.pt-BR.md#windows-11-setup).

### Provedores de IA compatíveis

| Provedor | Local/Nuvem | Observações |
|----------|-------------|-------------|
| **Seu agente de código** | Local | Sem chave de API. O Claude Code, o Codex, o Cursor ou o Copilot faz o trabalho de IA, e o Resume Matcher armazena, verifica e renderiza o resultado. [Configuração](SETUP.pt-BR.md#use-resume-matcher-with-a-coding-agent) |
| **Ollama** | Local | Gratuito, roda na sua máquina |
| **Assinatura do Claude (via Claude Code)** | Nuvem (via CLI local) | Sem chave de API. A Anthropic não permite que apps de terceiros encaminhem requisições pelos planos Claude Free, Pro ou Max, e esta opção pode ser considerada um deles. [Leia antes de usar](SETUP.pt-BR.md#option-d-your-claude-subscription-via-claude-code) |
| **Plano do ChatGPT (Sign in with ChatGPT)** | Nuvem | Criado pela comunidade. Usa o seu plano ChatGPT Plus ou Pro, sem chave de API. [Configuração](SETUP.pt-BR.md#option-c-your-chatgpt-plan-sign-in-with-chatgpt) |
| **OpenAI**, **Anthropic**, **Google Gemini**, **OpenRouter**, **DeepSeek**, **Groq** | Nuvem | Exige uma chave de API. [Configuração](SETUP.pt-BR.md#configuring-your-ai-provider) |

### Deploy com Docker

Imagens oficiais para `linux/amd64` e `linux/arm64` são publicadas como `ghcr.io/srbhr/resume-matcher` e `srbhr/resume-matcher`:

```bash
docker run --name resume-matcher \
  -p 127.0.0.1:3000:3000 \
  -v resume-data:/app/backend/data \
  ghcr.io/srbhr/resume-matcher:latest
```

Abra <http://localhost:3000>. O [SETUP.pt-BR.md](SETUP.pt-BR.md#docker-deployment) explica o Docker Compose, como fixar uma versão, o Ollama no Docker e como abrir o app de outro dispositivo.

### Stack tecnológica

| Componente | Tecnologia |
|-----------|------------|
| Backend | FastAPI, Python 3.14+, LiteLLM |
| Frontend | Next.js 16, React 19, TypeScript |
| Banco de dados | SQLite por padrão, PostgreSQL opcional (SQLAlchemy 2.0) |
| Estilização | Tailwind CSS 4, Swiss International Style |
| PDF | Chromium headless via Playwright |

## Junte-se a nós e contribua

![how to contribute](assets/how_to_contribute.webp)

Contribuições de todos são bem-vindas! Seja você uma pessoa desenvolvedora, designer ou apenas alguém que quer ajudar. Todos os contribuidores estão listados na [página sobre](https://resumematcher.fyi/about/) do nosso site e no README do GitHub aqui.

Confira o roadmap se quiser trabalhar nos recursos planejados para o futuro. Se você tiver sugestões ou pedidos de recursos, fique à vontade para abrir uma issue no GitHub e discutir no nosso servidor do [Discord](https://dsc.gg/resume-matcher).

<a id="contributors"></a>

## Contribuidores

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

## Uso em pesquisas

Pesquisadores usaram ou citaram versões anteriores do Resume Matcher em estudos sobre contratação:

- [Two Tickets are Better than One](https://proceedings.mlr.press/v267/cohen25a.html) (ICML 2025) usou a ferramenta para pontuar currículos.
- [The Value of Non-Traditional Credentials in the Labor Market](https://arxiv.org/abs/2405.00247) (preprint) usou a ferramenta para pontuar perfis de candidatos.
- [PopResume](https://aclanthology.org/2026.emnlp-main.2/) (EMNLP 2026) cita a abordagem de pontuação da ferramenta.

Para citar o Resume Matcher, use o [CITATION.cff](CITATION.cff) ou o botão "Cite this repository" do GitHub.

## O Resume Matcher faz parte do [Vercel Open Source Program](https://vercel.com/oss)

![Vercel OSS Program](https://vercel.com/oss/program-badge.svg)
