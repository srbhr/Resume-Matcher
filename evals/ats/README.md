# Reproduce the ATS evaluation

[Read the results](../../docs/ats-evaluation.md) · [Inspect the reference metrics](../../docs/results/metrics.json) · [Compare input checksums](../../docs/results/manifest.json)

Start with the human rankings. This is the smallest experiment that lets you compare a predicted order with a reviewer’s order. It needs neither of the large local files. You can stop after the word-based baselines or continue through the full evaluation.

## Setup and first run

Follow [step 1 of the installation guide](../../README.md#1-get-the-ats-version) to clone the project. Run the commands from the Git checkout on macOS or Linux. The evaluation records the commit with `git rev-parse HEAD`. Keep a record of any local changes alongside it.

For a research-only installation, use Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). If you already installed the app, **skip the sync command** and activate its environment. The app includes the search dependencies.

```sh
uv sync --locked --python 3.15 --extra search
source .venv/bin/activate
```

Run the offline checks first. The next command downloads the pinned [vacancy and resume archive](https://github.com/NataliaVanetik/vacancy-resume-matching-dataset) on first use. TF-IDF and BM25 need no model, Node.js or Reflex server.

```sh
python -m unittest evals.ats.test_offline
python -m evals.ats.human --lexical-only
python -m evals.ats.report
cat .cache/ats-evals/report.md
```

In a fresh checkout, expect 30 parsed CVs and 28 with two valid rankings. The paired NDCG@5 values should round to **0.848 for TF-IDF** and **0.854 for BM25**.

### Add the weighted ATS

Install [Node.js 24 or newer and npm](https://nodejs.org/en/download). The reference run used the version in [`.nvmrc`](../../.nvmrc). If you already completed the app setup, start at the first Python command.

```sh
npm ci --ignore-scripts
resume-matcher download-model
python -m evals.ats.human
python -m evals.ats.report
cat .cache/ats-evals/report.md
```

Expect **0.747 for the ATS** on the same 28 CVs. The full run scores 150 pairs per method. You can run these commands without starting a web server or a separate database.

## What the human study measures

The study ranks five jobs for each CV. The app ranks resumes for one job. The results apply to the first task.

Each annotation array lists the vacancies from best to worst. Positions 1 through 5 refer to source IDs 8, 37, 90, 207 and 499. Two arrays from the first reviewer repeat one vacancy and omit another. The [evaluator](human.py) excludes those arrays and keeps the valid second opinions. The paired comparison requires both opinions. The evaluator assigns no grade to an unjudged candidate.

Each method receives the parsed CV body and the vacancy title plus description. TF-IDF uses raw counts, smoothed inverse document frequencies and cosine similarity. BM25 uses k1 of 1.5, b of 0.75, positive log IDF and query term frequencies. Both fit on the five jobs alone. The ATS calls `ResumeMatcher(job).rank(documents)` for each job, then groups the resulting scores by CV.

[Linear NDCG@5](metrics.py) uses gains from 4 down to 0 and discounts by log2 of position plus one. Predicted ties follow job ID order. Spearman and tied relevance grades use average ranks. Missing scores fail validation. A constant ranking produces an undefined correlation. The evaluator counts these separately and excludes them from the mean. Paired intervals use 2,000 resamples of whole CVs with both reviewers and seed 42.

### Check how often each method won

Run this after the full human study. It averages the two reviewers’ NDCG differences per CV, checks whether they agreed on a first choice and counts how often both ranked a method’s first choice last.

```sh
python - <<'PY'
import json
from collections import Counter
from pathlib import Path
from statistics import fmean

queries = json.loads(Path(".cache/ats-evals/human.queries.json").read_text())
wins, last = Counter(), Counter()
agreed = 0
for query in queries.values():
    reviewers = query["raters"].values()
    if len(reviewers) != 2:
        continue
    delta = fmean(r["ATS"]["ndcg"] - r["BM25"]["ndcg"] for r in reviewers)
    result = "tie" if abs(delta) < 1e-12 else ("ATS" if delta > 0 else "BM25")
    wins[result] += 1
    grades = query["gains"].values()
    agreed += len({max(g, key=g.get) for g in grades}) == 1
    for method in ("ATS", "BM25"):
        scores = query["scores"][method]
        first = min(scores, key=lambda k: (-scores[k], int(k)))
        last[method] += all(g[first] == 0 for g in grades)

print(dict(wins), agreed, dict(last))
PY
```

Expect 23 BM25 wins, four ATS wins, one tie and five shared first choices. Both reviewers placed the ATS pick last seven times and the BM25 pick last zero times.

## Test the fit labels

```sh
python -m evals.ats.classify --validation 60 --test 100
python -m evals.ats.report
```

The command downloads both splits of [Resume Job Description Fit](https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit). It checks for overlap across the full splits after Unicode normalization, case folding and whitespace collapse. It selects two cutoffs by macro F1 on a training sample. Scores equal to a cutoff enter the higher class. The majority class comes from the full training split.

Keep the test sample for a single final assessment. If you use these results to tune the method, reserve a new test set. Neither cutoff affects the app.

## Measure retrieval and the folder report

Use [DataStax listings](https://huggingface.co/datasets/datastax/linkedin_job_listings) as `~/Downloads/postings.csv` and the [Kaggle resume dataset](https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset) as `~/Downloads/Resume Dataset.zip`. Keep the ZIP intact. The PDF loader reads its contents in memory and fetches [annotations](https://github.com/paulgreaney/ResumeParsing) to check ID and text overlap.

If you need the pinned postings file, run the following command. Use the path it prints as the value of `--postings` on each scale and verification command. For a different ZIP location, add `--resumes "/path/to/Resume Dataset.zip"`.

```sh
python -c 'from evals.ats.common import source; print(source("postings.csv")[0])'
```

Finish the full human study first. Verification reads the saved scores from that run and the IDs from the larger scale run. It checks every score and the sampled IDs, then times one report and each applicant detail. It leaves the classification test split alone.

```sh
python -m evals.ats.scale --jobs 10000 --queries 100 --reps 2
python -m evals.ats.scale --jobs 120 --queries 10 --reps 2 --dense
python -m evals.ats.verify
python -m evals.ats.report
cat .cache/ats-evals/report.md
```

Sampling uses seed 42 and sorted IDs. The job loader drops incomplete records, duplicate IDs and duplicate normalized title and description pairs. The PDF loader skips unreadable or duplicate resumes and continues in seeded order. The benchmark checks that every timed repetition returns the same ten IDs. These postings have no relevance judgments for the sampled resumes.

The larger run measures lexical search only. The smaller run adds the pinned BGE model, all 510-token content windows, normalized first-token vectors and their document mean. Qdrant runs cosine search over a disposable 768-dimensional collection in memory. Each query includes encoding. Hybrid search combines the top 100 jobs from each retriever with equal weights and a reciprocal rank constant of 60. The final stage rescores the first 50 hybrid jobs through the ATS. Only this single-threaded benchmark substitutes precomputed job vectors and freshly encoded resume evidence for repeated encoder calls.

## Save a reproducible run

Keep `.cache/ats-evals/` private. It contains downloads, selected IDs, per-query scores and a manifest for each experiment. The report combines completed stages in this directory. It prefers the full human study when both that and the lexical baseline exist. Use a fresh checkout for an unrelated study to avoid mixing results.

| File in `.cache/ats-evals/` | What to compare |
| --- | --- |
| `manifest.json` | Source revisions, local SHA-256 checksums, model, Python, Git revision, seed and sample sizes |
| `metrics.json` | Unrounded metrics, thresholds, confusion matrices, query times and replay checks |
| `report.md` | Human-readable tables and examples of ranking errors |

The source revision for a local file is a reference. Its checksum identifies the bytes actually tested. Check the [source definitions](common.py) and each dataset’s terms before sharing any data. The [reference report](../../docs/ats-evaluation.md) uses aggregate results and anonymized error examples. For a paper, record the exact commands, local modifications, hardware, dependency versions and the direction of the ranking task alongside your metrics.
