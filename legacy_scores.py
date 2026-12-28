"""Score parsed document pairs without changing the reference CSV. See LEGACY.md."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from scripts.similarity.get_score import get_score
from scripts.utils import get_filenames_from_dir


def load(folder: str, prefix: str) -> dict[str, str]:
    documents = {}
    source = Path("Data", folder)
    for path in sorted(Path("Data/Processed", folder).glob(f"{prefix}*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        # Strip the parser's UUID suffix without splitting on ".pdf" in a filename.
        name = path.name.removeprefix(prefix).removesuffix(data["unique_id"] + ".json")
        text = " ".join(data["extracted_keywords"])
        if not text.strip() or name in documents:
            raise SystemExit(
                f"Empty or duplicate input in {folder}. Check the PDFs and run run_first.py."
            )
        documents[name] = text
    inputs = set(get_filenames_from_dir(str(source))) if source.is_dir() else set()
    if not documents or documents.keys() != inputs:
        raise SystemExit(
            f"Missing or stale data in {folder}. Check the PDFs and run run_first.py."
        )
    return documents


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare the sample scores with legacy_scores.csv",
    )
    args = parser.parse_args()
    resumes = load("Resumes", "Resume-")
    jobs = load("JobDescription", "JobDescription-")
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["resume", "job_description", "score"])
    for resume, resume_text in resumes.items():
        for job, job_text in jobs.items():
            score = get_score(resume_text, job_text)[0].score
            writer.writerow([resume, job, round(score * 100, 2)])

    if args.check:
        if output.getvalue() != Path("legacy_scores.csv").read_text(encoding="utf-8"):
            raise SystemExit(
                "Scores differ from legacy_scores.csv. Check the sample PDFs and model."
            )
        print(f"All {len(resumes) * len(jobs)} scores match legacy_scores.csv.")
    else:
        sys.stdout.write(output.getvalue())


if __name__ == "__main__":
    main()
