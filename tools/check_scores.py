"""Recompute the historical score matrix with reference nouns or the current parser."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

from resume_matcher.parsing.documents import reference_for
from resume_matcher.similarity.embeddings import embed

from .prepare_samples import INDEX, inputs


def load(folder: str, current: bool) -> dict[str, str]:
    error = f"Missing or stale data in {folder}. Check the PDFs and run python -m tools.prepare_samples."
    try:
        records = json.loads(INDEX.read_text(encoding="utf-8"))[folder]
        paths = inputs(folder)
        if not paths or {path.name for path in paths} != records.keys():
            raise SystemExit(error)
        documents = {}
        for path in paths:
            row = records[path.name]
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != row["sha256"] or not row["terms"]:
                raise SystemExit(error)
            sample = None if current else reference_for(digest)
            documents[path.name] = " ".join(sample.terms if sample else row["terms"])
        return documents
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise SystemExit(error) from exc


def csv_name(name: str) -> str:
    return (
        "'" + name
        if name.lstrip().startswith(("=", "+", "-", "@"))
        or name.startswith(("\t", "\r", "\n"))
        else name
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="Compare with classic_scores.csv"
    )
    mode.add_argument(
        "--current",
        action="store_true",
        help="Use fresh noun lists even for the bundled samples",
    )
    args = parser.parse_args()
    resumes = load("Resumes", args.current)
    jobs = load("JobDescription", args.current)
    vectors = embed([*resumes.values(), *jobs.values()])
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["resume", "job_description", "score"])
    for index, resume in enumerate(resumes):
        for offset, job in enumerate(jobs, len(resumes)):
            score = float(vectors[index] @ vectors[offset])
            writer.writerow([csv_name(resume), csv_name(job), round(score * 100, 2)])
    if args.check:
        if output.getvalue() != Path(__file__).with_name(
            "classic_scores.csv"
        ).read_text(encoding="utf-8"):
            raise SystemExit(
                "Scores differ from classic_scores.csv. Check the sample PDFs and model."
            )
        print(f"All {len(resumes) * len(jobs)} scores match classic_scores.csv.")
    else:
        sys.stdout.write(output.getvalue())


if __name__ == "__main__":
    main()
