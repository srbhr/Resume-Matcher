"""Compare Classic and Revisited locally on two PDFs or UTF-8 text files."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from scripts.comparison import compare
from scripts.documents import from_file
from scripts.metrics import (
    keyword_coverage,
    skill_evidence,
    tfidf_similarity,
)

__all__ = ["keyword_coverage", "read_text", "skill_evidence", "tfidf_similarity"]


def read_text(path: Path) -> str:
    return from_file(path).text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resume", type=Path)
    parser.add_argument("job", type=Path)
    parser.add_argument(
        "--skill",
        action="append",
        default=[],
        help="Look up the closest resume line for this skill. Repeatable.",
    )
    args = parser.parse_args()
    try:
        report = compare(from_file(args.resume), from_file(args.job), args.skill)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(asdict(report), indent=2))


if __name__ == "__main__":
    main()
