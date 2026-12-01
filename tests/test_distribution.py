from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import URLError
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from agency.__main__ import handlers
from agency.config import Config
from agency.db import RuleError, Store, decode, set_setting
from agency.distribution import (approval_package, comment_proposal, confirm_published, publication,
                                 record_metrics, schedule, weekly_report)
from agency.editorial import by_id, decide
from agency.jobs import run_once
from agency.production import cut, revise_scene
from agency.web import create_app
from tests.test_production import setup_project


class Distribution(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Config(Path(folder.name), provider="local", demonstration=True))
        self.registry = handlers()
        self.project = setup_project(self.store)
        run_once(self.store, self.registry)
        with self.store.tx() as db:
            decide(db, cut(db, self.project)["facts_id"], "approve", "Editor", "Reviewed the script")
        run_once(self.store, self.registry)
        with self.store.connection() as db:
            self.video = db.execute("SELECT id FROM versions WHERE kind='video'").fetchone()[0]

    def approve(self, db):
        decide(db, self.video, "approve", "Editor", "Watched the full short", config=self.store.config)

    def test_packages_dry_run_and_revision(self):
        with self.store.tx() as db:
            with self.assertRaises(RuleError):
                schedule(db, self.store.config, self.video, "tiktok")
            self.approve(db)
            ids = {p: schedule(db, self.store.config, self.video, p) for p in ("youtube", "instagram", "tiktok")}
            self.assertEqual(ids["tiktok"], schedule(db, self.store.config, self.video, "tiktok"))
            for publication_id in ids.values():
                with ZipFile(approval_package(db, self.store.config, publication_id)) as package:
                    self.assertEqual(set(package.namelist()), {"video.mp4", "captions.srt", "publication.json"})
                    self.assertIn("narration", str(decode(package.read("publication.json"))["metadata"]))
            db.execute("UPDATE jobs SET available=0 WHERE kind='publication'")
        client = create_app(self.store).test_client()
        with client.get(f"/video/{self.video}/video", headers={"Range": "bytes=0-511"}) as response:
            self.assertEqual(response.status_code, 206)
            self.assertEqual(len(response.data), 512)
        archive_endpoint = f"/publication/{ids['tiktok']}/download"
        with client.get(archive_endpoint) as response:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "application/zip")
        with patch("agency.channels.youtube_private_upload") as api:
            for _ in ids:
                run_once(self.store, self.registry)
            api.assert_not_called()
        with self.store.tx() as db:
            self.assertEqual(publication(db, ids["tiktok"])["status"], "simulated")
            revise_scene(db, self.project, 1, 1, {"caption": "Edit"}, "Fewer words")
            self.assertEqual(publication(db, ids["tiktok"])["status"], "stale")
            with self.assertRaises(RuleError):
                approval_package(db, self.store.config, ids["tiktok"])
        self.assertEqual(client.get(archive_endpoint).status_code, 409)

    def test_reports_keep_missing_values_and_comment_gate(self):
        with self.store.tx() as db:
            self.approve(db)
            pub = schedule(db, self.store.config, self.video, "youtube")
            with self.assertRaises(RuleError):
                comment_proposal(db, pub, "c1", "What lamp is that?")
            with self.assertRaises(RuleError):
                schedule(db, self.store.config, self.video, "youtube", live=True)
            now = datetime.now(ZoneInfo(self.store.config.timezone))
            confirm_published(db, self.store.config, pub, "AbCdEFghijk", now.isoformat())
            snapshot = record_metrics(db, pub, now.date().isoformat(), "Studio export", {"views": 63})
            self.assertIsNone(snapshot["reach"])
            report = by_id(db, weekly_report(db, self.store.config))
            self.assertEqual(report["status"], "pending")
            self.assertEqual(report["data"]["groups"][0]["metrics"]["reach"]["missing"], 1)
            reply = by_id(db, comment_proposal(db, pub, "c1", "What lamp is that?"))
            self.assertEqual(reply["status"], "pending")

    def test_uncertain_upload_blocks_republication_until_reconciliation(self):
        environment = {"AGENCY_ALLOW_YOUTUBE_UPLOAD": "yes", "AGENCY_YOUTUBE_UPLOAD_TOKEN": "test"}
        with patch.dict("os.environ", environment):
            with self.store.tx() as db:
                self.approve(db)
                pub = schedule(db, self.store.config, self.video, "youtube", live=True)
                db.execute("UPDATE jobs SET available=0 WHERE kind='publication'")
            with patch("agency.channels.youtube_private_upload", side_effect=URLError("lost")) as api:
                run_once(self.store, self.registry)
                self.assertFalse(run_once(self.store, self.registry))
                self.assertEqual(api.call_count, 1)
            with self.store.tx() as db:
                self.assertEqual(publication(db, pub)["status"], "uncertain")
                with self.assertRaises(RuleError):
                    revise_scene(db, self.project, 1, 1, {"caption": "Update"}, "Clarify")
