from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from agency.__main__ import handlers
from agency.backlog import export_bundle, import_bundle, latest, save_record, validate_bundle
from agency.config import Config
from agency.db import RuleError, Store, set_setting
from agency.distribution import confirm_published, publication, record_metrics, schedule, tick
from agency.editorial import brand_proposal, by_id, decide, niche_recommendation, strategy_recommendation
from agency.jobs import run_once
from agency.production import add_asset, assert_video, cut, start_project
from agency.web import create_app
from tests.test_web import Token
from PIL import Image


SEED = Path(__file__).resolve().parents[1] / "hidden_technology_video_backlog.json"


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


class Backlog(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Config(Path(folder.name)))
        self.raw = SEED.read_bytes()
        self.document = validate_bundle(self.raw)

    def approve_editorial(self, voice="kokoro:am_adam"):
        with self.store.tx() as db:
            for version in (niche_recommendation(db, "Infrastructure"),
                            brand_proposal(db, "Studio", "Curious", voice, "Use original narration.")):
                if by_id(db, version)["status"] == "pending":
                    decide(db, version, "approve", "Fixture editor", "Reviewed in isolated test")
            strategy = strategy_recommendation(db)
            decide(db, strategy, "approve", "Fixture editor", "Reviewed in isolated test")

    def test_validate_import_and_version_round_trip(self):
        self.assertEqual(len(self.document["videos"]), 15)
        bad = deepcopy(self.document)
        bad["videos"][0]["production"]["fps"] = 60
        with self.assertRaises(RuleError), self.store.tx() as db:
            import_bundle(db, json_bytes(bad))
        with self.assertRaisesRegex(RuleError, "Yinelenen"):
            validate_bundle(self.raw.replace(b'"schema_version": "1.0",',
                                            b'"schema_version": "1.0", "schema_version": "1.0",', 1))
        with self.store.tx() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM backlog_records").fetchone()[0], 0)
            self.assertEqual(import_bundle(db, self.raw), 15)
            self.assertEqual(import_bundle(db, self.raw), 0)
            record = deepcopy(self.document["videos"][0])
            record["topic"] = "How Internet Cables Cross Oceans"
            self.assertTrue(save_record(db, record))
            self.assertEqual(import_bundle(db, self.raw), 0)
            snapshot = export_bundle(db)
            self.assertEqual(snapshot["videos"][0]["topic"], record["topic"])
            self.assertEqual(len(snapshot["sqlite"]["records"][0]["revisions"]), 2)
            self.assertEqual(import_bundle(db, json_bytes(snapshot)), 0)
            self.assertEqual(db.execute("SELECT count(*) FROM decisions").fetchone()[0], 0)
        restored = Store(Config(self.store.config.data / "restore"))
        with restored.tx() as db:
            self.assertEqual(import_bundle(db, json_bytes(snapshot)), 15)
            self.assertEqual(latest(db, 1)["number"], 2)
            self.assertEqual(db.execute("SELECT count(*) FROM decisions").fetchone()[0], 0)

    def test_historical_assertions_and_asset_paths_have_no_operational_authority(self):
        document = deepcopy(self.document)
        record = document["videos"][0]
        document["defaults"]["auto_publish"] = True
        record["fact_check_status"] = "approved"
        record["final_video_approval"] = "approved"
        record["publication"]["status"] = "published"
        record["production"]["video_path"] = "../../elsewhere.mp4"
        record["metrics"] = {"views": 500}
        record["costs"] = [{"actual": 100}]
        with self.store.tx() as db:
            import_bundle(db, json_bytes(document))
        with self.assertRaises(RuleError), self.store.tx() as db:
            start_project(db, self.store.config)
        self.approve_editorial("en-us")
        with self.store.tx() as db:
            set_setting(db, "daily_production", True)
        tick(self.store)
        tick(self.store)
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM projects").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE name='production.blocked'").fetchone()[0], 1)
        with self.assertRaisesRegex(RuleError, "anlatıcı"), self.store.tx() as db:
            start_project(db, self.store.config)
        self.approve_editorial()
        with self.store.tx() as db:
            project = start_project(db, self.store.config)
            self.assertEqual(start_project(db, self.store.config), project)
            self.assertEqual(by_id(db, cut(db, project)["facts_id"])["status"], "pending")
            for table in ("jobs", "expenses", "publications", "metrics"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
            self.assertEqual(latest(db, 1)["data"]["metrics"], {"views": 500})

    def test_web_import_prefills_forms_and_exports(self):
        client = create_app(self.store).test_client()
        page = client.get("/topics")
        parser = Token()
        parser.feed(page.text)
        response = client.post("/action/topic_import", data={
            "page": "topics", "csrf": parser.value, "file": (BytesIO(self.raw), SEED.name),
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("15 konu içe aktarıldı", response.text)
        self.assertIn("World map showing two connected continents", client.get("/topics?edit=1").text)
        setup = client.get("/setup").text
        self.assertIn("kokoro:am_adam", setup)
        self.assertIn("English-speaking curious beginners and technology enthusiasts", setup)
        download = client.get("/backlog.json")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(len(download.json["videos"]), 15)
        self.assertEqual(download.headers["Cache-Control"], "no-store")
        self.assertNotIn("sqlite", client.get("/backlog.json?format=source").json)
        draft = self.document["videos"][0]
        form = {"page": "topics", "csrf": parser.value, "topic_id": 1, "source_revision": 1,
                "priority": 0, "speed": "1", "preset": "explainer", "resolution": "1080",
                "publication_caption": draft["publication"]["caption"],
                **{field: draft[field] for field in ("topic", "hook", "category", "target_duration_seconds")},
                **{field: draft["production"][field] for field in ("voice", "visual_style")}}
        for i, scene in enumerate(draft["scenes"], 1):
            form.update({f"scene_{i}_{field}": scene[field] for field in
                         ("title", "script", "caption", "asset_search_terms")})
        self.assertEqual(client.post("/action/edit_imported", data=form).status_code, 303)
        with self.store.connection() as db:
            self.assertEqual(latest(db, 1)["number"], 1)
        form["priority"] = 9
        self.assertEqual(client.post("/action/edit_imported", data=form).status_code, 303)
        with self.store.connection() as db:
            self.assertEqual(latest(db, 1)["number"], 2)

    def test_asset_mapping_requires_matching_local_bytes_and_provenance(self):
        png = BytesIO()
        Image.new("RGB", (8, 8), "navy").save(png, format="PNG")
        contents = png.getvalue()
        doc = deepcopy(self.document)
        doc["videos"][0]["scenes"][0]["visual_id"] = "cable-diagram"
        doc["assets"] = [{"id": "cable-diagram", "kind": "visual", "sha256": sha256(contents).hexdigest(),
                          "source": "Studio diagram", "license": "Original artwork"}]
        with self.store.tx() as db:
            import_bundle(db, json_bytes(doc))
        self.approve_editorial()
        add_asset(self.store, "visual", contents, "Different source", "Original artwork")
        with self.assertRaisesRegex(RuleError, "kaynak"), self.store.tx() as db:
            start_project(db, self.store.config)
        asset = add_asset(self.store, "visual", contents, "Studio diagram", "Original artwork")
        with self.store.tx() as db:
            project = start_project(db, self.store.config)
            self.assertEqual(cut(db, project)["scenes"][0]["visual_id"], asset)
            snapshot = export_bundle(db)
            self.assertEqual([entry["id"] for entry in snapshot["sqlite"]["assets"]], [asset])

    @unittest.skipUnless(os.environ.get("AGENCY_TEST_KOKORO") == "yes", "Requires local Kokoro on port 8880")
    def test_kokoro_import_to_render_approval_and_export(self):
        with self.store.tx() as db:
            import_bundle(db, self.raw)
        self.approve_editorial()
        with self.store.tx() as db:
            project = start_project(db, self.store.config, topic_id=1)
            current = cut(db, project)
            expected_script = self.document["videos"][0]["scenes"][0]["script"]
            self.assertEqual(current["scenes"][0]["script"], expected_script)
            self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)
            decide(db, current["facts_id"], "approve", "Fixture editor", "Reviewed all claims for this isolated test")
        self.assertTrue(run_once(self.store, handlers()))
        with self.store.tx() as db:
            result = db.execute("SELECT status,error FROM jobs WHERE kind='render'").fetchone()
            self.assertEqual(result["status"], "completed", result["error"])
            video_id = db.execute("SELECT id FROM versions WHERE kind='video'").fetchone()[0]
            video, path = assert_video(db, self.store.config, video_id, approved=False)
            self.assertTrue(path.is_file())
            self.assertEqual(video["data"]["dimensions"], [1080, 1920])
            self.assertEqual(video["data"]["target_duration_seconds"], 40)
            self.assertEqual(video["data"]["sources"][0]["audio"]["source"], "kokoro:am_adam")
            with self.assertRaises(RuleError):
                schedule(db, self.store.config, video_id, "youtube")
            decide(db, video_id, "approve", "Fixture editor", "Reviewed local fixture", config=self.store.config)
            package_id = schedule(db, self.store.config, video_id, "youtube")
            caption = publication(db, package_id)["package"]["metadata"]["snippet"]["description"]
            self.assertIn(self.document["videos"][0]["publication"]["caption"], caption)
            stamp = datetime.now(timezone.utc)
            confirm_published(db, self.store.config, package_id, "fixture1234", stamp.isoformat())
            record_metrics(db, package_id, stamp.date().isoformat(), "Isolated fixture", {"views": 47})
            project_export = export_bundle(db)["sqlite"]["records"][0]["projects"][0]
            self.assertEqual(project_export["cuts"][0]["scenes"][0]["script"], expected_script)
            self.assertTrue(project_export["costs"])
            self.assertIn("approved", {item["status"] for item in project_export["approvals"]})
            self.assertEqual(project_export["publications"][0]["metrics"][0]["data"]["views"], 47)
