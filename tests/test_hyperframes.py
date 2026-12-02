from array import array
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agency.hyperframes import FPS, RESOURCES, captions, docker_args, prepare, validate_options
from agency.store import DEFAULTS, Store, StudioError, enqueue, import_topics
from agency.studio_web import create_app


class HyperFrames(unittest.TestCase):
    def test_separate_kokoro_punctuation_uses_the_same_cue(self):
        words = [{"word": token, "start_time": index/10, "end_time": (index+1)/10}
                 for index, token in enumerate(["Mira", "'s", "hand", "."])]
        self.assertEqual(list(captions(words, 2, 1)), [(2.0, 2.4, "Mira's hand.")])

    def test_composition_uses_narration_frames_and_preserves_author_code(self):
        script = "The camera moves."
        authored = "window.paintScene = (ctx) => ctx.fillRect(0, 0, 180, 320);"
        source = {"hyperframes": {"code": authored}, "scenes": [
            {"script": script, "visual": {"direction": "Push past the foreground."}}]}
        with TemporaryDirectory() as temporary, patch("agency.hyperframes.speech", return_value=(
                array("h", [0]) * 24001, [{"word": "The", "start_time": .02, "end_time": .17}])):
            root = Path(temporary)
            timeline, srt = prepare({"title": "<script>", "source": source, "script": script, "settings": DEFAULTS},
                                    root, lambda *_: None)
            html = (root / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-composition-id="main"', html)
            self.assertIn('data-width="1080" data-height="1920"', html)
            self.assertIn("&lt;script&gt;", html)
            self.assertIn("connect-src 'none'", html)
            self.assertEqual((root / "animation.js").read_text(encoding="utf-8"), authored)
        self.assertEqual(timeline["scenes"][0]["end_frame"], FPS + 1)
        self.assertIn("00:00:00,020 --> 00:00:00,170", srt)

    def test_example_import_queue_and_interface(self):
        with TemporaryDirectory() as temporary:
            store = Store(temporary)
            with store.connection(write=True) as db:
                self.assertEqual(import_topics(db, (RESOURCES / "demo-projects.json").read_bytes()), 3)
                ids = [row["id"] for row in db.execute("SELECT id FROM studio_topics WHERE identity LIKE 'json:hf-%'")]
                self.assertEqual(enqueue(db, ids), 3)
            client = create_app(store).test_client()
            with patch("agency.studio_web.detect", return_value={"voices": {}, "stock": []}):
                page = client.get(f"/olustur?id={ids[0]}")
                self.assertIn('value="hyperframes" selected', page.text)
                self.assertIn('name="animation_code"', page.text)
        with self.assertRaises(StudioError):
            validate_options({"hyperframes": {"example": "../external"}})

    def test_container_uses_private_mounts_and_no_network(self):
        args = docker_args("example", Path("project"), Path("scratch"))
        self.assertEqual(args[args.index("--network") + 1], "none")
        self.assertIn("--read-only", args)
        self.assertIn("type=bind,source=project,target=/input,readonly", args)
        self.assertIn("type=bind,source=scratch,target=/result", args)
        self.assertNotIn("-e", args)
