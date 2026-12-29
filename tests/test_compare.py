"""Compare algorithms on synthetic text and one bundled PDF pair."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from resume_matcher.metrics import keyword_coverage, skill_evidence, tfidf_similarity

ROOT = Path(__file__).resolve().parents[1]


class ComparisonTests(unittest.TestCase):
    def test_coverage_counts_distinct_job_terms(self) -> None:
        self.assertEqual(
            keyword_coverage(["PYTHON", "Go"], ["Python", "python", "SQL"]), 50
        )
        self.assertEqual(keyword_coverage([], ["Python"]), 0)
        with self.assertRaises(ValueError):
            keyword_coverage(["Python"], [])

    def test_tfidf_preserves_skill_punctuation(self) -> None:
        self.assertEqual(tfidf_similarity("C++", "C#"), 0)
        self.assertEqual(tfidf_similarity("C# C++", "c++ c#"), 100)
        with self.assertRaises(ValueError):
            tfidf_similarity("...", "Python")

    def test_skill_returns_best_original_line(self) -> None:
        evidence = skill_evidence(
            "Customer service\n\nPython programming", ["Python programming"]
        )
        self.assertEqual(evidence[0]["line"], 3)
        self.assertAlmostEqual(evidence[0]["similarity"], 100, delta=0.1)

    def test_blank_skill_and_missing_text(self) -> None:
        self.assertEqual(skill_evidence("Python", []), [])
        with self.assertRaises(ValueError):
            skill_evidence("Python", ["  "])
        with self.assertRaises(ValueError):
            skill_evidence("\n", ["Python"])

    def test_command_matches_sample_baseline(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "resume_matcher",
                "compare",
                "Data/Resumes/barry_allen_fe.pdf",
                "Data/JobDescription/job_desc_front_end_engineer.pdf",
                "--skill",
                "responsive design",
            ],
            check=True,
            capture_output=True,
            text=True,
            cwd=ROOT,
            timeout=120,
        )
        scores = json.loads(proc.stdout)
        self.assertEqual(scores["classic"], 85.84)
        self.assertEqual(scores["skills"][0]["skill"], "responsive design")
        self.assertEqual(scores["keyword_coverage"], 26.0)
        self.assertEqual(scores["tf_idf"], 40.46)
        self.assertAlmostEqual(scores["full_text"], 85.57, delta=0.02)
        self.assertNotIn("Barry Allen", proc.stdout)
