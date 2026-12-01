from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from agency.config import Config
from agency.db import RuleError, Store, setting
from agency.editorial import (add_competitor, brand_proposal, budget_proposal, decide, niche_recommendation,
                              record_observation, remove_competitor, require_approved, research, strategy_recommendation)
from agency.research_import import import_observations


class Editorial(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Config(Path(folder.name)))

    def test_competitor_provenance_and_relative_performance(self):
        with self.store.tx() as db:
            account = add_competitor(db, "YouTube", "editor", "https://example.org/channel", "Compare practical demos")
            args = (account, "https://example.org/clip1", date.today().isoformat(), "Lighting",
                    "Try this", 20, "spoken", "demo", 350, 10)
            with self.assertRaises(RuleError):
                record_observation(db, *args)
            decide(db, account, "approve", "Editor", "Relevant to the audience")
            record_observation(db, *args)
            record_observation(db, account, "https://example.org/clip2", date.today().isoformat(), "Lighting",
                               "Introduction", 32, "none", "slides", 40)
            comparison = research(db)["comparisons"][0]
            self.assertEqual(comparison["higher"]["views"], 350)
            self.assertEqual(comparison["lower"]["source"], "https://example.org/clip2")
            remove_competitor(db, account)
            self.assertEqual(research(db)["observations"], 0)

    def test_versions_and_strategy_dependencies(self):
        with self.store.tx() as db:
            with self.assertRaises(RuleError):
                strategy_recommendation(db)
            niche = niche_recommendation(db, "Creative lighting")
            old = brand_proposal(db, "Studio", "Calm", "en-us", "Check claims")
            new = brand_proposal(db, "Studio", "Curious", "en-us", "Check claims")
            with self.assertRaises(RuleError):
                decide(db, old, "approve", "Editor", "Reviewed")
            decide(db, new, "approve", "Editor", "Reviewed")
            decide(db, niche, "approve", "Editor", "Reviewed")
            strategy = strategy_recommendation(db)
            with self.assertRaises(RuleError):
                require_approved(db, "strategy")
            decide(db, strategy, "approve", "Editor", "Reviewed")
            self.assertEqual(require_approved(db, "strategy")["id"], strategy)

    def test_budget_changes_only_on_approval(self):
        with self.store.tx() as db:
            proposal = budget_proposal(db, 100, 200)
            self.assertIsNone(setting(db, "budget"))
            decide(db, proposal, "approve", "Editor", "Spend authorized")
            self.assertEqual(setting(db, "budget"), {"day": 100, "month": 200})

    def test_csv_import_rolls_back_if_a_row_is_invalid(self):
        with self.store.tx() as db:
            account = add_competitor(db, "Other", "editor", "https://example.org", "Compare")
            decide(db, account, "approve", "Editor", "Reviewed")
        day = date.today().isoformat()
        csv = ("url,collected,topic,hook,seconds,narration,visual,views,engagement\n"
               f"https://example.org/1,{day},Lighting,Try this,20,spoken,demo,350,\n")
        with self.assertRaises(RuleError), self.store.tx() as db:
            import_observations(db, account, (csv + "invalid-row\n").encode())
        with self.store.tx() as db:
            self.assertEqual(research(db)["observations"], 0)
            self.assertEqual(import_observations(db, account, csv.encode()), 1)
            self.assertIsNone(research(db)["sources"][0]["engagement"])
