"""Optional Qdrant integration. Run with the search extra installed."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.documents import Document
from search_jobs import search


class SearchTests(unittest.TestCase):
    def test_index_is_reused_across_queries_and_payloads_stay_private(self) -> None:
        first = Document("Patient care and clinical documentation.")
        second = Document("Python and SQL data engineering.")
        matches = search([second, first], [first, second], 1)
        self.assertEqual([row.job_index for row in matches], [1, 0])
        self.assertEqual([row.coverage for row in matches], [100, 100])
        self.assertEqual([row.similarity for row in matches], [100, 100])

    def test_empty_and_invalid_collections(self) -> None:
        for left, right, limit in [
            ([], ["Python"], 1),
            (["Job"], [], 1),
            (["Role"], ["SQL"], 0),
        ]:
            with self.assertRaises(ValueError):
                search(list(map(Document, left)), list(map(Document, right)), limit)

    def test_command_writes_job_reference_but_no_resume_text(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            jobs = folder / "jobs"
            jobs.mkdir()
            (jobs / "analyst.txt").write_text("Requires SQL and Excel")
            resume = folder / "applicant.txt"
            resume.write_text("name@example.org\nBuilt reports using SQL.")
            result = subprocess.run(
                [sys.executable, "search_jobs.py", str(jobs), str(resume)],
                capture_output=True,
                text=True,
                timeout=40,
                check=True,
            )
            self.assertNotIn("applicant", result.stdout)
            self.assertNotIn("name@", result.stdout + result.stderr)
            row = json.loads(result.stdout)[0]
            self.assertEqual((row["job"], row["coverage"]), ("analyst.txt", 50))
