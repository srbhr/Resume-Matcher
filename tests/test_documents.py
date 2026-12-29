"""The PDF and plain-text readers accept only complete, bounded inputs."""

import unittest
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from resume_matcher.parsing.documents import (
    MAX_BYTES,
    MAX_CHARS,
    Document,
    from_bytes,
    from_file,
)
from resume_matcher.parsing.pdf_reader import MAX_PAGES

SAMPLE = Path("Data/Resumes/barry_allen_fe.pdf")


class DocumentTests(unittest.TestCase):
    def test_fresh_pdf_and_classic_are_different_sources(self) -> None:
        doc = from_file(SAMPLE)
        self.assertIn("Front-End Developer\nGoogle", doc.text)
        if doc.reference is None:
            self.fail("The bundled PDF should have historical input.")
        self.assertIn("Front-End DeveloperGoogle", doc.reference.text)
        self.assertIn("TypeScript", doc.terms)
        self.assertNotEqual(doc.terms, doc.reference.terms)
        self.assertIsNone(from_bytes(SAMPLE.read_bytes() + b"\n", ".pdf").reference)
        self.assertIsNone(Document("Worked with Python.").reference)

    def test_bad_bytes_never_leak_contents(self) -> None:
        for data, ext, message in [
            (b"not a pdf", ".pdf", "PDF"),
            (b"%PDF-test@example.com", ".pdf", "read"),
            (b"Hello", ".exe", "PDF"),
            (b"\xf0", ".txt", "UTF-8"),
            (b"\0", ".txt", "text"),
            (b" ", ".txt", "text"),
            (b"X" * (MAX_BYTES + 1), ".pdf", "size"),
        ]:
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message) as error,
            ):
                from_bytes(data, ext)
            self.assertNotIn("test@example.com", str(error.exception))

    def test_length_limits_and_decoding(self) -> None:
        self.assertEqual(from_bytes("Café".encode("utf-8-sig"), ".TXT").text, "Café")
        self.assertEqual(len(Document("x" * MAX_CHARS).text), MAX_CHARS)
        with self.assertRaises(ValueError):
            Document("x" * (MAX_CHARS + 1))

    def test_partial_encrypted_and_long_documents_fail(self) -> None:
        for pages, encrypted, error in [
            (1, False, "text layer"),
            (MAX_PAGES, False, "pages"),
            (0, True, "encrypted"),
        ]:
            with self.subTest(pages=pages):
                writer = PdfWriter()
                writer.add_page(PdfReader(SAMPLE).pages[0])
                for _ in range(pages):
                    writer.add_blank_page(width=200, height=200)
                if encrypted:
                    writer.encrypt("example")
                output = BytesIO()
                writer.write(output)
                with self.assertRaisesRegex(ValueError, error):
                    from_bytes(output.getvalue(), ".pdf")
