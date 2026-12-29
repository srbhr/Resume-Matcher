"""Print local parser output, including document text. Keep this output private."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from resume_matcher import parse_file


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path)
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Read scanned PDF pages using local English OCR.",
    )
    args = parser.parse_args(argv)
    try:
        doc = parse_file(args.document, ocr=args.ocr)
    except ValueError as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "info": asdict(doc.info),
                "text": doc.text,
                "lines": [asdict(line) for line in doc.lines],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
