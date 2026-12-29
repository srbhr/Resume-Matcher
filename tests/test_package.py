"""The public API must work away from the checkout, including with a minimal install."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from resume_manager import ResumeMatcher
from resume_matcher import Document, parse_bytes, parse_file


class PackageTests(unittest.TestCase):
    def test_reuse_job_for_files_bytes_and_text(self) -> None:
        job = Document("Required: Python or Java. Preferred: SQL.")
        matcher = ResumeMatcher(job)
        self.assertEqual(matcher.match("Built Java APIs").score, 80)
        self.assertEqual(matcher.match(parse_bytes(b"Python, SQL", ".txt")).score, 100)
        self.assertEqual(matcher.match("No Python experience").score, 0)
        self.assertEqual(ResumeMatcher("Required: SQL").match("SQL").score, 100)

    def test_parse_from_another_directory_without_loading_optional_engines(
        self,
    ) -> None:
        path = Path("Data/Resumes/barry_allen_fe.pdf").resolve()
        self.assertEqual(parse_file(str(path)).text, parse_file(path).text)
        with tempfile.TemporaryDirectory() as root:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-c",
                    (
                        "import sys; from resume_matcher import ResumeMatcher, parse_file; "
                        "doc = parse_file(sys.argv[1]); "
                        "assert not {'spacy', 'reflex', 'fastembed', 'qdrant_client', 'numpy', 'tokenizers'} & sys.modules.keys(); "
                        "print(ResumeMatcher('Required: JavaScript').match(doc).score)"
                    ),
                    str(path),
                ],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(result.stdout.strip(), "100.0")
            self.assertFalse(list(Path(root).iterdir()))

    def test_module_cli_in_an_empty_directory(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "sample.txt")
            path.write_text("Skills: Python")
            result = subprocess.run(
                [sys.executable, "-I", "-m", "resume_matcher", "parse", str(path)],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(json.loads(result.stdout)["text"], "Skills: Python")
