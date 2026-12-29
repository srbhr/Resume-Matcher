"""Bounded inputs and the two different sources for a Classic comparison."""

import hashlib
import json
import logging
import subprocess
import sys
from dataclasses import dataclass
from functools import cache, cached_property
from pathlib import Path
from threading import Lock

from .pdf_reader import MAX_CHARS

MAX_BYTES = 5 * 1024 * 1024
_PARSER_LOCK = Lock()


@dataclass(frozen=True)
class Reference:
    text: str
    terms: list[str]


@cache
def _samples() -> dict[str, Reference]:
    path = Path(__file__).with_name("classic_inputs.json")
    return {
        digest: Reference(row["text"], row["terms"])
        for digest, row in json.loads(path.read_text(encoding="utf-8")).items()
    }


def reference_for(digest: str) -> Reference | None:
    return _samples().get(digest)


@dataclass(frozen=True)
class Document:
    text: str
    fingerprint: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip() or "\0" in self.text:
            raise ValueError("Both documents need readable text.")
        if len(self.text) > MAX_CHARS:
            raise ValueError(f"Use at most {MAX_CHARS} characters per document.")

    @property
    def reference(self) -> Reference | None:
        """Only identical sample bytes have known historical parser output."""
        return reference_for(self.fingerprint)

    @cached_property
    def terms(self) -> list[str]:
        # Classic cleans twice, once in ParseResume and again in DataExtractor.
        # Keep the pipeline order and skip its unrelated NER and n-gram work.
        from .Extractor import DataExtractor
        from .Extractor import nlp as small
        from .utils.Utils import TextCleaner
        from .utils.Utils import nlp as medium

        stages = ["tok2vec", "tagger", "attribute_ruler"]
        with (
            _PARSER_LOCK,
            medium.memory_zone(),
            small.memory_zone(),
            medium.select_pipes(enable=stages),
            small.select_pipes(enable=stages),
        ):
            return DataExtractor(
                TextCleaner.clean_text(self.text)
            ).extract_particular_words()


def _pdf(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise ValueError("Expected a PDF document.")
    try:
        process = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).with_name("pdf_reader.py"))],
            input=data,
            check=False,
            capture_output=True,
            timeout=12,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(
            "Reading this PDF took too long. Paste its text instead."
        ) from exc
    if process.returncode == 2 and process.stdout:
        raise ValueError(process.stdout.decode())
    if process.returncode:
        logging.getLogger(__name__).warning(
            "PDF reader exited with status %d", process.returncode
        )
        raise ValueError("Could not read this PDF. Try pasting its text.")
    return process.stdout.decode()


def from_bytes(data: bytes, suffix: str) -> Document:
    if len(data) > MAX_BYTES:
        raise ValueError("Maximum file size is 5 MiB.")
    match suffix.lower():
        case ".pdf":
            text = _pdf(data)
        case ".txt":
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise ValueError("Text files must use UTF-8.") from exc
        case _:
            raise ValueError("Choose a PDF or UTF-8 text file.")
    return Document(text, hashlib.sha256(data).hexdigest())


def from_file(path: Path) -> Document:
    try:
        with path.open("rb") as stream:
            return from_bytes(stream.read(MAX_BYTES + 1), path.suffix)
    except OSError as exc:
        raise ValueError("Could not open an input document.") from exc
