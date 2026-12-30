# How Resume Matcher ATS scores a match

[Run the app](README.md#run-locally) · [See the ranking formula](#optional-search) · [Read the evaluation](docs/ats-evaluation.md)

The sample front-end job mentions JavaScript and jQuery. The parser finds JavaScript on line 16 of `barry_allen_fe.pdf` and finds no jQuery. In the app, select Resume 2 to inspect both terms. Its skill coverage is 83.33% and its weighted score is 83.20. The separate `compare` command includes evidence line numbers and historical similarity measures.

## Python API

The Python package lives in [src/resume_matcher](src/resume_matcher). The Reflex app in [revisited](revisited) and the [CLI](src/resume_matcher/cli) call the same parser and scoring functions. [Sample checks](tools) use the bundled files. The [evaluation guide](evals/ats/README.md) covers experiments with external data.

```python
from pathlib import Path
from resume_matcher import ResumeMatcher, parse_file

job = parse_file("Data/JobDescription/job_desc_front_end_engineer.pdf")
matcher = ResumeMatcher(job)
resume = parse_file("Data/Resumes/barry_allen_fe.pdf")
print(matcher.match(resume).score)  # 83.33
print(matcher.compare(resume).classic)  # 85.84 with noun comparison enabled
files = sorted(Path("Data/Resumes").glob("*.pdf"))
for row in matcher.rank_files(files, limit=3):  # search extra
    print(row.resume, row.coverage, row.similarity, row.score)
```

| Install from the checkout | What it provides |
| --- | --- |
| `uv pip install .` | `parse_file`, `parse_bytes`, `Document` and `ResumeMatcher.match` |
| `uv pip install '.[classic]'` | Full comparison with noun extraction, TF-IDF and semantic evidence |
| `uv pip install '.[search]'` | Qdrant ranking of parsed documents with `rank` and files with `rank_files` |
| `uv pip install '.[fastembed]'` | Python 3.14 ranking with `fastembed=True` |
| `uv pip install '.[ocr]'` | PDF rasterization for local Tesseract OCR |

For semantic features run `resume-matcher download-model` once. An installed wheel uses a revision-specific folder under `~/.cache/resume-matcher`. The editable checkout uses `.models`. Set `RM_MODEL_DIR` before starting Python to share an existing verified model folder.

Full comparison and the default ranking encoder also need Node. Run `npm ci --ignore-scripts` in the checkout. When using a wheel in another project, set `NODE_PATH` to the absolute path of that checkout’s `node_modules` directory. FastEmbed ranking uses the local model directly.

Run `python -m resume_matcher --help` for the same commands as `resume-matcher`. Each command accepts `--help`.

## From a file to evidence

[The parser](src/resume_matcher/parsing/documents.py) returns a `Document` for either input. Its lines retain their number, section, source and PDF page when available. The matcher consumes that object directly. You can inspect the parsed content before downloading the embedding model.

```sh
resume-matcher parse Data/Resumes/barry_allen_fe.pdf
```

The command prints **the document text**. Keep the output private. The comparison JSON includes skill names, scores, line numbers, manual criteria and warnings. It omits the source excerpts. The app keeps session data in memory. Clearing a session leaves any downloaded reports on your device.

- PDF extraction uses pypdf. A repeated gap between columns can change the reading order. The parser checks that both readings contain the same non-whitespace characters. Check the flagged pages, especially tables, sidebars and rotated text.
- DOCX extraction uses python-docx. It keeps paragraphs and tables in document order. The report excludes Word headers and footers from evidence.
- A PDF page without text stops the comparison unless you enable OCR. Install Tesseract with English data locally, then run `uv sync --locked --extra app --extra ocr`. Pass `--ocr` on the command line for scans. PDFium renders the page and Tesseract transcribes it. Check the transcript for recognition errors. A page with some selectable text can still contain unread images.

Use trusted files up to 5 MiB and 45,000 characters each. PDFs can have up to 20 pages. Evidence search accepts up to 300 nonempty resume lines. Keep the service on loopback. The file readers run in separate processes with timeouts. These limits provide no guarantee that a hostile file is safe.

## Why the example scores 83.33%

[The matcher](src/resume_matcher/matching.py) reads English job requirements and compares them with the [skill vocabulary](src/resume_matcher/skills.txt). It prefers explicit qualification sections. If the job gives no priorities, it uses the detected list.

| Job criterion | Evidence in the sample resume |
| --- | --- |
| HTML and CSS | HTML5 and CSS3 on line 16 count as two skills |
| JavaScript | Direct mention on line 16 |
| jQuery | No match |
| React, Vue or Angular | React on line 24 satisfies one group |
| Git | Direct mention on line 17 |

Five matches across six required criteria give 100 × 5 ÷ 6 = 83.33%. Repeating a skill earns no extra points. With both required and preferred groups, the score weights their coverage 80% and 20%. A single group carries the full weight. If the matcher recognizes no criteria, it leaves the score blank.

Only direct matches and accepted aliases earn points. The matcher flags likely denials, aspirations and indirect mentions for review. For an unmatched skill, it can suggest a nearby line at a cosine similarity of 86 or more on the 100-point scale. This suggestion earns zero points. Experience length, degrees and credentials also require judgment. The weights and threshold are local heuristics. The examples have no vendor scores or hiring labels for calibration.

The app detects the criteria automatically. To replace them in a command-line comparison, repeat `--require` or `--prefer` for each criterion. Separate alternatives with `or`. Use up to 40 criteria with at most 100 characters each. The example below uses two required criteria and one preference. The optional `--skill` query looks up a nearby line independently of scoring.

```sh
resume-matcher compare Data/Resumes/barry_allen_fe.pdf \
  Data/JobDescription/job_desc_front_end_engineer.pdf \
  --require JavaScript --require "React or Vue or Angular" \
  --prefer jQuery --skill "responsive design"
```

Both required criteria match. The missing preference brings the score to 80%. The independent lookup finds a responsive design example on line 19.

## Historical and current similarity in the compare command

[The earlier scorer](https://github.com/srbhr/Resume-Matcher/tree/Classic) keeps nouns and proper nouns in order, including repeats. In this edition, ONNX Runtime Node runs the [pinned BGE model](src/resume_matcher/similarity/model.py) locally. The scorer normalizes the first token’s vector from each input and multiplies their dot product by 100.

The [sample archive](src/resume_matcher/parsing/classic_inputs.json) stores historical text and nouns keyed by the SHA-256 digest of each original PDF. The scorer reads no expected scores. The JSON field `classic_inputs` identifies each side separately. The `current` fields always use freshly parsed inputs.

| Measure | Historical inputs | Current inputs | What it measures |
| --- | ---: | ---: | --- |
| Noun similarity | 85.84 | 87.00 | Similarity of the ordered noun lists |
| Keyword coverage | 26.00 | 26.47 | Percentage of distinct job nouns present in the resume |
| TF-IDF | 40.46 | 40.49 | Cosine of word counts weighted by their frequency across the pair |
| Full text | 85.57 | 85.06 | Similarity of the extracted text |

The earlier scorer uses the first 512 tokens, including two boundary tokens. Current full-text scoring splits each document into windows of up to 510 content tokens. It takes each job window’s highest similarity to a resume window, then averages those scores weighted by job window length. Both sample texts fit in one window each. Its full-text difference comes from extraction.

## Reproduce the checks

Run after [setup](README.md#run-locally) with the bundled files in their original folders. The first command writes a local noun index to `Data/Processed/revisited.json`. This file can contain personal information if you add your own inputs.

```sh
python -m tools.prepare_samples
python -m tools.check_scores --check
python -m tools.check_scores --current
python -m unittest discover -s tests
python -m tools.evaluate_matching
```

The check reproduced all 20 entries in [classic_scores.csv](tools/classic_scores.csv) using the historical nouns. Two fresh runs produced byte-identical indexes and tables for each method. The [research check](https://github.com/srbhr/Resume-Matcher/blob/Classic/LEGACY.md#history-and-research-use) also reproduced 100 of 100 published full-text scores to three decimals on Python 3.14.10 and 3.15.3. These checks measure reproducibility.

The [20 synthetic pairs](tests/fixtures/skill_pairs.json) test whether a method gives the higher score to the snippet labeled as stronger evidence. The examples informed development. They include terse matches, aliases, copied requirements and denials. The JSON shows both scores for each case, stronger snippet first.

| Measure | Stronger first | Tie | Weaker first | Unscored |
| --- | ---: | ---: | ---: | ---: |
| Historical formula on fresh nouns | 9 | 0 | 11 | 0 |
| Keyword coverage | 5 | 3 | 12 | 0 |
| TF-IDF | 4 | 2 | 14 | 0 |
| Full text | 11 | 0 | 9 | 0 |
| Skill coverage | 18 | 2 | 0 | 0 |

Skill coverage tied on a paraphrase and on SQL experience of different durations. The vocabulary now recognizes both KiCad and Altium Designer in the electronics example.

On macOS arm64, three fresh processes per command gave these median times. The comparison used the README sample plus `--skill "responsive design" --skill JavaScript`. The baseline was commit `5860191d` on Python 3.11.18. The later comparison used `ffc6627d` on Python 3.15.3 and Node 26.15.1.

| Command | Baseline | `ffc6627d` |
| --- | ---: | ---: |
| Parse nine files | 9.20 s | 2.13 s |
| Check 20 scores from prepared inputs | 3.73 s | 0.69 s |
| Compare one pair | 4.33 s | 2.11 s |

The later version skips unused entity extraction and reuses embeddings within a batch. The parsers do different work, so the times describe these workflows on one machine.

## Optional search

After [setup](README.md#run-locally), choose **Folder** in the app or run the command below. The app parses up to 100 resumes with four readers, scores the first job and caches each additional job’s ranking when you open it. The CLI uses input order. The app numbers files in natural path order starting at 1. The ranking JSON omits filenames and document text.

The Keywords column counts distinct case-insensitive tokens shared by the job body and eligible resume evidence. It preserves technical punctuation such as C++, C# and .NET, excludes numbers and common words, and counts repeated terms once. The highlights show literal mentions. For example, “No experience with Docker” contains the keyword Docker but earns no skill credit. The separate `compare` command uses nouns for its historical keyword metric.

```sh
resume-matcher search --rank-resumes Data/JobDescription/job_desc_front_end_engineer.pdf Data/Resumes/*.pdf
```

The [ranker](src/resume_matcher/ranking.py) scores every resume before applying the CLI limit (five by default). It combines **70% skill coverage** with **30% semantic similarity**. The skill score uses the required and preferred priorities above. Similarity uses cosine on the mean of each document’s window vectors, scaled to 0–100 with negative values set to zero. The ranker skips duplicate evidence lines and gives an empty evidence set zero similarity. If the job has no recognized skills, coverage is blank and similarity alone determines the order. Ties retain input order.

Qdrant keeps only vectors and numeric IDs in memory during the request. For local FastEmbed, use a separate Python 3.14 checkout with the same BGE files and one additional tokenizer settings file.

```sh
uv sync --locked --python 3.14 --extra fastembed
source .venv/bin/activate
resume-matcher download-model
resume-matcher search --rank-resumes --fastembed Data/JobDescription/job_desc_front_end_engineer.pdf Data/Resumes/*.pdf
```

On the 20 synthetic pairs above, the FastEmbed blend ranked the stronger example first 19 times. In the budgeting pair, both resumes scored zero for skills. Similarity favored a reference to the budgeting lead over evidence of setting spending limits and predicting revenue. These examples helped develop the matcher, so the result only describes this set.

The FastEmbed extra pulls in Pillow 13.0.0, which has an [ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The text ranking path uses no ImageMath operations. The Node search extra omits Pillow.

For the reverse search, pass a folder of jobs. Results show job filenames in similarity order, with skill coverage alongside. A single comparison never needs Qdrant.

```sh
uv sync --locked --all-extras
resume-matcher search Data/JobDescription Data/Resumes/barry_allen_fe.pdf --limit 2
python -m unittest discover -s tests/search
python -m unittest discover -s tests/ocr
```

The OCR tests also require the Tesseract executable. Use `uv sync --locked --extra search` for search alone. To check the locked dependencies, run `uv audit --locked`, `npm audit` and `npm --prefix reflex.lock audit`. The route compiler imports `makeRe`. Its default minimatch 10.2.6 release triggered advisories for [resource use](https://github.com/advisories/GHSA-g3hv-75wg-m249) and [escaping](https://github.com/advisories/GHSA-c859-jr93-m5j4). The tested 11.0.30 release lacked that export. The lock pins version 6.2.3 for this compiler only. Verify the production build when updating that lock.

## Bulk ranking

Pass a single directory instead of listing thousands of filenames. The CLI reads PDF, DOCX and UTF-8 TXT files directly inside it in filename order. It skips symlinks, subdirectories and the job file. Each resume keeps its original number even when another file fails.

```sh
resume-matcher search --rank-resumes --fastembed job.pdf ./resumes \
  --workers 4 --limit 100 --skip-invalid > ranking.json
```

- Four reader threads parse files by default. Choose 1–16 with `--workers`. PDF and DOCX readers retain their separate processes and timeouts.
- FastEmbed loads the local model once per command. The ranker reuses the job vector, scores batches of 128 through in-memory Qdrant and keeps the best results across all batches. A higher `--limit` retains more rows. It defaults to five.
- The first invalid input normally stops the command. With `--skip-invalid`, the CLI reports unreadable resume numbers on standard error. It still fails if no resume is readable.
- Add `--filenames` to include the original filenames in JSON. These can identify people. Keep reports outside the repository.
- For Python 3.15, install the search extra and omit `--fastembed` to use Node. Node starts a local encoder for each batch.

In a local Python 3.14.10 FastEmbed run, the top 100 matched the first 100 rows of a complete 10,000-file ranking. Both runs took about 30 seconds on short synthetic text profiles. On 20 PDF inputs (five samples repeated four times), four readers took 2.47 seconds end to end and one reader took 3.55 seconds. Long documents and OCR need separate measurements.
