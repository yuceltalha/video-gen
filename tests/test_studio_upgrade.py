from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from PIL import Image

from agency.__main__ import handlers
from agency.config import Config
from agency.db import RuleError, Store, set_setting
from agency.distribution import schedule
from agency.editing import segments
from agency.editorial import add_competitor, decide, remove_competitor
from agency.jobs import run_once
from agency.postiz import queue_draft
from agency.production import add_asset, cut, start_project
from agency.render import ffmpeg, narrate_kokoro
from agency.research import add_evidence, analyze_image, retrieve, youtube_reference
from agency.speech import CHATTERBOX_FILES, narrate_chatterbox
from agency.stock import pexels_candidate, stock_clip
from agency.studio import import_topics, options
from agency.web import create_app
from tests.test_production import setup_project
from tests.test_web import Token


def pcm(seconds=2):
    result = BytesIO()
    with wave.open(result, "wb") as data:
        data.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        data.writeframes(b"\x01\x00" * (24000 * seconds))
    return result.getvalue()


class StudioUpgrade(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.config = Config(self.path)
        self.store = Store(self.config)

    def test_setup_saves_pending_approvals_and_backlog_import_feeds_generation(self):
        client = create_app(self.store).test_client()
        parser = Token()
        parser.feed(client.get("/setup").text)
        self.assertIn("Sesi dinle", client.get("/setup").text)
        self.assertEqual(client.post("/action/setup", data={"page": "setup", "csrf": parser.value}).status_code, 303)
        with self.store.tx() as db:
            self.assertEqual(tuple(db.execute("SELECT kind,status FROM versions ORDER BY kind").fetchall()[0]),
                             ("brand", "pending"))
            self.assertEqual(db.execute("SELECT count(*) FROM decisions").fetchone()[0], 0)
            self.assertEqual(import_topics(db, b'{"videos":[{"topic":"Undersea cable repeaters","priority":9}]}',
                                           "topics.json"), 1)
            self.assertEqual(import_topics(db, b'topic,brief,priority\nSatellite links,,2\n', "topics.csv"), 1)
            account = add_competitor(db, "Other", "editorial", "https://example.org", "Research")
            decide(db, account, "approve", "Editor", "Approved test source")
            add_evidence(db, account, "https://example.org/cables", "Example", "fixture",
                         "Undersea cable repeaters regenerate optical signals.", "", "")
        project = setup_project(self.store)
        scenes = [
            {"title": "Signals fade", "script": "Light pulses weaken as they travel through long submarine cables.",
             "claims": [{"claim": "Pulses weaken", "url": "https://invalid.example",
                         "excerpt": "Unverified"}], "visual_query": "undersea cable"},
            {"title": "On the seafloor", "script": "Repeaters keep the signal going along the cable.",
             "claims": [{"claim": "Undersea cable repeaters regenerate optical signals.",
                         "url": "https://example.org/cables",
                         "excerpt": "Undersea cable repeaters regenerate optical signals."}]},
        ]
        with patch("agency.providers.generate", return_value=({"scenes": scenes}, {"provider": "ollama"})) as model:
            run_once(self.store, handlers())
            prompt = model.call_args.args[2]
            self.assertIn("Undersea cable repeaters", prompt)
            self.assertIn("https://example.org/cables", prompt)
        with self.store.tx() as db:
            current = cut(db, project)
            self.assertIsNone(current["scenes"][0]["claims"][0]["url"])
            self.assertEqual(current["scenes"][1]["claims"][0]["url"], "https://example.org/cables")
            self.assertEqual(db.execute("SELECT status FROM topic_backlog WHERE priority=9").fetchone()[0], "selected")
            self.assertEqual(project, start_project(db, self.config))
            self.assertEqual(db.execute("SELECT status FROM topic_backlog WHERE priority=2").fetchone()[0], "ready")

    def test_existing_approval_and_database_survive_schema_upgrade(self):
        folder = self.path / "legacy"
        folder.mkdir()
        legacy = folder / "agency.sqlite3"
        bootstrap = Path(__file__).resolve().parents[1] / "agency"
        with closing(sqlite3.connect(legacy)) as db, db:
            db.row_factory = sqlite3.Row
            for schema in sorted(bootstrap.glob("*.sql")):
                if schema.name != "studio.sql":
                    db.executescript(schema.read_text(encoding="utf-8"))
            account = add_competitor(db, "Other", "old", "https://example.org", "Fixture")
            decide(db, account, "approve", "Legacy editor", "Historical decision")
            expected = [tuple(row) for row in db.execute("SELECT * FROM decisions")]
        updated = Store(Config(folder))
        with updated.connection() as db:
            self.assertEqual([tuple(row) for row in db.execute("SELECT * FROM decisions")], expected)
            self.assertEqual(db.execute("SELECT status FROM versions").fetchone()[0], "approved")
            self.assertEqual(db.execute("SELECT count(*) FROM topic_backlog").fetchone()[0], 0)

    def test_reference_harvesting_checks_owner_and_retrieval_checks_approval(self):
        with self.store.tx() as db:
            competitor = add_competitor(db, "YouTube", "channel", "https://youtube.com/@channel", "Review")
            decide(db, competitor, "approve", "Editor", "Fixture")
            account_row = {"id": competitor, "kind": "competitor", "status": "approved",
                           "data": {"platform": "YouTube", "handle": "channel"}}
            video = {"channelId": "UC1", "title": "Submarine cables", "channelTitle": "Channel"}
            with patch.dict("os.environ", {"AGENCY_YOUTUBE_RESEARCH_KEY": "test"}), patch(
                "agency.research.request_json", side_effect=[{"items": [{"id": "UC1"}]}, {"items": [{"snippet": video}]}]
            ) as api:
                values = youtube_reference(account_row, "https://www.youtube.com/shorts/abc12345678")
                self.assertIn("forHandle=channel", api.call_args_list[0].args[0])
            frame = BytesIO()
            Image.new("RGB", (8, 16), (255, 0, 0)).save(frame, "PNG")
            with patch.dict("os.environ", {"AGENCY_VISION_MODEL": ""}):
                visual = analyze_image(frame.getvalue())
            self.assertIn("portrait", visual)
            add_evidence(db, competitor, **values, transcript="Wavelengths", visual=visual)
            self.assertEqual(len(retrieve(db, "cables wavelengths")), 1)
            remove_competitor(db, competitor)
            self.assertEqual(retrieve(db, "cables"), [])

    def test_kokoro_stream_header_and_word_alignment(self):
        audio = pcm()
        marker = audio.index(b"data") + 4
        unknown = audio[:marker] + b"\xff" * 4 + audio[marker + 4:]
        with patch("agency.render.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = unknown
            output = self.path / "test.wav"
            narrate_kokoro("An example sentence here.", "kokoro:am_adam", output, 1.1)
            with wave.open(str(output)) as wav:
                self.assertEqual(wav.getnframes(), 48000)
            self.assertIn(b'"speed": 1.1', opener.return_value.open.call_args.args[0].data)
        cues = segments("one two three four five six", 3, {"caption": "dynamic"},
                        [(word, stamp) for word, stamp in zip("one two three four five six".split(),
                                                            [0, .3, .5, .8, 1, 1.7])])
        self.assertEqual(cues[1], (1.7, 3, "six"))

    def test_stock_selection_rejects_off_domain_and_keeps_credit(self):
        renditions = [
            {"width": 720, "height": 1280, "file_type": "video/mp4", "link": "https://untrusted.test/a.mp4"},
            {"width": 720, "height": 1280, "file_type": "video/mp4", "link": "https://videos.pexels.com/clip.mp4"},
        ]
        link, provenance = pexels_candidate([{
            "id": 12, "duration": 8, "url": "https://www.pexels.com/video/example/",
            "user": {"name": "Example creator"}, "video_files": renditions,
        }], 5)
        self.assertEqual(link, "https://videos.pexels.com/clip.mp4")
        self.assertEqual(provenance["creator"], "Example creator")
        self.assertIn("Pexels License", provenance["license"])
        response = {"videos": [{"id": 12, "duration": 8, "url": provenance["source"],
                                "user": {"name": provenance["creator"]}, "video_files": renditions}]}
        with patch.dict("os.environ", {"AGENCY_PEXELS_KEY": "fixture"}), patch(
            "agency.stock.request_json", return_value=response
        ), patch("agency.stock.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = b"\x00\x00\x00\x18ftypisom"
            path, provenance = stock_clip("cable", 5, self.path / "stock.mp4")
            self.assertTrue(path.exists())
            self.assertEqual(len(provenance["sha256"]), 64)

    def test_chatterbox_bridge_uses_local_weights_and_adjusts_tempo(self):
        import sys

        for name in CHATTERBOX_FILES:
            (self.path / name).write_bytes(b"fixture")

        def render_fixture(cmd, **kwargs):
            self.assertEqual(kwargs["env"]["HF_HUB_OFFLINE"], "1")
            self.assertEqual(json.loads(kwargs["input"])["weights"], str(self.path))
            Path(cmd[-1]).write_bytes(pcm())

        with patch.dict("os.environ", {"AGENCY_CHATTERBOX_PYTHON": sys.executable,
                                       "AGENCY_CHATTERBOX_WEIGHTS": str(self.path)}), patch(
            "agency.speech.subprocess.run", side_effect=render_fixture
        ), patch("agency.render.ffmpeg") as ffmpeg_call:
            self.assertEqual(narrate_chatterbox("A local fixture.", self.path / "voice.wav", 1.12),
                             "chatterbox:default")
        self.assertIn("atempo=1.12", ffmpeg_call.call_args.args)

    def test_editing_music_motion_and_approved_postiz_draft(self):
        store = Store(Config(self.path, provider="local", demonstration=True))
        music_id = add_asset(store, "music", pcm(), "Fixture soundtrack", "Original test audio")
        clip = self.path / "fixture.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=360x640:r=15:d=1", "-c:v", "libx264", clip)
        asset = add_asset(store, "visual", clip.read_bytes(), "Fixture B-roll", "Original test video")
        with store.tx() as db:
            set_setting(db, "production_preset", "explainer")
            set_setting(db, "music_id", music_id)
        project = setup_project(store)
        run_once(store, handlers())
        from agency.production import revise_scene
        with store.tx() as db:
            facts = revise_scene(db, project, 1, 1, {"visual_id": asset}, "Include relevant B-roll")
            decide(db, facts, "approve", "Editor", "Verified all claims and scene assets")
        run_once(store, handlers())
        env = {"AGENCY_POSTIZ_ALLOW_DRAFT": "yes", "AGENCY_POSTIZ_KEY": "fixture",
               "AGENCY_POSTIZ_YOUTUBE_ID": "channel"}
        with patch.dict("os.environ", env):
            with store.tx() as db:
                render = db.execute("SELECT status,error FROM jobs WHERE kind='render'").fetchone()
                self.assertEqual(render["status"], "completed", render["error"])
                video = db.execute("SELECT id FROM versions WHERE kind='video'").fetchone()[0]
                with self.assertRaises(RuleError):
                    schedule(db, store.config, video, "youtube")
                decide(db, video, "approve", "Editor", "Reviewed full playback", config=store.config)
                publication = schedule(db, store.config, video, "youtube")
                job = queue_draft(db, store.config, publication)
                self.assertEqual(job, queue_draft(db, store.config, publication))
            with patch("agency.postiz.upload", return_value={"id": "asset", "path": "/sample.mp4"}), patch(
                    "agency.postiz.request_json", return_value=[{"postId": "draft-17"}]) as post:
                run_once(store, handlers())
                body = post.call_args.kwargs["payload"]
                self.assertEqual(body["type"], "draft")
                self.assertEqual(body["posts"][0]["value"][0]["image"][0]["id"], "asset")
            with store.connection() as db:
                self.assertEqual(db.execute("SELECT external_id FROM postiz_drafts").fetchone()[0], "draft-17")
                self.assertEqual(options(db, project)["music_id"], music_id)
