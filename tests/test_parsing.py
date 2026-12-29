"""Synthetic layout, Word, validation and parser-to-scorer contracts."""

import json
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from docx import Document as Word
from pypdf import PageObject, PdfWriter
from pypdf.errors import PdfReadError
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from resume_matcher.comparison import compare
from resume_matcher.parsing.documents import Document, from_bytes


def columns() -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    rows = [
        ("Skills", "Experience"),
        ("Python and SQL", "Built payments APIs"),
        ("Azure", "Reduced costs by 20 percent"),
        ("Education", "Projects"),
        ("Computer Science", "Hosted in AWS"),
    ]
    commands = []
    for index, (left, right) in enumerate(rows):
        for x, text in [(42, left), (305, right)]:
            commands.append(f"BT /F1 14 Tf {x} {720 - index * 30} Td ({text}) Tj ET")
    stream = DecodedStreamObject()
    stream.set_data("\n".join(commands).encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def word_file() -> bytes:
    doc = Word()
    doc.sections[0].header.paragraphs[0].text = "Kubernetes"
    doc.add_heading("Experience", level=1)
    doc.add_paragraph("Built payment APIs.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Cloud"
    table.cell(0, 1).text = "AWS"
    doc.add_paragraph("Coached SQL analysts.")
    doc.sections[0].footer.paragraphs[0].text = "Contact the author."
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


class ParserTests(unittest.TestCase):
    def test_read_two_columns_in_order(self) -> None:
        doc = from_bytes(columns(), ".pdf")
        self.assertLess(
            doc.text.index("Computer Science"), doc.text.index("Experience")
        )
        self.assertEqual(doc.info.column_pages, [1])
        self.assertEqual(doc.info.ocr_pages, [])
        self.assertEqual(doc.lines[1].section, "Skills")
        self.assertEqual(doc.lines[-1].section, "Projects")
        self.assertEqual(doc.lines[-1].page, 1)
        self.assertIn("columns", doc.info.warnings[0].lower())

    def test_failed_layout_keeps_the_text_layer_with_a_warning(self) -> None:
        from resume_matcher.parsing.pdf_reader import extract

        plain = PageObject.extract_text

        def fail_layout(page: PageObject, **kwargs: str) -> str:
            if kwargs.get("extraction_mode") == "layout":
                raise PdfReadError("Layout unavailable")
            return plain(page)

        with patch.object(PageObject, "extract_text", fail_layout):
            [(source, number, text)] = extract(columns())
        self.assertIn("Computer Science", text)
        doc = Document(
            text, format="pdf", origins=((source, number),) * len(text.splitlines())
        )
        self.assertTrue(any("layout" in note for note in doc.info.warnings))

    def test_word_text_tables_and_margins_keep_their_source(self) -> None:
        doc = from_bytes(word_file(), ".docx")
        self.assertEqual(doc.info.format, "docx")
        self.assertEqual(
            [line.source for line in doc.lines],
            ["header", "paragraph", "paragraph", "table", "paragraph", "footer"],
        )
        self.assertEqual(doc.lines[3].section, "Experience")
        self.assertIn("AWS", doc.lines[3].text)
        self.assertTrue(all(line.page is None for line in doc.lines))
        result = compare(doc, Document("Required: AWS and Kubernetes"), [])
        self.assertEqual(result.assessment.score, 50)
        self.assertEqual(result.assessment.items[0].resume_line, 4)
        self.assertEqual(result.parsing["resume"], doc.info)
        self.assertEqual(result.assessment.items[1].status, "missing")

    def test_invalid_word_archives_are_rejected(self) -> None:
        invalid = BytesIO()
        with ZipFile(invalid, "w") as archive:
            archive.writestr("word/document.xml", "<!DOCTYPE xml><xml/>")
            archive.writestr("[Content_Types].xml", "not a valid package")
        for content in (b"not a zip", invalid.getvalue()):
            with self.assertRaisesRegex(ValueError, "DOCX"):
                from_bytes(content, ".docx")

    def test_parser_cli_emits_traceable_lines_without_loading_the_model(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "resume.docx")
            path.write_bytes(word_file())
            result = subprocess.run(
                [sys.executable, "-m", "resume_matcher", "parse", str(path)],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
            data = json.loads(result.stdout)
            self.assertEqual(data["lines"][3]["number"], 4)
            self.assertEqual(data["lines"][3]["section"], "Experience")
            self.assertEqual(data["info"]["format"], "docx")
            self.assertIn("Cloud", data["text"])
            self.assertNotIn("score", data)
