"""Compare a resume with a job description using historical and current scores."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from resume_matcher import ResumeMatcher, manual_criteria, parse_file


def main(argv: list[str]) -> None:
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
    args = parser.parse_args(argv)
    try:
        custom = (
            manual_criteria(args.require, args.prefer)
            if args.require or args.prefer
            else None
        )
        matcher = ResumeMatcher(parse_file(args.job, ocr=args.ocr), requirements=custom)
        report = matcher.compare(
            parse_file(args.resume, ocr=args.ocr), skills=args.skill
        )
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(asdict(report), indent=2))
