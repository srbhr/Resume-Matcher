# Resume Matcher Classic Revisited

Compare a resume with a job description on your computer. Open any skill to see the lines that support it. The bundled front-end example finds **5 of 6 skills**. The missing one is jQuery.

- [Main](https://github.com/srbhr/Resume-Matcher/tree/main) is the current application. Cite [Resume Matcher](https://github.com/srbhr/Resume-Matcher/blob/main/CITATION.cff) and record your branch, commit and scoring method.
- [Classic](https://github.com/srbhr/Resume-Matcher/tree/Classic) preserves the original Python 3.11 dependencies and Streamlit app for research. Use `git switch Classic` in a clean checkout with a separate environment.
- **Classic-Revisited** runs the original similarity calculation alongside skill coverage, keyword overlap, TF-IDF and full-text similarity. [See the pipeline](PIPELINE.txt) or run `cat PIPELINE.txt`.

## Use the Python package

From a checkout of this branch, install into your Python 3.14 or 3.15 environment with `uv pip install .`. For development, use `uv sync --locked` and activate `.venv`. The base install reads PDF, DOCX and UTF-8 text files and scores skills locally.

```python
from resume_manager import ResumeMatcher

matcher = ResumeMatcher("Required: Python and SQL. Preferred: Docker.")
resume = matcher.parse_file("resume.pdf")
report = matcher.match(resume)
print(report.score)
for item in report.items:
    print(item.skill, item.status, item.resume_line)
```

Pass raw text directly to `match`. For an uploaded file, use `matcher.parse_bytes(data, ".docx")`. To parse without a job, use `from resume_matcher import parse_file`. Both import paths share the same `ResumeMatcher` class. [See the package guide](METHOD.md#python-api) for comparisons, ranking and optional dependencies.

## Run locally

Use uv, Python 3.14 or 3.15, and Node.js with npm. The tested Node version is in [.nvmrc](.nvmrc). From this branch on macOS or Linux, run

```sh
uv sync --locked --python 3.15 --extra app
source .venv/bin/activate
npm ci --ignore-scripts
resume-matcher download-model
REFLEX_USE_NPM=1 NPM_CONFIG_IGNORE_SCRIPTS=true reflex run --env prod --single-port --backend-host 127.0.0.1
```

Open <http://127.0.0.1:8501>. Use a sample, paste text or upload a trusted PDF, DOCX or UTF-8 text file. Select **Clear session** to clear the inputs and results. Stop the server with Ctrl+C. Setup downloads the model and dependencies. Scoring runs locally.

## Rank several resumes

Choose [local Qdrant ranking](METHOD.md#optional-search) during setup with `uv sync --locked --python 3.15 --extra app --extra search`. For FastEmbed, use `uv sync --locked --python 3.14 --extra app --extra fastembed` and rerun `resume-matcher download-model`. Upload 2–10 resumes together, choose one job and select **Rank resumes**. The optional **Use FastEmbed with Qdrant** checkbox switches the local encoder. For one resume, select **Compare documents** to open the detailed report.

For [bulk ranking](METHOD.md#bulk-ranking), pass a folder to the CLI. After FastEmbed setup, this command scores every resume and returns the best 100.

```sh
resume-matcher search --rank-resumes --fastembed job.pdf ./resumes --workers 4 --limit 100 > ranking.json
```

## Reproduce a score

```sh
resume-matcher compare Data/Resumes/barry_allen_fe.pdf Data/JobDescription/job_desc_front_end_engineer.pdf
```

The original noun similarity is **85.84**. Fresh extraction gives **87.00**. All 20 sample pairs change with the new parser. For byte-identical samples, Classic uses [archived parser inputs](src/resume_matcher/parsing/classic_inputs.json) and recomputes similarity. New files use fresh extraction throughout.

See [Methods and checks](METHOD.md) for local OCR, Qdrant search, tests and score interpretation. These scores cannot predict hiring outcomes.
