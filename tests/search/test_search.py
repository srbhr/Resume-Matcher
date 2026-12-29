"""Optional Qdrant integration. Run with the search extra installed."""

import json
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from scripts.documents import Document
from scripts.ranking import rank_resumes
from search_jobs import search


class SearchTests(unittest.TestCase):
    def test_folder_top_k_spans_batches_with_stable_source_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            job = folder / "job.txt"
            job.write_text("Required: SQL. Preferred: Excel.")
            for i in range(130):
                (folder / f"{i:03}.txt").write_text("Built dashboards.")
            (folder / "001.txt").write_bytes(b"\xff")
            (folder / "128.txt").write_text("Used SQL and Excel.")
            (folder / "129.txt").write_text("Used SQL and Excel.")
            cmd = [
                sys.executable,
                "search_jobs.py",
                "--rank-resumes",
                str(job),
                str(folder),
                "--limit",
                "2",
                "--workers",
                "3",
            ]
            bad = subprocess.run(
                cmd, check=False, text=True, capture_output=True, timeout=40
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("resume 2", bad.stderr.lower())
            result = subprocess.run(
                [*cmd, "--skip-invalid"],
                text=True,
                capture_output=True,
                check=True,
                timeout=40,
            )
            self.assertIn("Skipped resume 2", result.stderr)
            self.assertNotIn(".txt", result.stdout + result.stderr)
            rows = json.loads(result.stdout)
            self.assertEqual([r["resume"] for r in rows], [129, 130])
            self.assertEqual([r["coverage"] for r in rows], [100, 100])

            cmd[-1] = "1"
            if find_spec("fastembed"):
                cmd.append("--fastembed")
            named = subprocess.run(
                [*cmd, "--skip-invalid", "--filenames"],
                text=True,
                capture_output=True,
                check=True,
                timeout=40,
            )
            self.assertEqual(
                json.loads(named.stdout),
                [dict(row, filename=f"{i}.txt") for i, row in enumerate(rows, 128)],
            )

    def test_no_credit_for_copied_requirements_or_contact_lines(self) -> None:
        job = Document("Required: SQL.")
        rows = rank_resumes(
            job,
            [
                Document("Requirements:\nSQL"),
                Document("sql@example.org"),
                Document("Used SQL."),
            ],
        )
        self.assertEqual([r.resume for r in rows], [3, 1, 2])
        self.assertEqual([r.score for r in rows[1:]], [0, 0])

    @unittest.skipUnless(
        find_spec("fastembed"), "Requires Python 3.14 and the fastembed extra"
    )
    def test_fastembed_includes_later_windows_and_preserves_order(self) -> None:
        prefix = "yes " * 510
        job = Document(prefix + "SQL " * 120)
        other = Document(prefix + "healthcare " * 120)
        rows = rank_resumes(job, [other, job], fastembed=True)
        self.assertEqual(rows[0].resume, 2)
        self.assertEqual(rows[0].score, 100)
        self.assertLess(rows[1].similarity, 100)

    def test_rank_before_limit_and_keep_private_paths_out_of_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            files = [Path(directory, f"private-{i}.txt") for i in range(3)]
            for path, text in zip(
                files,
                (
                    "Required: SQL. Preferred: Excel.",
                    "No SQL experience. Preferred: Excel.",
                    "Built reports using SQL.",
                ),
            ):
                path.write_text(text)
            result = subprocess.run(
                [
                    sys.executable,
                    "search_jobs.py",
                    "--rank-resumes",
                    *files,
                    "--limit",
                    "1",
                ],
                capture_output=True,
                text=True,
                timeout=40,
                check=True,
            )
            self.assertNotIn("private-", result.stdout + result.stderr)
            (row,) = json.loads(result.stdout)
            self.assertEqual((row["resume"], row["coverage"]), (2, 80))
            self.assertAlmostEqual(
                row["score"], 56 + 0.3 * row["similarity"], delta=0.006
            )

    def test_unscored_uses_similarity_and_ties_keep_input_order(self) -> None:
        doc = Document("Coordinated neighborhood walks.")
        rows = rank_resumes(doc, [doc, doc])
        self.assertEqual([r.resume for r in rows], [1, 2])
        self.assertIsNone(rows[0].coverage)
        self.assertEqual(rows[0].score, 100)
        with self.assertRaises(ValueError):
            rank_resumes(doc, [])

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
