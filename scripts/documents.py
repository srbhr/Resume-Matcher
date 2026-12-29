"""Bounded inputs and the two different sources for a Classic comparison."""

import hashlib
import json
import logging
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache, cached_property
from pathlib import Path
from threading import Lock
from typing import cast

from .errors import InputError
from .pdf_reader import MAX_CHARS

SUPPORTED = (".pdf", ".docx", ".txt")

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
class Line:
    number: int
    text: str
    section: str
    source: str
    page: int | None

    @property
    def content(self) -> str:
        """Exclude heading labels while retaining the original line for display."""
        heading, _, tail = self.text.partition(":")
        return tail.strip() if _section(heading) else self.text


@dataclass(frozen=True)
class ParseInfo:
    format: str
    sections: list[str]
    ocr_pages: list[int]
    column_pages: list[int]
    warnings: list[str]


_SECTIONS = {
    "Experience": r"(?:work |professional |relevant |employment )?experience|employment history|work history",
    "Projects": r"(?:personal |selected |professional )?projects?",
    "Skills": r"(?:technical |core |key )?skills|technologies|toolbox|core competencies",
    "Education": r"education|academic background",
    "Certifications": r"certifications?|licenses?",
    "Summary": r"(?:professional )?summary|profile|objective",
    "Requirements": r"(?:job |minimum )?requirements|job description|(?:required |preferred |minimum )?qualifications|desired skills",
    "References": r"references",
    "Responsibilities": r"(?:key )?responsibilities",
}


def _section(text: str) -> str | None:
    if len(text) > 60:
        return None
    return next(
        (
            name
            for name, pattern in _SECTIONS.items()
            if re.fullmatch(pattern, text.strip(), re.IGNORECASE)
        ),
        None,
    )


def _pages(numbers: list[int]) -> str:
    label = "page" if len(numbers) == 1 else "pages"
    return label + " " + ", ".join(map(str, numbers))


@dataclass(frozen=True)
class Document:
    text: str
    fingerprint: str = ""
    format: str = "text"
    origins: tuple[tuple[str, int | None], ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip() or "\0" in self.text:
            raise InputError("Both documents need readable text.")
        if len(self.text) > MAX_CHARS:
            raise InputError(f"Use at most {MAX_CHARS} characters per document.")

    @cached_property
    def lines(self) -> tuple[Line, ...]:
        section = "Resume"
        lines = []
        for number, raw in enumerate(self.text.splitlines(), 1):
            origin, page = self.origins[number - 1] if self.origins else ("text", None)
            if not raw.strip():
                continue
            if origin not in {"header", "footer"}:
                section = _section(raw.partition(":")[0]) or section
            lines.append(Line(number, raw.strip(), section, origin, page))
        return tuple(lines)

    @cached_property
    def body(self) -> str:
        """Keep line numbers stable while excluding DOCX margins from evidence."""
        if self.format != "docx":
            return self.text
        return "\n".join(
            "" if self.origins[i][0] in {"header", "footer"} else text
            for i, text in enumerate(self.text.splitlines())
        )

    @cached_property
    def info(self) -> ParseInfo:
        sections = list(
            dict.fromkeys(
                line.section for line in self.lines if line.section != "Resume"
            )
        )

        def pages(source: str) -> list[int]:
            return sorted(
                {page for kind, page in self.origins if kind == source and page}
            )

        ocr = pages("ocr")
        columns = pages("columns")
        notes = []
        if ocr:
            notes.append(f"Check the OCR text on {_pages(ocr)}.")
        if columns:
            notes.append(f"Check the order of the columns on {_pages(columns)}.")
        if plain := pages("plain"):
            notes.append(
                f"Could not verify the layout on {_pages(plain)}. Check the reading order."
            )
        if any(kind in {"header", "footer"} for kind, _ in self.origins):
            notes.append("Word headers and footers are excluded from skill evidence.")
        return ParseInfo(self.format, sections, ocr, columns, notes)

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
            # The historical class declares this as a one-argument function
            # without a staticmethod decorator. Use it on the class only.
            clean = cast(Callable[[str], str], TextCleaner.clean_text)
            return DataExtractor(clean(self.text)).extract_particular_words()


def _read_blocks(
    data: bytes, kind: str, ocr: bool
) -> list[tuple[str, int | None, str]]:
    """Isolate complex readers. Only our own validation messages reach the UI."""
    reader = Path(__file__).with_name(
        "pdf_reader.py" if kind == "pdf" else "docx_reader.py"
    )
    args = [sys.executable, "-I", str(reader)]
    if ocr and kind == "pdf":
        args.append("--ocr")
    try:
        process = subprocess.run(
            args,
            input=data,
            check=False,
            capture_output=True,
            timeout=90 if ocr else 12,
        )
    except subprocess.TimeoutExpired as exc:
        raise InputError("Parsing took too long. Try pasting the text.") from exc
    if process.returncode == 2 and process.stdout:
        raise InputError(process.stdout.decode())
    if process.returncode:
        logging.getLogger(__name__).warning(
            "%s reader exited with status %d", kind, process.returncode
        )
        raise InputError(f"Could not read this {kind.upper()}. Try pasting its text.")
    return json.loads(process.stdout)


def from_bytes(data: bytes, suffix: str, *, ocr: bool = False) -> Document:
    if len(data) > MAX_BYTES:
        raise InputError("Maximum file size is 5 MiB.")
    suffix = suffix.lower()
    digest = hashlib.sha256(data).hexdigest()
    if suffix not in SUPPORTED:
        raise InputError("Choose a PDF, DOCX or UTF-8 text file.")
    if suffix == ".txt":
        try:
            return Document(data.decode("utf-8-sig"), digest)
        except UnicodeDecodeError as exc:
            raise InputError("Text files must use UTF-8.") from exc
    if suffix == ".pdf" and not data.startswith(b"%PDF-"):
        raise InputError("Expected a PDF document.")
    kind = suffix[1:]
    content, origins = [], []
    for source, page, text in _read_blocks(data, kind, ocr):
        for line in text.splitlines():
            content.append(line)
            origins.append((source, page))
    return Document("\n".join(content), digest, kind, tuple(origins))


def from_file(path: Path, *, ocr: bool = False) -> Document:
    try:
        with path.open("rb") as stream:
            return from_bytes(stream.read(MAX_BYTES + 1), path.suffix, ocr=ocr)
    except OSError as exc:
        raise InputError("Could not open an input document.") from exc
