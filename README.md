# Resume Matcher Classic

This branch preserves the [0.1.2](https://github.com/srbhr/Resume-Matcher/tree/0.1.2-old-resume-matcher) PDF matcher for research. The Streamlit app extracts nouns and proper nouns with spaCy, then compares the resume and job description using FastEmbed and Qdrant. The score measures text similarity. It cannot predict a hiring decision.

> **Local research only.** Classic retains dependencies with known vulnerabilities. Use trusted sample PDFs in an isolated environment. Keep the app off public networks.

## Run Classic

Choose `Classic` in GitHub's branch menu or switch from a clean checkout with

```sh
git fetch origin
git switch Classic
```

Follow the [Python 3.11 or Docker setup](LEGACY.md#run-the-example) to reproduce the [20 sample scores](legacy_scores.csv). Return to the [current application](https://github.com/srbhr/Resume-Matcher/tree/main) with `git switch main`.

## Cite Resume Matcher

Cite the [main project](https://github.com/srbhr/Resume-Matcher) using its [CITATION.cff](https://github.com/srbhr/Resume-Matcher/blob/main/CITATION.cff). In your methods, include the `Classic` commit from `git rev-parse HEAD` and specify whether you scored [extracted keywords or full text](LEGACY.md#history-and-research-use).
