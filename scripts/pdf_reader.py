"""Read PDF bytes on stdin in a short-lived process. Never persist the file."""

import sys
from io import BytesIO

from pypdf import PdfReader

MAX_PAGES = 20
MAX_CHARS = 45_000


class DocumentError(ValueError):
    """A message safe to show to the reader."""


def extract(data: bytes) -> str:
    with PdfReader(BytesIO(data)) as reader:
        if reader.is_encrypted:
            raise DocumentError("Unlock encrypted PDFs before comparing.")
        if len(reader.pages) > MAX_PAGES:
            raise DocumentError(f"Use a PDF with at most {MAX_PAGES} pages.")
        pages = []
        size = 0
        for index, page in enumerate(reader.pages, 1):
            text = page.extract_text()
            if not text.strip():
                raise DocumentError(f"Page {index} has no text layer. Apply OCR first.")
            size += len(text)
            if size > MAX_CHARS:
                raise DocumentError(f"Use at most {MAX_CHARS} characters per document.")
            pages.append(text)
        return " ".join(pages)


if __name__ == "__main__":
    try:
        result = extract(sys.stdin.buffer.read())
    except DocumentError as exc:
        sys.stdout.buffer.write(str(exc).encode())
        sys.exit(2)
    sys.stdout.buffer.write(result.encode("utf-8"))
