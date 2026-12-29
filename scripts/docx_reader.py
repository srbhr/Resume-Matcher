"""Parse a bounded Office document without unpacking it on disk."""

import json
import sys
from collections.abc import Iterator
from io import BytesIO
from zipfile import ZipFile

from docx import Document
from docx.document import Document as WordDocument
from docx.section import _Footer, _Header
from docx.table import Table

MAX_UNCOMPRESSED = 25 * 1024 * 1024
MAX_MEMBERS = 400


def validate(data: bytes) -> None:
    with ZipFile(BytesIO(data)) as archive:
        files = archive.infolist()
        if (
            len(files) > MAX_MEMBERS
            or sum(item.file_size for item in files) > MAX_UNCOMPRESSED
        ):
            raise ValueError("Oversized DOCX archive")
        names = set(archive.namelist())
        if (
            len(names) != len(files)
            or not {"[Content_Types].xml", "word/document.xml"} <= names
        ):
            raise ValueError("Invalid DOCX package")
        for item in files:
            name = item.filename.casefold()
            if (
                item.flag_bits & 1
                or "vbaproject" in name
                or name.startswith("word/embeddings/")
            ):
                raise ValueError("Unsupported DOCX content")
            if (
                name.endswith((".xml", ".rels"))
                and b"<!DOCTYPE" in archive.read(item).replace(b"\0", b"").upper()
            ):
                raise ValueError("Unsupported DOCX markup")


def _blocks(
    part: WordDocument | _Header | _Footer, kind: str
) -> Iterator[tuple[str, None, str]]:
    for item in part.iter_inner_content():
        if isinstance(item, Table):
            for row in item.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    yield (
                        "table" if kind == "paragraph" else kind,
                        None,
                        " | ".join(dict.fromkeys(cells)),
                    )
        elif item.text.strip():
            yield (kind, None, item.text.strip())


def extract(data: bytes) -> list[tuple[str, None, str]]:
    validate(data)
    word = Document(BytesIO(data))
    body = list(_blocks(word, "paragraph"))
    if not body:
        raise ValueError("Empty DOCX body")
    headers, footers = [], []
    for section in word.sections:
        for prefix in ("", "first_page_", "even_page_"):
            for kind, target in (("header", headers), ("footer", footers)):
                part = getattr(section, prefix + kind)
                if not part.is_linked_to_previous:
                    target.extend(_blocks(part, kind))
    return [*dict.fromkeys(headers), *body, *dict.fromkeys(footers)]


if __name__ == "__main__":
    print(json.dumps(extract(sys.stdin.buffer.read())))
