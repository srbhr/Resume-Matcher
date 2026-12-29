"""Search jobs or rank resumes against one job using local Qdrant."""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from heapq import nlargest
from pathlib import Path

from scripts.documents import SUPPORTED, Document, from_file
from scripts.errors import InputError
from scripts.matching import EvidenceLines, assess, criteria, evidence_lines
from scripts.ranking import BATCH_SIZE, score_resumes, similarities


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


def _folder(folder: Path) -> list[Path]:
    return sorted(
        path
        for path in folder.iterdir()
        if path.suffix.lower() in SUPPORTED and not path.is_symlink() and path.is_file()
    )


def _rank(args: argparse.Namespace) -> None:
    job = from_file(args.jobs, ocr=args.ocr)
    paths = args.resumes
    if len(paths) == 1 and paths[0].is_dir():
        paths = [p for p in _folder(paths[0]) if not p.samefile(args.jobs)]
    if not paths:
        raise InputError("No PDF, DOCX or TXT resumes found.")

    def read(item: tuple[int, Path]) -> tuple[int, EvidenceLines] | None:
        number, path = item
        try:
            return number, evidence_lines(from_file(path, ocr=args.ocr))
        except InputError as exc:
            if not args.skip_invalid:
                raise InputError(f"Resume {number}: {exc}") from exc
            print(f"Skipped resume {number}: {exc}", file=sys.stderr)
            return None

    workers = args.workers or 4
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # Prepare at most one batch ahead while the native model is running.
        parsed = pool.map(read, enumerate(paths, 1), buffersize=BATCH_SIZE)
        rows = score_resumes(
            job, (item for item in parsed if item is not None), fastembed=args.fastembed
        )
        top = nlargest(args.limit, rows, key=lambda row: row.score)
    if not top:
        raise InputError("No readable resumes found.")
    result = [asdict(row) for row in top]
    if args.filenames:
        for row in result:
            row["filename"] = paths[row["resume"] - 1].name
    print(json.dumps(result, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "jobs", type=Path, help="Jobs folder, or a single job file with --rank-resumes"
    )
    parser.add_argument(
        "resumes",
        type=Path,
        nargs="+",
        help="Resume paths, or one resume folder with --rank-resumes",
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
    parser.add_argument(
        "--limit", type=int, default=5, help="Number of results to return (default 5)"
    )
    parser.add_argument(
        "--workers",
        type=int,
        choices=range(1, 17),
        metavar="N",
        help="Parallel resume readers (1–16, default 4)",
    )
    parser.add_argument(
        "--skip-invalid",
        action="store_true",
        help="Report unreadable resumes on stderr and continue",
    )
    parser.add_argument(
        "--filenames",
        action="store_true",
        help="Include local resume filenames in the ranking JSON",
    )
    parser.add_argument(
        "--ocr", action="store_true", help="Use local OCR for scanned PDF pages."
    )
    args = parser.parse_args()
    try:
        if args.limit < 1:
            parser.error("Use a positive result limit.")
        if args.rank_resumes:
            _rank(args)
            return
        if args.workers or args.skip_invalid or args.filenames:
            parser.error(
                "--workers, --skip-invalid and --filenames require --rank-resumes."
            )
        resumes = [from_file(path, ocr=args.ocr) for path in args.resumes]
        paths = _folder(args.jobs)
        matches = search(
            resumes,
            [from_file(path, ocr=args.ocr) for path in paths],
            args.limit,
            fastembed=args.fastembed,
        )
    except OSError:
        parser.error("Choose a readable input folder.")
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
