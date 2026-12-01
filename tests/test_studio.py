from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from agency.engine import kokoro_timestamps
from agency.store import DEFAULTS, Store, StudioError, enqueue, import_topics, rows, save_topic, topic
from agency.studio_web import NAV, create_app
from agency.worker import run_once


def csrf(client):
    with client.session_transaction() as state:
        return state["csrf"]


class Studio(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.store = Store(Path(scratch.name))
        self.app = create_app(self.store)
        self.app.testing = True
        self.client = self.app.test_client()
        self.detector = patch("agency.studio_web.detect", return_value={
            "engine": True, "ollama": True, "kokoro": True, "gpu": False, "chatterbox": False,
            "voxcpm": False, "models": ["qwen2.5:7b"], "voices": {"kokoro": ["am_adam"]}})
        self.detector.start()
        self.addCleanup(self.detector.stop)

    def test_five_pages_themes_and_host_controls(self):
        pages = ("/", "/olustur", "/konular", "/kutuphane", "/ayarlar")
        for path, (_, title) in zip(pages, NAV):
            reply = self.client.get(path)
            self.assertEqual(reply.status_code, 200)
            self.assertIn(title, reply.text)
            self.assertIn('data-theme="light"', reply.text)
        self.assertEqual(self.client.post("/islem/theme", data={"page": "home"}).status_code, 403)
        self.assertEqual(self.client.post("/islem/theme", data={"page": "home", "csrf": csrf(self.client)}).status_code, 303)
        for path in pages:
            self.assertIn('data-theme="dark"', self.client.get(path).text)
        stylesheet = self.client.get("/static/single.css")
        self.assertIn(b"color-scheme: dark", stylesheet.data)
        stylesheet.close()
        self.assertEqual(self.client.get("/", headers={"Host": "untrusted.example"}).status_code, 400)
        self.assertEqual(self.client.get("/approvals").status_code, 404)

    def test_import_deduplicates_and_preserves_edited_scripts(self):
        body = json.dumps({"videos": [{"id": "test", "topic": "New draft",
                                       "scenes": [{"script": "First scene."}, {"script": "Second scene."}]}]}).encode()
        self.client.get("/konular")
        reply = self.client.post("/islem/import", data={"csrf": csrf(self.client), "page": "topics",
                                                        "file": (BytesIO(body), "topics.json")})
        self.assertEqual(reply.status_code, 303)
        with self.store.connection(write=True) as db:
            item = next(row for row in rows(db, "SELECT * FROM studio_topics") if row["identity"] == "json:test")
            original = topic(db, item["id"])
            self.assertEqual(original["script"], "First scene.\n\nSecond scene.")
            save_topic(db, original["title"], "Edited scene.", existing=original)
            self.assertEqual(import_topics(db, body), 0)
            self.assertEqual(topic(db, item["id"])["script"], "Edited scene.")
        export = self.client.get("/konular.json").json
        self.assertIn("Edited scene.", {entry["script"] for entry in export["videos"]})

    def test_imported_production_settings_and_schema_validation(self):
        record = {"id": "settings", "topic": "A scripted clip", "script": "Script from the JSON.",
                  "language": "en-US", "production": {"voice": "kokoro:af_heart", "fps": 24,
                                                       "aspect_ratio": "16:9", "resolution": [1280, 720]},
                  "studio_settings": {"subtitles": False, "rate": 1.2}}
        with self.store.connection(write=True) as db:
            import_topics(db, json.dumps([record]).encode())
            ident = db.execute("SELECT id FROM studio_topics WHERE identity='json:settings'").fetchone()[0]
            enqueue(db, [ident])
            options = json.loads(db.execute("SELECT payload FROM studio_jobs").fetchone()[0])["settings"]
        self.assertEqual((options["voice"], options["resolution"], options["aspect"], options["fps"]),
                         ("af_heart", "720", "16:9", 24))
        self.assertEqual(options["rate"], 1.2)
        self.assertFalse(options["subtitles"])
        record["production"]["resolution"] = ["1280", 720]
        with self.assertRaises(StudioError), self.store.connection(write=True) as db:
            import_topics(db, json.dumps([record]).encode())

    def test_individual_and_batch_job_results_and_range_download(self):
        self.client.get("/olustur")
        form = {"page": "create", "csrf": csrf(self.client), "title": "One", "script": "A complete script."}
        self.assertEqual(self.client.post("/islem/produce", data=form).status_code, 303)
        with self.store.connection() as db:
            ids = [row["id"] for row in db.execute("SELECT id FROM studio_topics WHERE identity LIKE 'json:HT-%' LIMIT 2")]
        data = {"page": "topics", "csrf": csrf(self.client), "selected": ids}
        self.assertEqual(self.client.post("/islem/batch", data=data).status_code, 303)
        with self.store.connection() as db:
            jobs = rows(db, "SELECT * FROM studio_jobs ORDER BY id")
            self.assertEqual(len(jobs), 3)
            self.assertEqual(jobs[1]["batch"], jobs[2]["batch"])

        def render(store, mode, payload, output):
            self.assertEqual(mode, "video")
            self.assertEqual(payload["settings"]["voice"], "am_adam")
            (output / "video.mp4").write_bytes(b"FILE" * 2048)
            (output / "poster.jpg").write_bytes(b"POSTER")
            return {"videos": [{"mp4": "video.mp4", "poster": "poster.jpg", "subtitles": None, "duration": 9}]}

        with patch("agency.worker.run_engine", side_effect=render):
            self.assertTrue(run_once(self.store))
        library = self.client.get("/kutuphane")
        self.assertIn("<video controls", library.text)
        with self.client.get("/video/1/mp4", headers={"Range": "bytes=0-511"}) as response:
            self.assertEqual(response.status_code, 206)
            self.assertEqual(len(response.data), 512)
        with self.client.get("/video/1/mp4?indir=1") as response:
            self.assertIn("attachment", response.headers["Content-Disposition"])

    def test_default_settings_and_validation(self):
        self.assertEqual(DEFAULTS["model"], "qwen2.5:7b")
        self.assertEqual(DEFAULTS["resolution"], "1080")
        self.assertEqual(DEFAULTS["rate"], 1)
        self.client.get("/ayarlar")
        response = self.client.post("/islem/settings", data={"page": "settings", "csrf": csrf(self.client),
                                                              "rate": "NaN"}, follow_redirects=True)
        self.assertIn("geçerli aralıkta değil", response.text)


class Migration(unittest.TestCase):
    def test_archived_sqlite_and_mp4_preserved(self):
        import sqlite3
        with TemporaryDirectory() as scratch:
            path = Path(scratch)
            db = sqlite3.connect(path / "agency.sqlite3")
            db.execute("CREATE TABLE approvals (id INTEGER, status TEXT)")
            db.execute("INSERT INTO approvals VALUES(1,'archived')")
            db.execute("CREATE TABLE versions (kind TEXT, data TEXT)")
            db.execute("INSERT INTO versions VALUES('video',?)", (json.dumps(
                {"file": "media/example.mp4", "title": "Eski Video"}),))
            db.commit()
            db.close()
            (path / "media").mkdir()
            movie = path / "media" / "example.mp4"
            movie.write_bytes(b"preserved")

            first, second = Store(path), Store(path)
            with second.connection() as db:
                self.assertEqual(tuple(db.execute("SELECT * FROM approvals").fetchone()), (1, "archived"))
                self.assertEqual(rows(db, "SELECT mp4 FROM studio_videos"), [{"mp4": "media/example.mp4"}])
                self.assertEqual(db.execute("SELECT count(*) FROM studio_topics").fetchone()[0], 15)
            self.assertEqual(movie.read_bytes(), b"preserved")


class Narration(unittest.TestCase):
    def test_streaming_wav_header_and_caption_timing(self):
        audio = BytesIO()
        with wave.open(audio, "wb") as writer:
            writer.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            writer.writeframes(b"\0\0" * 2400)
        payload = bytearray(audio.getvalue())
        pack_into("<I", payload, 4, 0xFFFFFFFF)
        pack_into("<I", payload, 40, 0xFFFFFFFF)
        cues = []
        voice = SimpleNamespace(SubMaker=lambda: SimpleNamespace(cues=cues, feed=cues.append))
        document = {"audio": b64encode(payload).decode(), "timestamps": [
            {"word": "Hello", "start_time": 0.01, "end_time": 0.08}]}

        def transcode(*args):
            with wave.open(str(args[1]), "rb") as result:
                self.assertEqual(result.getnframes(), 2400)
                self.assertEqual(result.getframerate(), 24000)

        with patch("agency.engine.read_json", return_value=document), patch("agency.engine.ffmpeg", side_effect=transcode):
            maker = kokoro_timestamps(None, voice)("Hello", "am_adam", "preview.mp3")
        self.assertEqual(maker.cues, [{"type": "WordBoundary", "offset": 100000, "duration": 700000, "text": "Hello"}])
