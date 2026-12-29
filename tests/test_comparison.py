"""End-to-end comparisons use the same engine as the browser and CLI."""

import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from resume_matcher.comparison import compare
from resume_matcher.matching import manual_criteria
from resume_matcher.parsing.documents import Document, from_file


class ComparisonTests(unittest.TestCase):
    def test_automatic_criteria_and_provenance(self) -> None:
        result = compare(
            from_file(Path("Data/Resumes/barry_allen_fe.pdf")),
            from_file(Path("Data/JobDescription/job_desc_front_end_engineer.pdf")),
            [],
        )
        self.assertEqual(
            result.classic_inputs, {"resume": "archived", "job": "archived"}
        )
        self.assertEqual(result.current.noun_similarity, 87)
        self.assertEqual(result.assessment.score, 83.33)
        self.assertEqual(
            [row.skill for row in result.assessment.items if not row.matched_option],
            ["jQuery"],
        )
        self.assertIn("Experience", [item.topic for item in result.checks])
        self.assertNotIn("Barry", json.dumps(asdict(result)))

    def test_semantic_review_does_not_increase_score(self) -> None:
        text = "Trained classifiers on labeled data with cross-validation.\nNo JavaScript experience."
        result = compare(
            Document(text), Document("Must have: machine learning and JavaScript."), []
        )
        self.assertEqual(result.assessment.score, 0)
        semantic, negative = result.assessment.items
        self.assertEqual(semantic.status, "related")
        self.assertEqual(semantic.resume_line, 1)
        if semantic.similarity is None:
            self.fail("The suggested line must carry a similarity value.")
        self.assertGreater(semantic.similarity, 86)
        self.assertEqual(negative.status, "review")
        self.assertEqual(result.classic_inputs["resume"], "current")

    def test_late_evidence_changes_revisited_only(self) -> None:
        preamble = "customer support " * 275
        resume = Document(preamble + "\nBuilt pipelines in Python.")
        job = Document("Built pipelines in Python.")
        result = compare(resume, job, ["Python"])
        self.assertEqual(result.current.resume_windows, 2)
        self.assertGreater(result.current.full_document, result.full_text)
        self.assertEqual(result.assessment.score, 100)
        self.assertEqual(result.assessment.items[0].resume_line, 2)

    def test_custom_criteria_work_with_short_text(self) -> None:
        result = compare(
            Document("Remediated service faults"),
            Document("Infrastructure engineer"),
            [],
            manual_criteria(["Service faults"], ["Sales"]),
        )
        self.assertEqual(result.assessment.score, 80)
        self.assertEqual(result.assessment.items[0].job_line, None)

    def test_manual_review_can_narrow_an_oversized_job(self) -> None:
        from resume_matcher.skills import ALIASES

        many = ", ".join(dict.fromkeys(ALIASES.values()))
        result = compare(
            Document("Wrote Python scripts."),
            Document("Required: " + many),
            [],
            manual_criteria(["Python"], []),
        )
        self.assertEqual(result.assessment.score, 100)

    def test_cli_takes_plain_text_and_custom_requirements(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            resume, job = (Path(folder, item) for item in ("resume.txt", "job.txt"))
            resume.write_text("test@example.org\nDesigned Python services.")
            job.write_text("Software development. 3 years of experience.")
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "resume_matcher",
                    "compare",
                    str(resume),
                    str(job),
                    "--require",
                    "Python or Go",
                    "--prefer",
                    "JavaScript",
                ],
                text=True,
                capture_output=True,
                check=True,
                timeout=60,
            )
            self.assertEqual(json.loads(proc.stdout)["assessment"]["score"], 80)
            self.assertNotIn("@example.org", proc.stdout + proc.stderr)
