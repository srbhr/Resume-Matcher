# Resume Matcher Classic

> **Historical guide.** Use these instructions on the [Classic branch](https://github.com/srbhr/Resume-Matcher/tree/Classic). For Classic Revisited, follow the [local setup](README.md#run-locally) and [comparison guide](METHOD.md).

Classic restores the local Streamlit app from [0.1.2-old-resume-matcher](https://github.com/srbhr/Resume-Matcher/tree/0.1.2-old-resume-matcher) (May 2025, `41e1d0ea`). The app shows which words the parser kept from each PDF and how similar the two lists are.

For example, the bundled John Doe resume scores **87.29** against the Java developer job and **84.31** against the front-end job. These are cosine similarities multiplied by 100. You cannot read 87.29 as an 87.29% chance of passing a screening system. The app has no employer rules, applicant tracking workflow or hiring outcomes to calibrate against.

> **Use trusted samples on an isolated local machine.** A December 2026 pip-audit run flagged 22 of 151 packages checked in the Python 3.11 environment. The original dependency list remains in place for comparison. One [pypdf advisory](https://github.com/advisories/GHSA-5xf7-4p34-54qr) concerns text extraction from malformed PDFs. Keep the server on loopback and avoid public uploads or real hiring decisions.

## Run the example

Start in the root of a clean `Classic` checkout or extracted source archive. The directory can have any name. Use Python 3.11 and a separate virtual environment. On macOS or Linux, run

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python download_model.py
python -m nltk.downloader punkt_tab
python run_first.py
python legacy_scores.py --check
python -m streamlit run streamlit_app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

The first setup needs internet access for Python packages, two English spaCy models, the NLTK tokenizer and the embedding model. Scoring runs locally without API keys. FastEmbed 0.2.7's original model URL returned HTTP 403 during restoration. `download_model.py` fetches [Qdrant's pinned model snapshot](https://huggingface.co/Qdrant/fast-bge-base-en/tree/c6080e5aaeee3b64f52aa336e414e74d168ff5a9) and checks the ONNX file's SHA-256. Rerun it if the temporary FastEmbed cache is cleared. To keep a persistent cache, set `FASTEMBED_CACHE_PATH` outside this checkout before both download and scoring.

The check should print `All 20 scores match legacy_scores.csv.` Open [the local app](http://127.0.0.1:8501), choose a resume and a job, then scroll to the score. The menus include random IDs after each PDF name. Changing the job recalculates the score.

For a batch comparison, run `python legacy_scores.py > scores.local.csv` after parsing. The script leaves [the sample baseline](legacy_scores.csv) alone. Run `python -m unittest discover -s tests -v` for the regression tests.

**Keep inputs separate.** Start with the bundled PDFs. To try other trusted examples, use a disposable copy with only those PDFs in `Data/Resumes/` and `Data/JobDescription/`. Rerun `python run_first.py` after any change. It clears the two output directories under `Data/Processed/` and writes JSON containing the original text and contact details. Keep inputs, outputs and logs private. Never overwrite tracked examples with personal files.

### Docker

From a Git checkout of this branch, send only committed files to the builder. The image includes the sample PDFs, parsed JSON and embedding model. The first Streamlit session downloads the NLTK tokenizer.

```sh
git archive HEAD | docker build -f build.dockerfile -t resume-matcher-classic -
docker run --rm -p 127.0.0.1:8501:8501 resume-matcher-classic --server.headless true --browser.gatherUsageStats false
```

The old Compose file publishes port 80 on all interfaces. Use the loopback command above for local study.

## Follow one score through the code

1. [run_first.py](run_first.py) hands each PDF to a processor. [pypdf](scripts/ReadPdf.py) extracts the text from each page. Scans without a text layer need OCR first.
2. Both processors use [ParseResume](scripts/parsers/ParseResumeToJson.py). In particular, [JobDescriptionProcessor.process](scripts/JobDescriptionProcessor.py) calls `_read_resumes()`, despite having a separate job parser. This quirk is part of the baseline.
3. [TextCleaner](scripts/utils/Utils.py) removes recognized emails, phone numbers, links and punctuation. [DataExtractor](scripts/Extractor.py) keeps tokens tagged `NOUN` or `PROPN` by spaCy, in order and with repetitions. Those tokens become `extracted_keywords`. Names can survive this step. A noun can be a city or an employer as easily as a skill.
4. [streamlit_app.py](streamlit_app.py) joins each keyword list with spaces. The interface also shows key phrases from textacy's SGRank. Those phrases, the extracted years and the charts receive no separate weight in the score.
5. [get_score](scripts/similarity/get_score.py) adds the resume string as one document in an in-memory Qdrant collection and queries it with the job string. FastEmbed uses `BAAI/bge-base-en`. The app displays `round(result[0].score * 100, 2)`. The color cutoffs at 60 and 75 are display choices.

Use the root scripts above to reproduce these results. `streamlit_second.py` contains fixed demo scores. The older Cohere integration, the separate `resume_matcher/` prototype and the interactive upload demo are outside this baseline. Import the working scorer with `from scripts.similarity.get_score import get_score`. The package initializer no longer loads or re-exports the archived Cohere helpers.

## History and research use

The [first notebook](https://github.com/srbhr/Resume-Matcher/blob/4c6cddf6ab21d25b891148b30c9467933322498c/spacy_cleaning.ipynb) from April 2020 compared JSON resume text with job descriptions written into the notebook. It removed stop words, several parts of speech and common resume headings, then called spaCy's `Doc.similarity`. One saved score of 1.0 is a self-comparison. The line `job = person_2 = ...` replaced the second resume with the job.

The [2023 alpha](https://github.com/srbhr/Resume-Matcher/tree/v0.1.0-alpha.1) used Cohere and hosted Qdrant. The [local scorer](https://github.com/srbhr/Resume-Matcher/commit/f4db040fffaee03e153c95b5c54430bc30da9b7e) arrived in March 2024.

[Two Tickets are Better than One](https://arxiv.org/pdf/2502.13221) used Resume Matcher as a scorer. The authors' [score_cv.py](https://github.com/heyyjudes/llm-hiring-ecosystem/blob/2e9af6cb7917acc409e4aedfcb5cf88b074e5f6c/score_cv.py) passes full CV and job text to the model and rounds to three decimal places. To repeat the DoorDash product manager check, place their data outside this repository and run

```sh
git clone https://github.com/heyyjudes/llm-hiring-ecosystem.git ../llm-hiring-ecosystem
git -C ../llm-hiring-ecosystem switch --detach 2e9af6cb7917acc409e4aedfcb5cf88b074e5f6c
python verify_two_tickets.py ../llm-hiring-ecosystem
```

The script joins the Figure 1 original CVs and the published `CV DD_PM Score` column by ID. All 100 matched at three decimals on Python 3.11.18 with FastEmbed 0.2.7 and qdrant-client 1.9.0. This checks one job and one CV column. It does not reproduce the paper's manipulation experiments or measure fairness.

[PopResume](https://aclanthology.org/2026.emnlp-main.2.pdf) cites Resume Matcher as an example of cosine scoring in footnote 3. That citation alone does not identify a specific commit or establish that its experiments ran this code.

When reporting results, record `git rev-parse HEAD`, the model revision in [download_model.py](download_model.py), resolved package versions, input dataset, text preparation and rounding. Two independent parses of the nine bundled PDFs produced different JSON IDs and byte-identical CSVs on macOS arm64. All 20 pairs matched the unmodified tag using the same cached model.

## Improvements to test separately

| Priority | Experiment | Evidence to collect |
| --- | --- | --- |
| 1 | Upgrade vulnerable dependencies in an isolated environment. Lock the resolved versions and model files. | Repeat the audit, the 20 PDF pairs and the 100 full-text scores. Record every score change. |
| 2 | Detect scanned, empty and partially parsed PDFs. Add fixtures for columns, tables and punctuation in skills such as C++ and C#. | Compare extracted tokens with hand-checked text and count silent failures. |
| 3 | Compare the current noun filter with full text, TF-IDF and a version that masks names and locations. | Measure ranking quality on labeled pairs and score changes when only a name or location changes. |
| 4 | Reuse embeddings across a batch and report where model input gets truncated. | Measure runtime, memory and per-pair score differences as the batch grows. |

Keep the original CSV as a reference. Give experimental scoring methods their own outputs so that a researcher can still reproduce the historical behavior.
