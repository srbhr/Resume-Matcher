"""Check the 100 original CVs against the published DoorDash PM scores."""

import argparse
import csv
from pathlib import Path

from resume_matcher.similarity.embeddings import embed


def read_column(path: Path, column: str) -> dict[str, str]:
    values = {}
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            key = row["id"]
            if not key or key in values or not row[column]:
                raise SystemExit(f"Duplicate ID or missing data in {path.name}")
            values[key] = row[column]
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "repository", type=Path, help="Local llm-hiring-ecosystem checkout"
    )
    root = parser.parse_args().repository
    data = root / "Figure1_100Samples"
    cvs = read_column(data / "Resumes/original.csv", "CV")
    expected = read_column(data / "Scores/Scores-DD_PM-Resumes.csv", "CV DD_PM Score")
    if len(cvs) != 100 or cvs.keys() != expected.keys():
        raise SystemExit("Expected the same 100 unique IDs in both files.")
    job = (
        root
        / "sample_input_data/example_job_descriptions/PM_job_descriptions/doordash_pm.txt"
    ).read_text(encoding="utf-8")

    # The paper's score_cv.py uses full text and rounds to three decimal places.
    query, *vectors = embed([job, *cvs.values()])
    matches = 0
    for key, vector in zip(cvs, vectors, strict=True):
        score = round(float(vector @ query) * 100, 3)
        if score == float(expected[key]):
            matches += 1
    print(f"{matches}/{len(cvs)} original CV scores match at three decimal places.")
    if matches != len(cvs):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
