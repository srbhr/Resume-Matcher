"""Search jobs or rank resumes against one job using local Qdrant."""

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from scripts.documents import SUPPORTED, Document, from_file
from scripts.matching import assess, criteria
from scripts.ranking import rank_resumes, similarities


@dataclass(frozen=True)
class Match:
    resume_index: int
    job_index: int
    similarity: float
    coverage: float | None


def search(
    resumes: list[Document],
    jobs: list[Document],
    limit: int,
    *,
    fastembed: bool = False,
) -> list[Match]:
    hits = similarities(
        [doc.text for doc in resumes],
        [doc.text for doc in jobs],
        limit,
        fastembed=fastembed,
    )
    requirements = [criteria(job.body) for job in jobs]
    return [
        Match(i, j, score, assess(resumes[i], requirements[j]).score)
        for i, row in enumerate(hits)
        for j, score in row
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "jobs", type=Path, help="Jobs folder, or a single job file with --rank-resumes"
    )
    parser.add_argument(
        "resumes", type=Path, nargs="+", help="One or more resume paths"
    )
    parser.add_argument(
        "--rank-resumes",
        action="store_true",
        help="Rank all resumes by skill coverage and similarity before applying --limit.",
    )
    parser.add_argument(
        "--fastembed",
        action="store_true",
        help="Use local FastEmbed instead of Node for vector search.",
    )
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument(
        "--ocr", action="store_true", help="Use local OCR for scanned PDF pages."
    )
    args = parser.parse_args()
    try:
        if args.limit < 1:
            parser.error("Use a positive result limit.")
        resumes = [from_file(path, ocr=args.ocr) for path in args.resumes]
        if args.rank_resumes:
            job = from_file(args.jobs, ocr=args.ocr)
            rows = rank_resumes(job, resumes, fastembed=args.fastembed)
            print(json.dumps([asdict(row) for row in rows[: args.limit]], indent=2))
            return
        paths = sorted(
            path
            for path in args.jobs.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED
        )
        matches = search(
            resumes,
            [from_file(path, ocr=args.ocr) for path in paths],
            args.limit,
            fastembed=args.fastembed,
        )
    except OSError:
        parser.error("Choose a readable folder of job descriptions.")
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            [
                {
                    "resume": hit.resume_index + 1,
                    "job": paths[hit.job_index].name,
                    "similarity": hit.similarity,
                    "coverage": hit.coverage,
                }
                for hit in matches
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
