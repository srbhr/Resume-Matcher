"""Exercise the original app with the shipped PDFs in a disposable checkout."""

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
        for folder in ("scripts", "resume_matcher"):
            shutil.copytree(
                ROOT / folder,
                self.checkout / folder,
                ignore=shutil.ignore_patterns("*.yml", "__pycache__"),
            )
        # Share only the read-only runtime assets with the disposable checkout.
        for folder in ("node_modules", ".models"):
            (self.checkout / folder).symlink_to(ROOT / folder, target_is_directory=True)
        for name in (
            "run_first.py",
            "legacy_scores.py",
            "legacy_scores.csv",
            "verify_two_tickets.py",
        ):
            shutil.copy(ROOT / name, self.checkout)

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
            "import sys; from scripts.similarity.get_score import get_score; "
            "assert 'scripts.similarity.get_similarity_score' not in sys.modules; "
            "from resume_matcher.scripts import get_score, processor",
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
        imported = self.run_python("-c", "import resume_matcher.main")
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertEqual(list(saved.parent.iterdir()), [saved])
        parsed = self.run_python("-m", "resume_matcher.main")
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        self.assertEqual(saved.read_text(encoding="utf-8"), "prior output")
        (output,) = saved.parent.glob("resume_simple.txt*.json")
        self.assertIn(
            "Python",
            json.loads(output.read_text(encoding="utf-8"))["extracted_keywords"],
        )

    def test_processor_rejects_paths_and_bad_roles(self) -> None:
        for name, role in [("../sample.pdf", "resume"), ("sample.pdf", "other")]:
            with self.subTest(name=name, role=role):
                result = self.run_python(
                    "-c",
                    "from resume_matcher.scripts.processor import Processor; "
                    f"Processor({name!r}, {role!r})",
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("ValueError", result.stderr)

    def test_no_inputs_preserves_baseline(self) -> None:
        result = self.run_python("legacy_scores.py")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("run_first.py", result.stderr)
        self.assertEqual(
            (self.checkout / "legacy_scores.csv").read_bytes(),
            (ROOT / "legacy_scores.csv").read_bytes(),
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
        result = self.run_python("legacy_scores.py", "--check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing or stale data in Resumes", result.stderr)

    def test_duplicate_research_ids(self) -> None:
        folder = self.checkout / "Figure1_100Samples" / "Resumes"
        folder.mkdir(parents=True)
        (folder / "original.csv").write_text("id,CV\n1,Python\n1,Java\n")
        result = self.run_python("verify_two_tickets.py", ".")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Duplicate ID", result.stderr)

    def test_sample_scores(self) -> None:
        baseline = (ROOT / "legacy_scores.csv").read_text()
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
        parsed = self.run_python("run_first.py")
        self.assertEqual(parsed.returncode, 0, parsed.stderr)
        scores = self.run_python("legacy_scores.py")
        self.assertEqual(scores.returncode, 0, scores.stderr)
        self.assertEqual(scores.stdout, baseline)
