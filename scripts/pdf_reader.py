"""Bounded PDF extraction worker. Read bytes on stdin, write page blocks on stdout."""

import json
import math
import re
import subprocess
import sys
from collections import Counter
from contextlib import closing
from io import BytesIO

from pypdf import PageObject, PdfReader
from pypdf.errors import PdfReadError

MAX_PAGES = 20
MAX_CHARS = 45_000
MAX_PIXELS = 10_000_000


class DocumentError(ValueError):
    """A message safe to show to the reader."""


def _gutter(rows: list[str]) -> int | None:
    """Identify a repeated wide gutter, leaving ordinary paragraphs alone."""
    width = max(map(len, rows), default=0)
    if len(rows) < 3 or width < 24 or width > 500:
        return None
    gaps = [0] * (width + 1)
    for line in rows:
        for space in re.finditer(r"(?<=\S) {6,}(?=\S)", line):
            gaps[space.start() + 1] += 1
            gaps[space.end() - 1] -= 1
    for i in range(1, len(gaps)):
        gaps[i] += gaps[i - 1]
    region = range(width // 4, 3 * width // 4)
    best = max(gaps[i] for i in region)
    if best < max(3, math.ceil(len(rows) * 0.4)):
        return None
    return min((i for i in region if gaps[i] == best), key=lambda i: abs(i - width / 2))


def _columns(layout: str) -> str | None:
    rows = [line.rstrip() for line in layout.splitlines() if line.strip()]
    cut = _gutter(rows)
    if cut is None:
        return None
    left, right, ordered = [], [], []
    for line in rows:
        if len(line) > cut and line[cut - 1 : cut + 1] != "  ":
            # A title spanning the gutter separates groups of columns.
            ordered.extend([*left, *right, line.strip()])
            left, right = [], []
            continue
        if first := line[:cut].strip():
            left.append(first)
        if second := line[cut:].strip():
            right.append(second)
    return "\n".join([*ordered, *left, *right])


def _ocr(data: bytes, number: int) -> str:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise DocumentError(
            "Install the OCR extra and Tesseract to read scanned PDFs."
        ) from exc
    with pdfium.PdfDocument(data) as doc, closing(doc[number - 1]) as page:
        width, height = page.get_size()
        if min(width, height) <= 0 or max(width, height) > 10_000:
            raise DocumentError("Page dimensions are outside the OCR limit.")
        # Check the rounded bitmap size before allocating it. A scan that
        # needs downsampling below 72 dpi is unlikely to yield useful text.
        for scale in (3, 2, 1):
            if math.ceil(width * scale) * math.ceil(height * scale) <= MAX_PIXELS:
                break
        else:
            raise DocumentError("Page dimensions are outside the OCR limit.")
        with closing(page.render(scale=scale, grayscale=True)) as bitmap:
            header = f"P5\n{bitmap.width} {bitmap.height}\n255\n".encode()
            pixels = bitmap.to_numpy().tobytes()
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng"],
            input=header + pixels,
            capture_output=True,
            check=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise DocumentError(
            "OCR failed. Check Tesseract and its English language data."
        ) from exc
    return result.stdout.decode("utf-8")


def _reading_order(page: PageObject, text: str) -> tuple[str, str]:
    """Recover a reliable gutter when layout mode can retain the whole page."""
    try:
        layout = page.extract_text(
            extraction_mode="layout", layout_mode_space_vertically=False
        )
    except PdfReadError, ValueError, IndexError, ArithmeticError:
        return "plain", text

    columns = _columns(layout)
    if columns:
        # Layout mode can omit rotated text. Never silently discard it.
        if Counter("".join(columns.split())) == Counter("".join(text.split())):
            return "columns", columns
        return "plain", text
    return "pdf", text


def extract(data: bytes, *, ocr: bool = False) -> list[tuple[str, int, str]]:
    with PdfReader(BytesIO(data)) as reader:
        if reader.is_encrypted:
            raise DocumentError("Unlock encrypted PDFs before comparing.")
        if len(reader.pages) > MAX_PAGES:
            raise DocumentError(f"Use a PDF with at most {MAX_PAGES} pages.")
        pages = []
        size = 0
        for index, page in enumerate(reader.pages, 1):
            text = page.extract_text()
            if text.strip():
                if size + len(text) > MAX_CHARS:
                    raise DocumentError(
                        f"Use at most {MAX_CHARS} characters per document."
                    )
                source, text = _reading_order(page, text)
            elif ocr:
                text = _ocr(data, index)
                source = "ocr"
            else:
                raise DocumentError(f"Page {index}: No text layer. Enable OCR first.")
            if not text.strip():
                raise DocumentError(f"Page {index}: OCR found no text.")
            size += len(text)
            if size > MAX_CHARS:
                raise DocumentError(f"Use at most {MAX_CHARS} characters per document.")
            pages.append((source, index, text))
        return pages


if __name__ == "__main__":
    try:
        result = extract(sys.stdin.buffer.read(), ocr="--ocr" in sys.argv)
    except DocumentError as exc:
        sys.stdout.buffer.write(str(exc).encode())
        sys.exit(2)
    print(json.dumps(result))
