"""Local report behavior with real Reflex session boundaries and synthetic inputs."""

import json
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import reflex as rx
from reflex.istate.manager.memory import StateManagerMemory
from reflex_base.state.token import BaseStateToken

from resume_matcher import InputError
from revisited.presentation import highlight, keywords
from revisited.state import AnalysisState, folder, safe_error


def upload(name, text):
    return rx.UploadFile(file=BytesIO(text.encode()), path=Path("Parent") / name)


def batch():
    return [
        upload("JobDescription/Job 2.txt", "Required: Java"),
        upload("JobDescription/Job 1.txt", "Required: Python and SQL"),
        upload("Resumes/10.txt", "Used Python and SQL."),
        upload("Resumes/2.txt", "Built Java applications."),
    ]


class ReportTests(unittest.TestCase):
    def test_word_boundaries_case_and_markup(self):
        job = "C++ C# .NET Java SQL"
        text = "C++ .Net sql SQL JavaScript <script>"
        common = keywords(job) & keywords(text)
        self.assertEqual(common, {"c++", ".net", "sql"})
        parts = highlight(text, common)
        self.assertEqual("".join(p.text for p in parts), text)
        self.assertEqual(
            [p.text for p in parts if p.matched], ["C++", ".Net", "sql", "SQL"]
        )

    def test_folder_requires_both_groups_and_rejects_invalid_input(self):
        for items in (
            [],
            batch()[:2],
            batch()[2:],
            batch() + [upload("Resumes/broken.pdf", "bad")],
            batch() + [upload("Resumes/too-many.txt", "text")] * 99,
        ):
            with self.assertRaises(InputError):
                folder(items)

    def test_sort_and_uploaded_paths_are_only_labels(self):
        names, _, resumes, docs = folder(
            batch() + [upload("Notes/ignore.txt", "ignored")]
        )
        self.assertEqual(names, ["Job 1.txt", "Job 2.txt"])
        self.assertEqual(resumes, ["2.txt", "10.txt"])
        self.assertEqual(docs[0].body, "Built Java applications.")

    def test_unexpected_error_omits_private_text(self):
        with self.assertLogs("revisited.state", level="ERROR") as recorded:
            event = safe_error(ValueError("sensitive@example.test"))
        self.assertNotIn("sensitive", str(event) + str(recorded.output))


class AppTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.manager = StateManagerMemory()
        self.addAsyncCleanup(self.manager.close)
        self.state = await self.session("test")

    async def session(self, name):
        root = await self.manager.get_state(BaseStateToken(ident=name, cls=rx.State))
        return await root.get_state(AnalysisState)

    async def run_event(self, event):
        async for _ in event:
            self.assertTrue(self.state.busy)
        self.assertFalse(self.state.busy)

    async def test_folder_select_cache_and_clear(self):
        s = self.state
        await self.run_event(s.upload_folder(batch()))
        self.assertFalse(s.error)
        self.assertEqual([r.resume for r in s.rows], [2, 1])
        self.assertEqual(s.detail.overlap, 2)
        self.assertEqual(
            [p.text for p in s.detail.job_text if p.matched], ["Python", "SQL"]
        )
        self.assertNotIn(".txt", json.dumps(s.download))
        s.select_resume(2)
        self.assertIn("behind", s.detail.reason)
        self.assertIn("SQL", s.detail.missing)
        await self.run_event(s.select_job("2"))
        self.assertEqual(s.detail.resume, 1)
        self.assertEqual(s.download["job"], 2)
        with patch("revisited.presentation.Report.build", side_effect=AssertionError):
            await self.run_event(s.select_job("1"))
            s.select_resume(99)
            await self.run_event(s.select_job("../other"))
            self.assertEqual(s.detail.resume, 2)
        peer = await self.session("other")
        self.assertEqual(peer._reports, {})
        self.assertFalse(peer.rows)
        s.clear_all()
        for value in [
            s._jobs,
            s._resumes,
            s._names,
            s._reports,
            s.rows,
            s.download,
            s.detail.job_text,
        ]:
            self.assertFalse(value)

    async def test_denied_skill_is_literal_overlap_only(self):
        s = self.state
        await self.run_event(
            s.compare(
                {"job": "Required: Docker", "resume": "No experience with Docker."}
            )
        )
        self.assertIn("Docker", s.detail.review)
        self.assertEqual(s.detail.overlap, 1)
        self.assertEqual(s.rows[0].coverage, "0.00%")
        self.assertNotIn("Docker", json.dumps(s.download))
        await self.run_event(s.compare({"job": "", "resume": "test"}))
        self.assertTrue(s.error)
        self.assertFalse(s.rows)
        self.assertFalse(s.download)

    async def test_no_skill_fallback_and_rejected_replacement(self):
        s = self.state
        await self.run_event(
            s.compare({"job": "Wood carving", "resume": "Wood carving"})
        )
        row = s.rows[0]
        self.assertEqual(row.weighted, row.similarity)
        self.assertEqual(row.coverage, "—")
        self.assertEqual(row.overlap, 2)
        await self.run_event(s.upload_folder([]))
        self.assertTrue(s.error)
        self.assertFalse(s.rows)
        self.assertFalse(s._reports)
        self.assertFalse(s._resumes)
