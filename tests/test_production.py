import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from agency.config import Config
from agency.db import RuleError, Store
from agency.editorial import brand_proposal, by_id, decide, niche_recommendation, strategy_recommendation
from agency.jobs import run_once
from agency.production import assert_video, cut, revise_scene, script_job, start_project, queue_render
from agency.render import render_job


def setup_project(store):
    with store.tx() as db:
        for version_id in [niche_recommendation(db, "Desk lighting"),
                           brand_proposal(db, "Agency Studio", "Curious", "en-us", "Use original footage")]:
            decide(db, version_id, "approve", "Studio editor", "Reviewed")
        strategy = strategy_recommendation(db)
        decide(db, strategy, "approve", "Studio editor", "Reviewed")
        return start_project(db, store.config)


class Production(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Config(Path(folder.name), provider="local", demonstration=True))

    def test_revision_reopens_facts_and_preserves_history(self):
        project_id = setup_project(self.store)
        self.assertTrue(run_once(self.store, {"script": script_job}))
        with self.store.tx() as db:
            initial = cut(db, project_id)
            with self.assertRaises(RuleError):
                queue_render(db, project_id)
            decide(db, initial["facts_id"], "approve", "Editor", "Reviewed")
            second = revise_scene(db, project_id, 1, 2, {"caption": "Change one thing"}, "Shorter captions")
            self.assertEqual(by_id(db, initial["facts_id"])["status"], "superseded")
            self.assertEqual(cut(db, project_id, 1), initial)
            with self.assertRaises(RuleError):
                decide(db, second, "approve", "Editor", "ok")
            with self.assertRaises(RuleError):
                revise_scene(db, project_id, 1, 1, {"script": "Stale edit"}, "Update")

    @unittest.skipUnless(os.name == "nt" or shutil.which("espeak-ng"), "Local narration engine is required")
    def test_real_render_and_stale_approval(self):
        project_id = setup_project(self.store)
        run_once(self.store, {"script": script_job})
        with self.store.tx() as db:
            decide(db, cut(db, project_id)["facts_id"], "approve", "Editor", "Reviewed the demonstration")
            render_id = queue_render(db, project_id)
        self.assertTrue(run_once(self.store, {"render": render_job}))
        with self.store.tx() as db:
            job = db.execute("SELECT * FROM jobs WHERE id=?", (render_id,)).fetchone()
            self.assertEqual(job["status"], "completed", job["error"])
            video = db.execute("SELECT id FROM versions WHERE kind='video'").fetchone()["id"]
            row, output = assert_video(db, self.store.config, video, approved=False)
            self.assertGreater(output.stat().st_size, 10_000)
            self.assertIn(row["data"]["encoder"], {"h264_nvenc", "libx264"})
            decide(db, video, "approve", "Editor", "Reviewed visual and subtitles", config=self.store.config)
            assert_video(db, self.store.config, video, approved=True)
            revise_scene(db, project_id, 1, 1, {"caption": "Try one light"}, "Shorter captions")
            with self.assertRaises(RuleError):
                assert_video(db, self.store.config, video, approved=True)
