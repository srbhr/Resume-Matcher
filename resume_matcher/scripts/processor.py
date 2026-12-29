"""Compatibility writer for the older package's per-file keyword JSON."""

import json
import logging
from pathlib import Path

from scripts.documents import from_file

from .utils import PROJECT_ROOT, generate_unique_id

DATA = Path(PROJECT_ROOT) / "Data"
FOLDERS = {"resume": "Resumes", "job_description": "JobDescription"}
LOG = logging.getLogger(__name__)


def document_path(root: Path, name: str) -> Path:
    if not name or name in {".", ".."} or Path(name).name != name or "\\" in name:
        raise ValueError("Expected one document filename.")
    path = root / name
    if path.is_symlink() or not path.resolve().is_relative_to(DATA.resolve()):
        raise ValueError("Use a local document in the data folder.")
    return path


class Processor:
    def __init__(self, input_file: str, file_type: str) -> None:
        if file_type not in FOLDERS:
            raise ValueError("Choose resume or job_description.")
        self.file_type = file_type
        self.source = document_path(DATA / FOLDERS[file_type], input_file)
        self.destination = DATA / "Processed" / FOLDERS[file_type]

    def process(self) -> bool:
        try:
            terms = from_file(self.source).terms
            identifier = generate_unique_id()
            output = document_path(
                self.destination,
                f"{self.file_type}_{self.source.name}{identifier}.json",
            )
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("x", encoding="utf-8") as stream:
                json.dump(
                    {"unique_id": identifier, "extracted_keywords": terms}, stream
                )
        except (OSError, ValueError) as exc:
            LOG.error("Could not process %s (%s)", self.file_type, type(exc).__name__)
            return False
        return True
