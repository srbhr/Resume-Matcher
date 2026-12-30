<div align="center">

[![Resume Matcher](assets/header.webp)](https://resumematcher.fyi/)

# Resume Matcher

[English](README.md) | **Español** | [简体中文](README.zh-CN.md) | [日本語](README.ja.md) | [Português (BR)](README.pt-BR.md)

[𝙹𝚘𝚒𝚗 𝙳𝚒𝚜𝚌𝚘𝚛𝚍](https://dsc.gg/resume-matcher) ✦ [𝚆𝚎𝚋𝚜𝚒𝚝𝚎](https://resumematcher.fyi/) ✦ [𝙷𝚘𝚠 𝚝𝚘 𝙸𝚗𝚜𝚝𝚊𝚕𝚕](https://resumematcher.fyi/docs/installation/) ✦ [𝙲𝚘𝚗𝚝𝚛𝚒𝚋𝚞𝚝𝚘𝚛𝚜](#contributors) ✦ [𝚂𝚙𝚘𝚗𝚜𝚘𝚛](#sponsors) ✦ [𝚃𝚠𝚒𝚝𝚝𝚎𝚛/𝚇](https://x.com/srbhrr) ✦ [𝙻𝚒𝚗𝚔𝚎𝚍𝙸𝚗](https://www.linkedin.com/company/resume-matcher/) ✦ [𝙲𝚛𝚎𝚊𝚝𝚘𝚛](https://srbhr.com)

Constructor de currículums gratuito y de código abierto que adapta tu currículum (CV u hoja de vida) a cada oferta de trabajo. Una herramienta de IA autoalojada que funciona con Claude, ChatGPT, DeepSeek, Kimi, GLM, Gemma y otros LLM, locales o remotos.

Esperamos convertir esto en **el VS Code para crear currículums**.

![Resume Matcher Demo](assets/resume-matcher-v2.gif)

<details>
<summary>Ver el video (MP4, 60 fps)</summary>
<br>

[Descargar el MP4](assets/resume-matcher-v2.mp4)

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
> El proyecto necesita tu ayuda y apoyo. Si puedes donar una pequeña cantidad, me ayudarás a seguir desarrollando y mejorando Resume Matcher.

<div align="center">

<a href="https://github.com/sponsors/srbhr"><img src="assets/badges/sponsor.webp" alt="Sponsor on GitHub" height="56"></a> <a href="https://www.buymeacoffee.com/srbhr"><img src="assets/badges/coffee.webp" alt="Buy me a coffee" height="56"></a>

</div>

## Primeros pasos

Tienes un currículum maestro, y Resume Matcher adapta una copia de él a cada empleo al que te postulas. Para instalarlo, consulta [Cómo instalar](#how-to-install).

### Cómo funciona

1. **Sube** tu currículum maestro (PDF o DOCX).
2. **Pega** la descripción del puesto al que apuntas.
3. **Revisa** los cambios que sugiere la IA y el contenido adaptado.
4. **Genera** una carta de presentación y, si quieres, la preparación para la entrevista.
5. **Personaliza** el diseño y las secciones a tu estilo.
6. **Exporta** un PDF con la plantilla que prefieras.

### Hecho para ingenieros de software

Instalar Resume Matcher requiere una terminal, así que la mayoría de quienes lo usan escriben software. Se adapta a tu forma de trabajar:

- **Corre en tu máquina.** Un backend FastAPI, un frontend Next.js y un archivo SQLite. Clona el repositorio o inicia un contenedor Docker. No creas ninguna cuenta y tu currículum se queda en tu propia base de datos.
- **Tú eliges el modelo.** Usa una API key de OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter o Groq, o ejecuta un modelo local con Ollama para que tu currículum nunca salga de tu máquina.
- **Claude Code puede manejarlo.** El [servidor MCP](SETUP.es.md#usar-resume-matcher-desde-claude-code-o-claude-desktop-mcp) permite que Claude Code, Cursor o Codex escriban el currículum adaptado mientras Resume Matcher lo guarda, lo revisa y lo renderiza, sin API key de LLM.
- **Se limita a tu experiencia real.** Los prompts de adaptación prohíben añadir habilidades, herramientas, empresas o métricas que no estén en tu currículum maestro.
- **Las puntuaciones son código que puedes leer.** La puntuación ATS ([`services/ats.py`](apps/backend/app/services/ats.py)) y la revisión ATS ([`services/ats_parse/`](apps/backend/app/services/ats_parse/)) no llaman a ningún LLM. La revisión ATS pasa tu PDF por pdfminer para mostrarte lo que extraería un sistema de seguimiento de candidatos (ATS).
- **Las plantillas parecen currículums de ingeniería.** Deedy, Modern Deedy y un diseño estilo LaTeX conviven con opciones de una y dos columnas. Siete de los diseños también existen como proyectos pdfLaTeX editables para Overleaf en [resume-matcher-templates](https://github.com/resume-matcher/resume-matcher-templates).

### Mantente conectado

[![Discord](assets/resume_matcher_discord.webp)](https://dsc.gg/resume-matcher)

Únete a nuestro [Discord](https://dsc.gg/resume-matcher) para discusiones, solicitudes de funcionalidades y soporte de la comunidad.

[![LinkedIn](assets/resume_matcher_linkedin.webp)](https://www.linkedin.com/company/resume-matcher/)

Síguenos en [LinkedIn](https://www.linkedin.com/company/resume-matcher/) para actualizaciones.

![Star Resume Matcher](assets/star_resume_matcher.webp)

Dale una estrella al repositorio para apoyar el desarrollo y recibir notificaciones de nuevas versiones.

<a id="sponsors"></a>

## Patrocinadores

![Resume Matcher sponsors](assets/sponsors.webp)

[**Apideck**](https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) y [**Exa**](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>) patrocinan Resume Matcher.

<a href="https://apideck.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors"><img src="assets/badges/apideck.webp" alt="Visit Apideck" height="56"></a> <a href="https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37"><img src="assets/badges/exa.webp" alt="Visit Exa" height="56"></a>

![Exa logo](https://exa.imgix.net/site/brand/exa-mark-email.png)

Sponsored by **Exa**, the search engine for AI. [Try Exa Search →](<https://exa.ai/?utm_source=github&utm_medium=readme&utm_campaign=oss_builder_grant&utm_content=oss_9f0c0b8c7974b6a0163114c846758c37>)

Patrocinadores y programas anteriores:

- [**Vercel**](https://vercel.com?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors): Resume Matcher forma parte del programa Vercel OSS (Summer 2025).
- [**Cubic**](https://cubic.dev?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors) y [**Kilo Code**](https://kilo.ai?utm_source=resumematcher&utm_medium=github&utm_campaign=sponsors): revisiones de código con IA en nuestros pull requests. Kilo Code también aportó créditos de programación.
- **OpenAI** y **Anthropic**: Resume Matcher participó en sus programas de código abierto, que le dieron créditos gratuitos durante un tiempo limitado.

Este apoyo mantiene Resume Matcher gratis. Para que tu empresa aparezca aquí, lee la [Sponsorship Guide](https://resumematcher.fyi/docs/sponsoring/).

<a id="support-the-development-by-donating"></a>

### Apoya como particular

![Support Resume Matcher](assets/supporting_resume_matcher.webp)

Si Resume Matcher te ayudó a buscar trabajo, puedes [patrocinar en GitHub](https://github.com/sponsors/srbhr) o [invitarme a un café](https://www.buymeacoffee.com/srbhr). Recibirás un agradecimiento en el README y en nuestro sitio web.

## Nota del Creador

[![Saurabh Rai](assets/creators_note.webp)](https://srbhr.com)

Gracias por visitar Resume Matcher. Si quieres conectar, colaborar o simplemente saludar, no dudes en contactarme.
~ **Saurabh Rai**

<a href="https://www.linkedin.com/in/srbhr/"><img src="assets/badges/follow-linkedin.webp" alt="Follow Saurabh Rai on LinkedIn" height="56"></a> <a href="https://x.com/srbhrr"><img src="assets/badges/follow-x.webp" alt="Follow Saurabh Rai on X" height="56"></a> <a href="https://github.com/srbhr"><img src="assets/badges/follow-github.webp" alt="Follow Saurabh Rai on GitHub" height="56"></a>

## Funciones clave

![resume_matcher_features](assets/features.webp)

<a id="funciones-principales"></a>

### Currículum maestro

Sube el currículum que ya tienes y se convierte en tu currículum maestro: la versión completa de la que parte cada copia adaptada. El Panel muestra el maestro y sus copias adaptadas juntos.

![Dashboard with a master resume and seven tailored resumes](assets/step_2.webp)

### Constructor de currículum

![Resume Builder with the template picker and a live preview of a software engineer resume](assets/step_5.webp)

Pega una descripción del puesto y Resume Matcher adapta tu currículum maestro a ese puesto. Tú decides el resultado: edita el contenido sugerido, añade o quita secciones, arrástralas a otro orden y cambia de plantilla.

### Generador de carta de presentación

Resume Matcher escribe una carta de presentación a partir de la descripción del puesto y tu currículum. Por defecto abre con un gancho concreto, da dos o tres ejemplos de tu experiencia que encajan con el puesto, explica por qué encajas en la empresa a partir de la descripción del puesto y cierra con una llamada a la acción segura, con un objetivo de 200 a 300 palabras. Adapta el tono y las convenciones regionales cuando tus datos dan suficiente contexto.

Usa nombres, métricas, información sobre la empresa y motivaciones personales solo cuando la información que aportaste los respalda. Un prompt personalizado de carta de presentación en Configuración sigue teniendo prioridad sobre el predeterminado. El enfoque está adaptado de la [skill resume-cover-letter de jezweb](https://github.com/jezweb/claude-skills/blob/main/plugins/writing/skills/resume-cover-letter/SKILL.md).

![Cover letter editor next to its PDF preview](assets/cover_letter.webp)

### Preparación para entrevistas

Cuando tienes un currículum adaptado, Resume Matcher puede prepararte para la entrevista. La preparación se basa en ese currículum y en la descripción del puesto:

- cómo encaja tu perfil con el puesto;
- preguntas que podrían hacerte sobre tu currículum y tus proyectos, con los puntos que cubrir en cada respuesta;
- carencias de habilidades que conviene preparar, y cómo prepararlas;
- temas que conviene sacar en la conversación.

Genérala desde la pestaña Preparación de entrevista del Constructor de CV, o activa la generación automática en Configuración.

### Cola de adaptación

¿Te postulas a varios empleos? Pega sus descripciones en la página Cola de adaptación y Resume Matcher adapta tu currículum maestro a cada una por turnos, en segundo plano. Lee el puesto, la empresa y el ID de la oferta de cada descripción sin llamar a la IA, y puedes corregirlos. Una pausa opcional de 0 a 60 segundos entre ofertas reduce el riesgo de alcanzar los límites de uso de tu proveedor. Las ofertas en cola se guardan en la base de datos, así que continúan tras un reinicio.

### Puntuación ATS, Revisión ATS y resaltado de palabras clave

Un sistema de seguimiento de candidatos (ATS, por sus siglas en inglés) es el software que usan las empresas para filtrar postulaciones. Tres herramientas muestran cómo ve tu currículum uno de ellos, y ninguna llama a un modelo de IA:

- **Resaltado de palabras clave:** la pestaña Coincidencia JD pone la descripción del puesto junto a tu currículum y resalta las palabras clave que comparten.
- **Puntuación ATS:** la misma pestaña puntúa tu currículum sobre 100: coincidencia de palabras clave (40%), cobertura de habilidades (20%), coincidencia de título (15%), secciones completas (15%) y consistencia de fechas (10%). Enumera las palabras clave que te faltan y señala las que tu currículum maestro ya tiene, para que puedas añadirlas sin inventar nada.
- **Revisión ATS:** la pestaña Revisión ATS genera tu PDF y lee el texto de vuelta como lo hace el extractor de texto de un ATS; después informa la legibilidad, el orden de lectura, los datos de contacto y los encabezados de sección.

[¿Qué es la puntuación ATS?](https://resumematcher.fyi/es/blog/what-is-an-ats-score/) explica las fórmulas.

![JD Match tab with the ATS score breakdown and matching keywords highlighted](assets/keyword_highlighter.webp)

### Exportación a PDF

Exporta tu currículum adaptado y tu carta de presentación en PDF.

### Plantillas

Cada plantilla exporta un PDF basado en texto, en A4 o US Letter, que los sistemas de seguimiento de candidatos pueden leer. Haz clic en una vista previa para abrir su PDF de ejemplo.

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

### Internacionalización

- **UI multilingüe**: interfaz disponible en inglés, español, chino, japonés, portugués de Brasil, francés, coreano y árabe (de derecha a izquierda)
- **Contenido multilingüe**: genera currículums y cartas de presentación en tu idioma preferido

### Roadmap

Si tienes alguna sugerencia o solicitud de características, no dudes en abrir un *issue* en GitHub o discutirlo en nuestro servidor de [Discord](https://dsc.gg/resume-matcher).

- Resaltado visual de palabras clave
- AI Canvas para crear contenido de currículum impactante y basado en métricas
- Optimización para múltiples descripciones de trabajo

## Guías de currículum para ingenieros de software

El [blog de Resume Matcher](https://resumematcher.fyi/es/blog/) tiene guías para desarrolladores, desde el primer currículum para unas prácticas hasta una postulación a FAANG:

- [Currículum de ingeniero de software](https://resumematcher.fyi/es/blog/software-engineer-resume/): una plantilla de una página, dos ejemplos comentados y consejos para cada sección
- [Currículum de ciencias de la computación](https://resumematcher.fyi/es/blog/computer-science-resume/): para estudiantes y recién graduados, a partir de proyectos y prácticas
- [Currículum para FAANG](https://resumematcher.fyi/es/blog/faang-resume/): lo que Google, Meta y Amazon dicen que evalúan, según sus propias páginas de empleo
- [Currículum en LaTeX](https://resumematcher.fyi/es/blog/latex-resume/): Jake's, sb2nov y Awesome-CV, Overleaf, y cómo lee el PDF un parser
- [Constructores de currículum de código abierto](https://resumematcher.fyi/es/blog/open-source-resume-builders/): Reactive Resume, RenderCV, YAMLResume, Awesome-CV y otros, comparados
- [Currículum maestro](https://resumematcher.fyi/es/blog/master-resume/): el currículum completo del que adaptas cada postulación
- [Adaptar tu currículum (CV) a la descripción de un puesto](https://resumematcher.fyi/es/blog/how-to-match-your-resume-to-a-job-description/): el método, paso a paso
- [Adapta tu currículum con IA en privado, con Ollama](https://resumematcher.fyi/es/blog/local-ai-resume-tailoring-ollama/): tu currículum se queda en tu propia máquina
- [¿Qué es la puntuación ATS?](https://resumematcher.fyi/es/blog/what-is-an-ats-score/): cómo calculan la puntuación los verificadores de currículum, con las fórmulas de Resume Matcher
- [Prompts de ChatGPT para adaptar tu currículum](https://resumematcher.fyi/es/blog/tailor-resume-with-chatgpt-claude/): prompts para ChatGPT y Claude que no inventan experiencia

<a id="how-to-install"></a>

## Cómo instalar

![Instalación](assets/how_to_install_resumematcher.webp)

<a id="requisitos-previos"></a>

Necesitas Python 3.14+, Node.js 26.15.1 (fijada en `.nvmrc`) y [uv](https://docs.astral.sh/uv/getting-started/installation/). Para la instalación completa, Windows 11 y la solución de problemas, consulta **[SETUP.es.md](SETUP.es.md)**. También está disponible en [English](SETUP.md), [简体中文](SETUP.zh-CN.md), [日本語](SETUP.ja.md) y [Português (BR)](SETUP.pt-BR.md).

### Inicio rápido

La forma más rápida (MacOS, WSL y Ubuntu):

```bash
# Clona el repositorio
git clone https://github.com/srbhr/Resume-Matcher.git
cd Resume-Matcher

# Backend (Terminal 1)
cd apps/backend
cp .env.example .env        # Configura tu proveedor de IA
uv sync                      # Instala dependencias
uv run app

# Frontend (Terminal 2)
cd apps/frontend
npm install
npm run dev
```

Abre **<http://localhost:3000>** y configura tu proveedor de IA en Settings. En Windows 11, consulta [Configuración en Windows 11](SETUP.es.md#windows-11-setup).

### Proveedores de IA compatibles

| Proveedor | Local/Nube | Notas |
|-----------|------------|-------|
| **Tu agente de código** | Local | Sin API key. Claude Code, Codex, Cursor o Copilot hace el trabajo de IA, y Resume Matcher guarda, comprueba y renderiza el resultado. [Configuración (en inglés)](SETUP.md#use-resume-matcher-with-a-coding-agent) |
| **Ollama** | Local | Gratis, se ejecuta en tu máquina |
| **Suscripción de Claude (vía Claude Code)** | Nube (vía CLI local) | Sin API key. Anthropic no permite que apps de terceros enruten solicitudes a través de los planes Claude Free, Pro o Max, y esta opción puede contar como una de ellas. [Léelo antes de usarla (en inglés)](SETUP.md#option-d-your-claude-subscription-via-claude-code) |
| **Plan de ChatGPT (Sign in with ChatGPT)** | Nube | Creado por la comunidad. Usa tu plan ChatGPT Plus o Pro, sin API key. [Configuración](SETUP.es.md#option-c-your-chatgpt-plan-sign-in-with-chatgpt) |
| **OpenAI**, **Anthropic**, **Google Gemini**, **OpenRouter**, **DeepSeek**, **Groq** | Nube | Necesita una API key. [Configuración](SETUP.es.md#configuring-your-ai-provider) |

### Despliegue con Docker

Las imágenes oficiales para `linux/amd64` y `linux/arm64` se publican como `ghcr.io/srbhr/resume-matcher` y `srbhr/resume-matcher`:

```bash
docker run --name resume-matcher \
  -p 127.0.0.1:3000:3000 \
  -v resume-data:/app/backend/data \
  ghcr.io/srbhr/resume-matcher:latest
```

Abre <http://localhost:3000>. [SETUP.es.md](SETUP.es.md#docker-deployment) explica Docker Compose; [SETUP.md](SETUP.md#docker-deployment) (en inglés) también cubre cómo fijar una versión, Ollama en Docker y cómo abrir la app desde otro dispositivo.

### Stack tecnológico

| Componente | Tecnología |
|-----------|------------|
| Backend | FastAPI, Python 3.14+, LiteLLM |
| Frontend | Next.js 15, React 19, TypeScript |
| Base de datos | TinyDB (almacenamiento en archivo JSON) |
| Estilos | Tailwind CSS 4, Swiss International Style |
| PDF | Chromium headless vía Playwright |

## Únete y contribuye

![Cómo contribuir](assets/how_to_contribute.webp)

¡Damos la bienvenida a las contribuciones de todos! Ya seas un desarrollador, diseñador o simplemente alguien que quiere ayudar. Todos los colaboradores están listados en la [página "Acerca de"](https://resumematcher.fyi/about/) en nuestro sitio web y en el Readme de GitHub.

Echa un vistazo al roadmap si te gustaría trabajar en las características que están planeadas para el futuro. Si tienes alguna sugerencia o solicitud de características, no dudes en abrir un *issue* en GitHub y discutirlo en nuestro servidor de [Discord](https://dsc.gg/resume-matcher).

<a id="contributors"></a>

## Colaboradores

![Colaboradores](assets/contributors.webp)

<a href="https://github.com/srbhr/Resume-Matcher/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=srbhr/Resume-Matcher" />
</a>

<details>
  <summary><kbd>Historial de Estrellas</kbd></summary>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
    <img width="100%" src="https://star-history.dera.page/svg?repos=srbhr/resume-matcher&theme=dark&type=Date">
  </picture>
</details>

## Uso en investigación

Equipos de investigación han usado o citado versiones anteriores de Resume Matcher en estudios sobre contratación:

- [Two Tickets are Better than One](https://proceedings.mlr.press/v267/cohen25a.html) (ICML 2025) usó la herramienta para puntuar currículums.
- [The Value of Non-Traditional Credentials in the Labor Market](https://arxiv.org/abs/2405.00247) (preprint) usó la herramienta para puntuar perfiles de candidatos.
- [PopResume](https://aclanthology.org/2026.emnlp-main.2/) (EMNLP 2026) cita el método de puntuación de la herramienta.

Para citar Resume Matcher, usa [CITATION.cff](CITATION.cff) o el botón "Cite this repository" de GitHub.

## Resume Matcher es parte del [Vercel Open Source Program](https://vercel.com/oss)

![Vercel OSS Program](https://vercel.com/oss/program-badge.svg)
