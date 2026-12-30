[![Resume Matcher ATS. Every score should show its work. See how the sample scored 83.20.](docs/images/resume-matcher-ats.webp)](docs/ats-evaluation.md#why-resume-2-ranks-first-for-the-front-end-job)

# Resume Matcher ATS

This is the local applicant tracking system (ATS) edition of [Resume Matcher](https://github.com/srbhr/Resume-Matcher). Rank up to 100 resumes against a job description on your own computer. Open any row to see which skills matched, which ones are missing and how much each part of the score contributed to its rank.

[Run the app](#run-locally) · [Setup guide](SETUP.md) · [Use Python](#use-python) · [Read the evaluation](docs/ats-evaluation.md) · [Reproduce the experiments](evals/ats/README.md) · [Research](#resume-matcher-in-research) · [How to cite](#how-to-cite)

![Five resumes ranked for the bundled front-end job. Resume 2 leads with 83.20, followed by Resume 5 with 82.75.](docs/images/front-end-ranking.png)

**Why did Resume 2 beat Resume 5?** Both matched five of six skill criteria. Resume 2 scored 1.50 points higher on similarity. Similarity carries 30% of the weight, so the difference in the final score is `1.50 × 0.30 = 0.45` points. You can reproduce this example with the files in [Data](Data).

## Run locally

These steps install the full app. The [setup guide](SETUP.md) also covers [command-line ranking](SETUP.md#research-and-command-line) and [Python without a model](SETUP.md#python-only).

Use Git, [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js 24 or newer with npm](https://nodejs.org/en/download). The commands below use a macOS or Linux shell. The project supports Python 3.14 and 3.15. We tested Python 3.15.3 and [Node.js 26.15.1](.nvmrc).

### 1. Get the ATS version

```sh
git clone --branch Classic-Revisited --single-branch https://github.com/srbhr/Resume-Matcher.git resume-matcher-ats
cd resume-matcher-ats
```

For historical comparisons, see the [earlier Python 3.11 and Streamlit implementation](https://github.com/srbhr/Resume-Matcher/tree/Classic).

### 2. Install the app and model

```sh
uv sync --locked --python 3.15 --extra app
source .venv/bin/activate
npm ci --ignore-scripts
resume-matcher download-model
```

Setup downloads the dependencies and verifies the model files in `.models/`. The model alone is about 436 MB. Scoring runs locally with an in-memory Qdrant index. You can run it without an API key or a separate database server.

### 3. Open the report

```sh
REFLEX_USE_NPM=1 NPM_CONFIG_IGNORE_SCRIPTS=true reflex run --env prod --single-port --backend-host 127.0.0.1
```

Open <http://127.0.0.1:8501>. Choose **Folder** and select the repository’s **Data** folder. The front-end job opens first. Look for `barry_allen_fe.pdf` in first place with **83.20**. Select a different job to see how the same resumes rank against its requirements.

Press Ctrl+C to stop the server. In a new terminal, return to the project directory, run `source .venv/bin/activate` and repeat step 3.

## Use your own documents

**Folder** accepts up to 20 job descriptions and 100 resumes. Select the parent directory, `Applications` in this example. The bundled `JobDescription` folder also works in place of `Jobs`.

```text
Applications/
├── Jobs/
│   ├── frontend.txt
│   └── backend.pdf
└── Resumes/
    ├── 001.pdf
    ├── 002.docx
    └── 003.txt
```

![Choose the parent folder that contains both Jobs and Resumes.](docs/images/choose-folder.png)

**Paste text** compares one job description with one resume. Paste both texts and select **Create report**.

Keep the server on `127.0.0.1` and select a dedicated folder. Use trusted PDF, DOCX or UTF-8 TXT files up to 5 MiB and 45,000 characters each. For scanned PDFs, see [command-line OCR](METHOD.md#from-a-file-to-evidence).

**Save JSON** exports the selected job number, resume numbers, ranks, scores and keyword counts. It omits filenames and document text. Keep a private copy of the file order if you need to map results back to documents. **New match** clears the session. Downloaded files stay on disk.

## Read a score

| Column | What it tells you |
| --- | --- |
| Weighted | The ranking score out of 100. Higher scores rank first. Ties keep input order. |
| Similarity | How closely the eligible resume text matches the full job description according to the local embedding model. |
| Skills | Coverage of recognized criteria. When both groups exist, required skills carry 80% of coverage and preferred skills carry 20%. |
| Keywords | Distinct shared terms highlighted in both texts. Repeated mentions count once. |

The ranker uses **70% skill coverage and 30% similarity**. If it detects no scorable skills, similarity supplies the full score. Highlights add no points. A resume can mention Docker in “No experience with Docker” and receive no skill credit for it.

Use the score to decide which evidence to inspect. It does not estimate the probability of a successful hire. See [how matching works](METHOD.md) for the scoring rules and limitations.

## Rank a folder from the terminal

Run this from the project root after step 2. For a command-line installation without Reflex, follow the [command-line setup](SETUP.md#research-and-command-line). You can leave the web server stopped.

```sh
resume-matcher search --rank-resumes \
  Data/JobDescription/job_desc_front_end_engineer.pdf Data/Resumes \
  --limit 5 > ranking.json
cat ranking.json
```

The first row should identify resume `2` with coverage `83.33`, similarity `82.9` and score `83.2`. The CLI scores the whole folder before applying the limit. See [bulk ranking](METHOD.md#bulk-ranking) for more than 100 files and options for unreadable documents. Use zero-padded filenames to keep the CLI’s alphabetical order and the app’s natural number order aligned.

## Use Python

For parsing and skill coverage alone, run these commands after step 1 in a fresh checkout. If you installed the app, you can go straight to the Python example.

```sh
uv sync --locked --python 3.15
source .venv/bin/activate
```

```python
from resume_matcher import ResumeMatcher, parse_file

job = parse_file("Data/JobDescription/job_desc_front_end_engineer.pdf")
resume = parse_file("Data/Resumes/barry_allen_fe.pdf")
matcher = ResumeMatcher(job)
assessment = matcher.match(resume)

print(assessment.score)  # 83.33
for item in assessment.items:
    print(item.skill, item.status, item.resume_line)
```

`match()` returns skill coverage. After installing the app or the [search dependencies and model](evals/ats/README.md#add-the-weighted-ats), `matcher.rank([resume])[0].score` gives the weighted score of `83.2`. To rank the whole sample folder in the same Python session, pass a sorted list of paths. The returned resume number starts at 1.

```python
from pathlib import Path

paths = sorted(Path("Data/Resumes").glob("*.pdf"))
for row in matcher.rank_files(paths, limit=3):
    print(paths[row.resume - 1].name, row.score)
# barry_allen_fe.pdf 83.2
# john_doe.pdf 82.75
# bruce_wayne_fullstack.pdf 59.98
```

The [Python API guide](METHOD.md#python-api) also covers file uploads and the historical comparison command. Existing code that imports `ResumeMatcher` from `resume_manager` can keep using that alias.

## Troubleshooting

If the app fails to start or rejects your folder, check the [troubleshooting table](SETUP.md#troubleshooting). It also covers missing models and scanned PDFs.

## Research and citation

The [evaluation report](docs/ats-evaluation.md) covers the datasets, ranking errors, fit labels and retrieval times. When ranking jobs for each resume, **BM25 came closer to the reviewers’ order on 23 of 28 resumes**. The ATS won four comparisons and one tied. The app ranks resumes for a single job. We still need a human evaluation in that direction.

To trace one request, start with the [pipeline diagram](PIPELINE.txt). Use the [reproduction guide](evals/ats/README.md) for the exact commands and data sources.

### Resume Matcher in research

These works use, review or cite Resume Matcher. The links point to the versions that mention the project.

- [Two Tickets are Better than One: Fair and Accurate Hiring Under Strategic LLM Manipulations](https://proceedings.mlr.press/v267/cohen25a.html) · Lee Cohen, Connie Hong, Jack Hsieh and Judy Hanwen Shen · *ICML 2025, PMLR 267*
- [The Value of Non-Traditional Credentials in the Labor Market](https://arxiv.org/abs/2405.00247v2) · Susan Athey and Emil Palikot · *arXiv preprint, v2 (2025)*
- [Better Together: Quantifying the Benefits of AI-Assisted Recruitment](https://arxiv.org/abs/2507.08029v1) · Ada Aka, Emil Palikot, Ali Ansari and Nima Yazdani · *arXiv preprint, v1 (2025)*
- [Uncovering Candidate Potential with Multi-Modal AI Assessments](https://www.researchgate.net/publication/395809850_Uncovering_Candidate_Potential_with_Multi-Modal_AI_Assessments) · Rumi Allbert and Nima Yazdani · *micro1 preprint (2025)*
- [PopResume: Causal Fairness Evaluation of LLM/VLM Resume Screeners with Population-Representative Dataset](https://aclanthology.org/2026.emnlp-main.2/) · Sumin Yu, Juhyeon Park and Taesup Moon · *EMNLP 2026, ACL Anthology*
- [Yapay Zekanın İşe Alım Süreçlerinde Kullanımı ve Algoritmik Ayrımcılık](https://dergipark.org.tr/tr/pub/auhfd/article/1403311) · Yeliz Bozkurt Gümrükçüoğlu and Gülnihal Ahter Yakacak · *Ankara Üniversitesi Hukuk Fakültesi Dergisi, 72(4) (2024)*
- [Ensuring Human Intelligence in AI hiring tools](https://findhr.eu/wp-content/uploads/2024/01/FINDHR-Expert-Report_by-Paksy-Plackis-Cheng-et-al.pdf) · Paksy Plackis-Cheng, Tejo Chalasani, Sabrina Palme et al. · *FINDHR Expert Reports (2023)*
- [Filtrado automático de currículum vitae usando LLMs](https://rua.ua.es/server/api/core/bitstreams/632293ff-9aae-4d6d-a9b0-43939d8f9b7f/content) · Vicent Caravaca Rostoll · *Universidad de Alicante, undergraduate thesis (2024)*
- [Semantic Skill Explorer — Relazione Tecnica Estesa](https://github.com/ashenclock/semantic-skill-explorer/blob/6be3dbd441ca373b59b5deb501876b28aec485a0/paper/extended/Relazione_tecnica_estesa.pdf) · Antonio Spedito · *Independent technical report, GitHub (2026)*

### How to cite

If you use Resume Matcher in your research, cite the project using [CITATION.cff](CITATION.cff) or the reference below.

> Rai, S. (n.d.). *Resume Matcher* [Computer software]. GitHub. [https://github.com/srbhr/Resume-Matcher](https://github.com/srbhr/Resume-Matcher)

#### BibTeX

Copy this entry into your `.bib` file and cite it with `\cite{rai_resume_matcher}`.

```bibtex
@misc{rai_resume_matcher,
  author       = {Rai, Saurabh},
  title        = {{Resume Matcher}},
  howpublished = {GitHub},
  note         = {Computer software},
  url          = {https://github.com/srbhr/Resume-Matcher}
}
```

In your methods section, [record the version, full Git commit and any local changes](SETUP.md#record-the-version-you-used). State whether you ranked resumes for a job or jobs for a resume. Include the scoring method and model revision where applicable. Cite each dataset separately using the [sources in the evaluation report](docs/ats-evaluation.md#how-we-chose-the-data).

[Apache License 2.0](LICENSE) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
