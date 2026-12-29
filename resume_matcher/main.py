"""Compatibility entry point. Importing it must not start a parse or touch files."""

from .run_first import run_first
from .scripts.get_score import get_score
from .scripts.processor import DATA, FOLDERS, document_path
from .scripts.utils import get_filenames_from_dir, read_json

__all__ = ["get_filenames_from_dir", "process_files", "run_first"]


def _nouns(role: str, filename: str) -> str:
    path = document_path(DATA / "Processed" / FOLDERS[role], filename)
    return " ".join(read_json(path)["extracted_keywords"])


def process_files(resume: str, job_description: str) -> None:
    left = _nouns("resume", resume)
    right = _nouns("job_description", job_description)
    for hit in get_score(left, right):
        print(hit.score)


if __name__ == "__main__":
    run_first()
