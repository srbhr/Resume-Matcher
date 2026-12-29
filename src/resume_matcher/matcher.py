"""Reusable job criteria for individual and batch comparisons."""

from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from .errors import InferenceError
from .matching import Assessment, Criterion, assess, criteria
from .parsing.documents import Document, from_bytes, from_file

if TYPE_CHECKING:
    from .comparison import Comparison
    from .ranking import Rank


class ResumeMatcher:
    """Pass a document or plain text. Use parse_file explicitly for paths."""

    parse_file = staticmethod(from_file)
    parse_bytes = staticmethod(from_bytes)

    def __init__(
        self, job: Document | str, *, requirements: list[Criterion] | None = None
    ) -> None:
        self.job = Document(job) if isinstance(job, str) else job
        self.requirements = (
            criteria(self.job.body) if requirements is None else list(requirements)
        )

    def match(self, resume: Document | str) -> Assessment:
        """Return weighted coverage with evidence. No model is needed."""
        return assess(resume, self.requirements)

    def compare(
        self, resume: Document | str, *, skills: list[str] | None = None
    ) -> Comparison:
        """Include Classic, TF-IDF and semantic scores with the classic extra."""
        try:
            from .comparison import compare
        except ModuleNotFoundError as exc:
            raise InferenceError(
                "Install the classic extra for full comparisons."
            ) from exc
        doc = Document(resume) if isinstance(resume, str) else resume
        return compare(doc, self.job, skills or [], self.requirements)

    def rank(self, resumes: list[Document], *, fastembed: bool = False) -> list[Rank]:
        """Rank parsed resumes using the search or fastembed extra."""
        try:
            from .ranking import rank_resumes
        except ModuleNotFoundError as exc:
            raise InferenceError(
                "Install the search or fastembed extra for ranking."
            ) from exc
        return rank_resumes(
            self.job, resumes, fastembed=fastembed, overrides=self.requirements
        )

    def rank_files(
        self,
        paths: Iterable[str | Path],
        *,
        limit: int = 5,
        workers: int = 4,
        ocr: bool = False,
        fastembed: bool = False,
    ) -> list[Rank]:
        """Read files in parallel and return the best matches across all batches."""
        try:
            from .search import rank_files
        except ModuleNotFoundError as exc:
            raise InferenceError(
                "Install the search or fastembed extra for ranking."
            ) from exc
        return rank_files(
            self.job,
            paths,
            limit=limit,
            workers=workers,
            ocr=ocr,
            fastembed=fastembed,
            overrides=self.requirements,
        )
