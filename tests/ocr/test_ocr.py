"""Requires the OCR extra and the local English Tesseract language data."""

import unittest
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)

from resume_matcher.parsing.documents import from_bytes


def mixed_pdf() -> bytes:
    source = Path("Data/JobDescription/job_desc_front_end_engineer.pdf")
    writer = PdfWriter()
    writer.add_page(PdfReader(source).pages[0])
    with pdfium.PdfDocument(source) as document:
        page = document[0]
        width, height = page.get_size()
        bitmap = page.render(scale=2, grayscale=True)
        image = DecodedStreamObject()
        image.set_data(bitmap.to_numpy().tobytes())
        image.update(
            {
                NameObject("/Type"): NameObject("/XObject"),
                NameObject("/Subtype"): NameObject("/Image"),
                NameObject("/ColorSpace"): NameObject("/DeviceGray"),
                NameObject("/Width"): NumberObject(bitmap.width),
                NameObject("/Height"): NumberObject(bitmap.height),
                NameObject("/BitsPerComponent"): NumberObject(8),
            }
        )
    target = writer.add_blank_page(width, height)
    target[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/XObject"): DictionaryObject(
                {NameObject("/Im"): writer._add_object(image)}
            )
        }
    )
    content = DecodedStreamObject()
    content.set_data(f"q {width} 0 0 {height} 0 0 cm /Im Do Q".encode())
    target[NameObject("/Contents")] = writer._add_object(content)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


class OCRTests(unittest.TestCase):
    def test_overlarge_scans_are_rejected_before_rasterization(self) -> None:
        writer = PdfWriter()
        writer.add_blank_page(width=5000, height=5000)
        buf = BytesIO()
        writer.write(buf)
        with self.assertRaisesRegex(ValueError, "dimensions"):
            from_bytes(buf.getvalue(), ".pdf", ocr=True)

    def test_only_the_scan_is_transcribed(self) -> None:
        pdf = mixed_pdf()
        with self.assertRaisesRegex(ValueError, "Page 2"):
            from_bytes(pdf, ".pdf")
        doc = from_bytes(pdf, ".pdf", ocr=True)
        self.assertEqual(doc.info.ocr_pages, [2])
        self.assertTrue(
            any(line.page == 2 and "JavaScript" in line.text for line in doc.lines)
        )
        self.assertIn("OCR", doc.info.warnings[0])
