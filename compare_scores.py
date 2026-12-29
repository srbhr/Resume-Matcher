"""Compare Classic and Revisited locally on PDF, DOCX or UTF-8 text."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from scripts.comparison import compare
from scripts.documents import from_file
from scripts.matching import manual_criteria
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
    for flag in ("--require", "--prefer"):
        parser.add_argument(
            flag,
            action="append",
            default=[],
            metavar="SKILL",
            help="Replace auto-detection with explicit criteria. Repeat per skill or group with 'or'.",
        )
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Use local English OCR for image-only PDF pages.",
    )
    args = parser.parse_args()
    try:
        custom = (
            manual_criteria(args.require, args.prefer)
            if args.require or args.prefer
            else None
        )
        report = compare(
            from_file(args.resume, ocr=args.ocr),
            from_file(args.job, ocr=args.ocr),
            args.skill,
            custom,
        )
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(asdict(report), indent=2))


if __name__ == "__main__":
    main()
