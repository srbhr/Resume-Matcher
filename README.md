# Resume Matcher Classic Revisited

This experiment compares scoring methods on the same two PDFs. It uses the original [Classic](https://github.com/srbhr/Resume-Matcher/tree/Classic) requirements and embedding model. The historical reference scores stay in [legacy_scores.csv](legacy_scores.csv).

> **Use only trusted samples in an isolated environment.** The original dependencies have known vulnerabilities. This experiment does not address those advisories.

Follow the [Python 3.11 setup](LEGACY.md#run-the-example) through `python download_model.py`, then run

```sh
python compare_scores.py Data/Resumes/barry_allen_fe.pdf Data/JobDescription/job_desc_front_end_engineer.pdf --skill "responsive design" --skill "JavaScript"
```

The command prints JSON. The example produced these results on macOS with Python 3.11.18.

| Field | Result | Calculation |
| --- | ---: | --- |
| `classic` | 85.84 | Cosine similarity of the two noun lists, using the original scorer |
| `keyword_coverage` | 26.00 | Percentage of distinct job nouns found in the resume, ignoring case |
| `tf_idf` | 40.46 | Cosine similarity of word TF-IDF vectors fitted to the pair |
| `full_text` | 85.57 | Original scorer applied to the raw extracted text, subject to FastEmbed's 512-token limit |

Each `--skill` searches the resume lines for the nearest embedding. For responsive design, the best match was line 18 with a similarity of 91.03. Line numbers start at 1 in the extracted text. A nearest line exists even when the applicant lacks the skill. Review the text before drawing conclusions.

Cosine scores are multiplied by 100. Each column answers a different question, so avoid averaging the results. These samples have no hiring outcome labels to establish which method works best.

Run `python -m unittest discover -s tests -v` to check the comparison and the original sample scores. Cite [Resume Matcher](https://github.com/srbhr/Resume-Matcher/blob/main/CITATION.cff) and record the exact commit, metric and requested skills.
