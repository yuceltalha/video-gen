from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from agency.config import Config
from agency.db import RuleError, Store
from agency.distribution import weekly_report
from agency.editorial import by_id, decide, require_approved, strategy_recommendation
from agency.optimization import assigned_hook, comparison, create_experiment, strategy_change
from agency.production import start_project
from tests.test_production import setup_project


class Optimization(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Config(Path(folder.name)))
        setup_project(self.store)

    def test_assignments_are_balanced_stable_and_span_weeks(self):
        with self.store.tx() as db:
            experiment = create_experiment(db, "youtube", "Opening titles", "Specific wins",
                                           "Try one change", "Compare these shadows", 8)
            start = date.today() + timedelta(days=1)
            hooks = []
            for n in range(4):
                project = start_project(db, self.store.config, now=start + timedelta(days=n))
                hooks.append(assigned_hook(db, project))
                self.assertEqual(project, start_project(db, self.store.config, now=start + timedelta(days=n)))
            self.assertEqual(set(hooks[:2]), set(hooks[2:4]))
            next_week = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
            strategy = strategy_recommendation(db, next_week)
            decide(db, strategy, "approve", "Editor", "Continues the same format")
            project = start_project(db, self.store.config, now=next_week + timedelta(days=6))
            self.assertIn(assigned_hook(db, project), hooks)
            item = db.execute("SELECT * FROM experiments WHERE id=?", (experiment,)).fetchone()
            self.assertEqual(comparison(db, self.store.config, item)["control_count"], 0)

    def test_strategy_change_requires_approved_report_and_own_decision(self):
        with self.store.tx() as db:
            report = weekly_report(db, self.store.config)
            base = require_approved(db, "strategy")
            with self.assertRaises(RuleError):
                strategy_change(db, report, "Lighting comparisons", "Compare openings")
            decide(db, report, "approve", "Editor", "Reviewed the baseline report")
            pending = strategy_change(db, report, "Lighting comparisons", "Compare openings")
            self.assertEqual(require_approved(db, "strategy")["id"], base["id"])
            decide(db, pending, "approve", "Editor", "Approved the next topic")
            self.assertEqual(by_id(db, pending)["status"], "approved")
            self.assertEqual(require_approved(db, "strategy")["data"]["topics"][0], "Lighting comparisons")
