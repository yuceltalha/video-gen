from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from agency.config import Config
from agency.db import Store
from agency.web import TITLES, create_app


class Token(HTMLParser):
    value = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input" and attrs.get("name") == "csrf":
            self.value = attrs.get("value")


class Web(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Config(Path(folder.name)))
        self.app = create_app(self.store)
        self.app.testing = True
        self.client = self.app.test_client()

    def token(self):
        parser = Token()
        parser.feed(self.client.get("/research").text)
        return parser.value

    def test_navigation_and_local_security(self):
        for page, title in TITLES.items():
            with self.subTest(page=page):
                response = self.client.get(f"/{page}")
                self.assertEqual(response.status_code, 200)
                self.assertIn(title, response.text.replace("&amp;", "&"))
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        self.assertEqual(self.client.post("/action/niche", data={"interest": "Lighting"}).status_code, 403)
        self.assertEqual(self.client.get("/", headers={"Host": "example.com"}).status_code, 400)

    def test_editorial_submission_and_decision(self):
        token = self.token()
        response = self.client.post("/action/niche", follow_redirects=True, data={
            "csrf": token, "page": "research", "interest": "Desk lighting",
        })
        self.assertIn("Niche", response.text)
        with self.store.connection() as db:
            item = db.execute("SELECT * FROM versions").fetchone()
            self.assertEqual(item["status"], "pending")
        response = self.client.post("/action/decide", follow_redirects=True, data={
            "csrf": token, "page": "approvals", "version_id": item["id"], "decision": "approve",
            "actor": "Editor", "reason": "Reviewed the audience",
        })
        self.assertIn("Reviewed the audience", response.text)
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT status FROM versions").fetchone()[0], "approved")
