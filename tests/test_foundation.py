from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from agency.budget import reserve, settle
from agency.config import Config
from agency.db import RuleError, Store, set_setting
from agency.jobs import claim, control, enqueue, run_once


class Foundation(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Config(Path(folder.name)))

    def test_deduplication_and_recovery(self):
        with self.store.tx() as db:
            job = enqueue(db, "step", "unique", {"item": 1})
            self.assertEqual(job, enqueue(db, "step", "unique", {"item": 1}))
            with self.assertRaises(RuleError):
                enqueue(db, "step", "unique", {"item": 2})
        first = claim(self.store, lease=-1)
        second = claim(self.store)
        self.assertEqual(first.id, second.id)
        self.assertNotEqual(first.token, second.token)
        self.assertEqual(second.attempts, 2)
        self.assertIsNone(claim(self.store))

    def test_controls_and_bounded_retry(self):
        with self.store.tx() as db:
            job = enqueue(db, "step", "single", {}, max_attempts=1)
            control(db, job, "pause")
        self.assertIsNone(claim(self.store))
        with self.store.tx() as db:
            control(db, job, "resume")
            set_setting(db, "stop", True)
        self.assertIsNone(claim(self.store))
        with self.store.tx() as db:
            set_setting(db, "stop", False)
        self.assertTrue(run_once(self.store, {"step": lambda *_: 1 / 0}))
        with self.store.tx() as db:
            self.assertEqual(db.execute("SELECT status FROM jobs").fetchone()[0], "failed")
            control(db, job, "retry")
        self.assertTrue(run_once(self.store, {"step": lambda *_: lambda db: {"ok": True}}))
        self.assertIsNone(claim(self.store))

    def test_atomic_budget_and_uncertain_spend(self):
        with self.store.tx() as db:
            with self.assertRaises(RuleError):
                reserve(db, operation="a", estimate=1, category="test", timezone="UTC")
            set_setting(db, "budget", {"day": 10, "month": 20})
            reserve(db, operation="a", estimate=8, category="test", timezone="UTC")
            settle(db, "a", None, {})
            with self.assertRaises(RuleError):
                reserve(db, operation="b", estimate=3, category="test", timezone="UTC")
            settle(db, "a", 2, {})
            reserve(db, operation="b", estimate=3, category="test", timezone="UTC")
            with self.assertRaises(RuleError):
                reserve(db, operation="b", estimate=3, category="test", timezone="UTC")

