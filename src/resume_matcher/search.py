"""Job search and parallel file ranking, independent of command-line options."""

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from heapq import nlargest
from pathlib import Path

from .errors import InputError
from .matching import Criterion, EvidenceLines, assess, criteria, evidence_lines
from .parsing.documents import Document, from_file
from .ranking import BATCH_SIZE, Rank, score_resumes, similarities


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


def rank_files(
    job: Document,
    paths: Iterable[str | Path],
    *,
    limit: int = 5,
    workers: int = 4,
    ocr: bool = False,
    fastembed: bool = False,
    overrides: list[Criterion] | None = None,
    on_invalid: Callable[[int, InputError], None] | None = None,
) -> list[Rank]:
    """Return the best rows with stable one-based file numbers. Reject bad inputs by default."""
    if limit < 1 or not 1 <= workers <= 16:
        raise InputError("Use a positive result limit and 1 to 16 readers.")

    def read(item: tuple[int, str | Path]) -> tuple[int, EvidenceLines] | None:
        number, path = item
        try:
            return number, evidence_lines(from_file(path, ocr=ocr))
        except InputError as exc:
            if on_invalid is None:
                raise InputError(f"Resume {number}: {exc}") from exc
            on_invalid(number, exc)
            return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        # Prepare at most one batch ahead while the native model is running.
        parsed = pool.map(read, enumerate(paths, 1), buffersize=BATCH_SIZE)
        rows = score_resumes(
            job,
            (item for item in parsed if item is not None),
            fastembed=fastembed,
            overrides=overrides,
        )
        top = nlargest(limit, rows, key=lambda row: row.score)
    if not top:
        raise InputError("No readable resumes found.")
    return top
