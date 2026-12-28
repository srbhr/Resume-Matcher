"""Score every parsed resume against every parsed job description.

Run download_model.py and run_first.py first. Writes legacy_scores.csv, using the same
get_score() call and rounding as streamlit_app.py. See LEGACY.md.
"""

import csv
import json
from pathlib import Path

from scripts.similarity.get_score import get_score


def load(folder, prefix):
    # Files are named <prefix><original name>.pdf<uuid>.json
    for path in sorted(Path("Data/Processed", folder).glob("*.json")):
        name = path.name[len(prefix) :].split(".pdf")[0] + ".pdf"
        yield name, " ".join(json.loads(path.read_text())["extracted_keywords"])


jobs = list(load("JobDescription", "JobDescription-"))
with open("legacy_scores.csv", "w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["resume", "job_description", "score"])
    for resume, resume_text in load("Resumes", "Resume-"):
        for job, job_text in jobs:
            score = get_score(resume_text, job_text)[0].score
            writer.writerow([resume, job, round(score * 100, 2)])
