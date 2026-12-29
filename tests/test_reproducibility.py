"""Exercise the reproducibility tools with the shipped PDFs in a disposable checkout."""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ClassicTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.checkout = Path(temp.name) / "renamed checkout"
        shutil.copytree(
            ROOT / "tools",
            self.checkout / "tools",
            ignore=shutil.ignore_patterns("__pycache__"),
        )

    def run_python(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, *args],
            cwd=self.checkout,
            check=False,
            capture_output=True,
            text=True,
            timeout=180,
        )

    def test_renamed_checkout(self) -> None:
        result = self.run_python(
            "-c",
            "import sys; from resume_matcher.similarity.embeddings import get_score; "
            "assert 'streamlit' not in sys.modules; "
            "from resume_matcher import parse_file",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_package_import_and_explicit_parse_leave_existing_files_alone(self) -> None:
        base = self.checkout / "Data"
        for name in ("Resumes", "JobDescription"):
            (base / name).mkdir(parents=True)
            (base / "Processed" / name).mkdir(parents=True)
        saved = base / "Processed/Resumes/keep.json"
        saved.write_text("prior output", encoding="utf-8")
        (base / "Resumes/simple.txt").write_text("Python developer", encoding="utf-8")
        (base / "JobDescription/job.txt").write_text(
            "Python developer", encoding="utf-8"
        )
        imported = self.run_python("-c", "import tools.prepare_samples")
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertEqual(list(saved.parent.iterdir()), [saved])
        index = base / "Processed/revisited.json"
        self.assertFalse(index.exists())
        parsed = self.run_python("-m", "tools.prepare_samples")
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        self.assertEqual(saved.read_text(encoding="utf-8"), "prior output")
        self.assertIn(
            "Python", json.loads(index.read_text())["Resumes"]["simple.txt"]["terms"]
        )

    def test_processor_rejects_paths_and_bad_roles(self) -> None:
        for folder in ("../sample.pdf", "other"):
            with self.subTest(folder=folder):
                result = self.run_python(
                    "-c",
                    f"from tools.prepare_samples import inputs; inputs({folder!r})",
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("ValueError", result.stderr)

    def test_no_inputs_preserves_baseline(self) -> None:
        result = self.run_python("-m", "tools.check_scores")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tools.prepare_samples", result.stderr)
        self.assertEqual(
            (self.checkout / "tools/classic_scores.csv").read_bytes(),
            (ROOT / "tools/classic_scores.csv").read_bytes(),
        )

    def test_partial_parse_cannot_pass_as_a_complete_run(self) -> None:
        folder = self.checkout / "Data" / "Resumes"
        folder.mkdir(parents=True)
        for name in ("a.pdf", "b.pdf"):
            (folder / name).touch()
        parsed = self.checkout / "Data" / "Processed" / "Resumes"
        parsed.mkdir(parents=True)
        (parsed / "Resume-a.pdf123.json").write_text(
            json.dumps({"unique_id": "123", "extracted_keywords": ["Python"]})
        )
        result = self.run_python("-m", "tools.check_scores", "--check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing or stale data in Resumes", result.stderr)

    def test_duplicate_research_ids(self) -> None:
        folder = self.checkout / "Figure1_100Samples" / "Resumes"
        folder.mkdir(parents=True)
        (folder / "original.csv").write_text("id,CV\n1,Python\n1,Java\n")
        result = self.run_python("-m", "tools.verify_two_tickets", ".")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Duplicate ID", result.stderr)

    def test_sample_scores(self) -> None:
        baseline = (ROOT / "tools/classic_scores.csv").read_text()
        pairs = list(csv.DictReader(baseline.splitlines()))
        self.assertEqual(len(pairs), 20)
        for folder, key in (
            ("Resumes", "resume"),
            ("JobDescription", "job_description"),
        ):
            dest = self.checkout / "Data" / folder
            dest.mkdir(parents=True)
            for pdf in {row[key] for row in pairs}:
                shutil.copy(ROOT / "Data" / folder / pdf, dest)
        parsed = self.run_python("-m", "tools.prepare_samples")
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        scores = self.run_python("-m", "tools.check_scores")
        self.assertEqual(scores.returncode, 0, scores.stderr)
        self.assertEqual(scores.stdout, baseline)
