"""Session boundaries and evidence rendering for the local Reflex interface."""

import json
import unittest
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path

import reflex as rx
from reflex.istate.manager.memory import StateManagerMemory
from reflex_base.state.token import BaseStateToken

from revisited.state import AnalysisState, read_upload


class AppTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        manager = StateManagerMemory()
        self.manager = manager
        self.addAsyncCleanup(manager.close)
        token = BaseStateToken(ident="test", cls=rx.State)
        root = await manager.get_state(token)
        self.state = await root.get_state(AnalysisState)

    async def run_comparison(self) -> None:
        async for _ in self.state.analyze():
            self.assertTrue(self.state.busy)
        self.assertFalse(self.state.busy)

    async def test_default_comparison_and_edit_invalidates_the_result(self) -> None:
        await self.run_comparison()
        self.assertFalse(self.state.error)
        self.assertEqual(self.state.view.classic, "85.84")
        self.assertEqual(self.state.view.score, "83.33")
        self.assertEqual(len(self.state.view.rows), 6)
        self.assertIn("JavaScript", self.state.required)
        self.state.change_mode("resume", "paste")
        self.assertFalse(self.state.ready)
        self.assertEqual(self.state.download, {})
        await self.run_comparison()
        self.assertIn("resume", self.state.error)
        self.assertFalse(self.state.ready)

    async def test_session_clear_and_no_document_content_in_download(self) -> None:
        self.state.clear_all()
        self.state.edit_text("resume", "test@example.com\nDesigned circuits in KiCad.")
        self.state.edit_text("job", "Electrical engineering role")
        self.state.toggle_custom()
        self.state.edit_criteria("required", "KiCad")
        await self.run_comparison()
        download = json.dumps(self.state.download)
        self.assertEqual(json.loads(download)["assessment"]["score"], 100)
        self.assertNotIn("@example", download)
        self.assertIn("KiCad", self.state.view.rows[0].resume_excerpt)
        self.state.clear_all()
        self.assertFalse(self.state.ready)
        self.assertEqual(self.state.resume_text + self.state.job_text, "")
        self.assertEqual(self.state.download, {})
        self.assertEqual(self.state.view.rows, [])

    async def test_session_isolation(self) -> None:
        self.state.clear_all()
        self.state.edit_text("resume", "confidential@example.test")
        self.state.edit_text("job", "Required: Python")
        await self.run_comparison()
        self.assertIn("confidential", self.state.view.resume)
        other = await self.manager.get_state(
            BaseStateToken(ident="other", cls=rx.State)
        )
        peer = await other.get_state(AnalysisState)
        self.assertEqual(peer.resume_text, "")
        self.assertEqual(peer.download, {})
        self.assertFalse(peer.ready)
        self.assertEqual(peer.view.resume, "")

    async def test_uploads_do_not_use_client_paths(self) -> None:
        upload = rx.UploadFile(
            file=BytesIO(b"Python, C++"), path=Path("../../example.txt")
        )
        self.assertEqual((await read_upload([upload])).text, "Python, C++")
        with self.assertRaises(ValueError):
            await read_upload([])
        with self.assertRaises(ValueError):
            await read_upload([upload, upload])

    async def test_denial_is_reviewable_but_does_not_count_as_a_match(self) -> None:
        self.state.clear_all()
        self.state.edit_text("resume", "No experience with Kubernetes.")
        self.state.edit_text("job", "Required: Kubernetes")
        await self.run_comparison()
        self.assertEqual(self.state.view.score, "0.00")
        self.assertEqual(self.state.view.rows[0].status, "review")
        self.assertEqual(self.state.view.count, "0 of 1 skill found")
        self.assertIsNone(
            json.loads(json.dumps(self.state.download))["assessment"]["items"][0][
                "matched_option"
            ]
        )

    async def test_rejected_replacement_clears_previous_upload(self) -> None:
        self.state.change_mode("resume", "upload")
        first = rx.UploadFile(
            file=BytesIO(b"Experience with CSS"), path=Path("valid.txt")
        )
        async for _ in self.state.upload_resume([first]):
            self.assertTrue(self.state.busy)
        await self.run_comparison()
        self.assertTrue(self.state.ready)
        invalid = rx.UploadFile(file=BytesIO(b"invalid"), path=Path("bad.pdf"))
        async for _ in self.state.upload_resume([invalid]):
            self.assertTrue(self.state.busy)
        self.assertFalse(self.state.ready)
        self.assertTrue(self.state.error)
        self.assertEqual(self.state.resume_name, "")
        await self.run_comparison()
        self.assertIn("Provide the resume", self.state.error)

    async def test_client_rejected_file_drops_old_result(self) -> None:
        self.state.change_mode("job", "upload")
        file = rx.UploadFile(file=BytesIO(b"Required: CSS"), path=Path("job.txt"))
        async for _ in self.state.upload_job([file]):
            self.assertTrue(self.state.busy)
        await self.run_comparison()
        self.assertTrue(self.state.ready)
        self.state.reject_upload("job")
        self.assertFalse(self.state.ready)
        self.assertEqual(self.state.job_name, "")
        self.assertEqual(self.state.required, "")
        self.assertIn("5 MiB", self.state.error)

    def test_unexpected_error_omits_private_text(self) -> None:
        from revisited.state import safe_error

        with self.assertLogs("revisited.state", level="ERROR") as recorded:
            event = safe_error(ValueError("sensitive@example.test"))
        self.assertNotIn("sensitive", str(event))
        self.assertNotIn("sensitive", str(recorded.output))

    @unittest.skipUnless(find_spec("qdrant_client"), "Requires search extra")
    async def test_batch_ranks_with_custom_skills_and_clears_private_data(self) -> None:
        self.state.clear_all()
        self.state.change_mode("resume", "upload")
        self.state.edit_text("job", "Required: SQL")
        self.state.toggle_custom()
        self.state.edit_criteria("required", "Python")
        files = [
            rx.UploadFile(file=BytesIO(text), path=Path(f"private-{i}.txt"))
            for i, text in enumerate([b"Used SQL.", b"Used Python."])
        ]
        async for _ in self.state.upload_resume(files):
            pass
        await self.run_comparison()
        self.assertEqual([row.resume for row in self.state.ranking], [2, 1])
        self.assertNotIn("private", json.dumps(self.state.download))
        self.state.edit_text("job", "Required: Java")
        self.assertFalse(self.state.ranking)
        self.assertFalse(self.state.download)
        self.state.clear_all()
        self.assertFalse(self.state.resume_names)
        self.assertFalse(self.state._resumes)

    async def test_batch_rejects_partial_or_oversize_uploads(self) -> None:
        self.state.change_mode("resume", "upload")
        good = rx.UploadFile(file=BytesIO(b"Python"), path=Path("a.txt"))
        bad = rx.UploadFile(file=BytesIO(b"bad"), path=Path("b.pdf"))
        for files in ([good, bad], [good] * 11):
            async for _ in self.state.upload_resume(files):
                pass
            self.assertTrue(self.state.error)
            self.assertFalse(self.state._resumes)
            self.assertFalse(self.state.resume_names)

    async def test_bad_sample_key_cannot_read_local_files(self) -> None:
        self.state.select_sample("resume", "../pyproject.toml")
        self.assertTrue(self.state.error)
        self.assertFalse(self.state.ready)
