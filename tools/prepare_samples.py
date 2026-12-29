"""Prepare a local noun index without clearing any existing files."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from resume_matcher.parsing.documents import SUPPORTED, from_file

INDEX = Path("Data/Processed/revisited.json")
FOLDERS = ("Resumes", "JobDescription")


def inputs(folder: str) -> list[Path]:
    if folder not in FOLDERS or Path("Data", folder).is_symlink():
        raise ValueError("Choose a local sample folder.")
    return sorted(
        path
        for path in Path("Data", folder).glob("*")
        if not path.is_symlink() and path.is_file() and path.suffix.lower() in SUPPORTED
    )


def main() -> None:
    batches = {}
    for folder in FOLDERS:
        documents = {}
        for path in inputs(folder):
            doc = from_file(path)
            if not doc.terms:
                raise ValueError(f"No nouns extracted from a document in {folder}.")
            documents[path.name] = {
                "sha256": doc.fingerprint,
                "terms": doc.terms,
            }
        if not documents:
            raise ValueError(f"No PDF, DOCX or text files in Data/{folder}.")
        batches[folder] = documents
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=INDEX.parent) as tmp:
        candidate = Path(tmp, INDEX.name)
        candidate.write_text(json.dumps(batches), encoding="utf-8")
        candidate.replace(INDEX)
    print(
        f"Parsed {sum(map(len, batches.values()))} files. Run python -m tools.check_scores --check."
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
