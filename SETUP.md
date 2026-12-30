# Set up resume-matcher-ats (Classic)

Choose the smallest installation that covers your work. Each option uses the same parser and skill rules. You can check the result with the bundled [sample documents](Data) before using your own files.

| What you want to do | Install | What you should see |
| --- | --- | --- |
| Compare resumes in a browser and inspect highlighted text | [Reflex app](#reflex-app) | Resume 2 ranks first with a weighted score of 83.20 |
| Rank files in Python or the terminal and reproduce the experiments | [Research and command line](#research-and-command-line) | The same ranking in JSON |
| Parse documents and measure skill coverage | [Python only](#python-only) | Five of six criteria matched, or 83.33% |

## Get the project

These commands use a macOS or Linux shell. Install [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). The project supports Python 3.14 and 3.15. The examples use Python 3.15.

For the app and weighted ranking, install [Node.js 24 or newer with npm](https://nodejs.org/en/download). We tested Python 3.15.3 and [Node.js 26.15.1](.nvmrc). The Python-only example and word-based evaluation baselines can run without Node.js.

```sh
git clone --branch Classic-Revisited --single-branch https://github.com/srbhr/Resume-Matcher.git resume-matcher-ats
cd resume-matcher-ats
```

If you already have this checkout, open a terminal in the directory containing [pyproject.toml](pyproject.toml). Run the commands for **one** installation below. Each `uv sync` updates the same `.venv`. The app already includes the research and Python dependencies.

The first installation needs internet access. Weighted ranking also downloads a model of about 436 MB into `.models/` and verifies its checksums. Scoring runs on your computer. It requires no API key or separate database server.

## Reflex app

```sh
uv sync --locked --python 3.15 --extra app
source .venv/bin/activate
npm ci --ignore-scripts
resume-matcher download-model
```

### Start the server

```sh
REFLEX_USE_NPM=1 NPM_CONFIG_IGNORE_SCRIPTS=true reflex run --env prod --single-port --backend-host 127.0.0.1
```

Open <http://127.0.0.1:8501>. Choose **Folder** and select the entire `Data` folder. The first job is the front-end role. Look for `barry_allen_fe.pdf` in first place. Its skill coverage is **83.33%**, similarity is **82.90** and weighted score is **83.20**.

Select another resume to inspect its score and highlights. To try a single pair, choose **New match** and then **Paste text**. The [worked example](docs/ats-evaluation.md#why-a-highlighted-term-can-earn-zero-credit) shows what happens when someone mentions a skill they lack.

Press Ctrl+C to stop the server. To start again, return to the project directory, run `source .venv/bin/activate` and repeat [Start the server](#start-the-server).

## Research and command line

If you installed the app, go straight to [Check the ranking](#check-the-ranking). For a separate research installation, use the search dependencies.

```sh
uv sync --locked --python 3.15 --extra search
source .venv/bin/activate
```

For TF-IDF and BM25 alone, you can now [run the word-based baselines](evals/ats/README.md#setup-and-first-run). For the weighted score, finish the local encoder setup.

```sh
npm ci --ignore-scripts
resume-matcher download-model
```

### Check the ranking

```sh
resume-matcher search --rank-resumes \
  Data/JobDescription/job_desc_front_end_engineer.pdf Data/Resumes \
  --limit 1
```

The command scores all five resumes and returns the first row.

```json
[
  {
    "resume": 2,
    "coverage": 83.33,
    "similarity": 82.9,
    "score": 83.2
  }
]
```

Remove `--limit 1` to see all five sample rows. The [research guide](evals/ats/README.md) covers dataset downloads, the human rankings, classification and performance measurements. The first ranking study needs neither the large postings CSV nor the resume ZIP.

## Python only

For skill coverage alone, you can skip the model download. If you installed either option above, go straight to the Python example.

```sh
uv sync --locked --python 3.15
source .venv/bin/activate
```

Run this example from the project root.

```sh
python - <<'PY'
from resume_matcher import ResumeMatcher, parse_file

job = parse_file("Data/JobDescription/job_desc_front_end_engineer.pdf")
resume = parse_file("Data/Resumes/barry_allen_fe.pdf")
print(ResumeMatcher(job).match(resume).score)
PY
```

Expect `83.33`. This is the percentage of recognized skills covered by the resume. The [weighted score](README.md#read-a-score) also includes text similarity, which explains the difference from 83.20 in the app.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The shell cannot find `resume-matcher` | From the project root, run `source .venv/bin/activate` and then `resume-matcher --help`. |
| The shell cannot find `reflex` | Repeat the [app installation](#reflex-app). A later sync with only the search dependencies can remove Reflex from the environment. |
| Ranking fails to load the model or encoder | Check `node --version` and `npm --version`. Run `npm ci --ignore-scripts` and `resume-matcher download-model` from the project root. |
| The app rejects a folder | Select the parent directory containing both `Jobs` and `Resumes`. Check the [file limits and folder layout](README.md#use-your-own-documents). |
| A PDF has no selectable text | Follow the [command-line OCR instructions](METHOD.md#from-a-file-to-evidence) and check the resulting transcript. |

## Record the version you used

Run these commands from the checkout with its environment active.

```sh
python -c 'from importlib.metadata import version; print(version("resume-matcher-classic-revisited"))'
git rev-parse HEAD
git status --short
```

The first command prints the package version. The second prints the full commit ID. If the third lists changes, record any edits that affected your results alongside the commit. See [How to cite](README.md#how-to-cite) for a reference and BibTeX entry.
