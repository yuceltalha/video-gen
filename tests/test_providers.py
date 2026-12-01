from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import URLError

from agency.config import Config
from agency.db import RuleError, Store, set_setting
from agency.jobs import claim, enqueue
from agency.providers import SCRIPT_SCHEMA, generate


CLAUDE_ENV = {
    "AGENCY_MODEL": "example-model",
    "ANTHROPIC_API_KEY": "test-token",
    "AGENCY_CLAUDE_INPUT_USD_PER_MTOK": "3",
    "AGENCY_CLAUDE_OUTPUT_USD_PER_MTOK": "15",
}


class Providers(unittest.TestCase):
    def test_ollama_uses_local_structured_output(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = Store(Config(Path(temporary.name)))
        with store.tx() as db:
            enqueue(db, "script", "local-script", {"project": 1})
        job = claim(store)
        upstream = {"response": '{"scenes": []}', "prompt_eval_count": 14, "eval_count": 8}
        with patch("agency.providers.request_json", return_value=upstream) as api:
            result, usage = generate(store, job, "Explain submarine cabling.", model="fixture:1b")
        self.assertEqual(api.call_args.args[0], "http://127.0.0.1:11434/api/generate")
        payload = api.call_args.kwargs["payload"]
        self.assertEqual(payload["format"], SCRIPT_SCHEMA)
        self.assertEqual(payload["model"], "fixture:1b")
        self.assertEqual(usage["output_tokens"], 8)
        self.assertEqual(result["scenes"], [])

    def setup_job(self, paid_enabled):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = Store(Config(Path(temporary.name), provider="claude", paid_enabled=paid_enabled))
        with store.tx() as db:
            enqueue(db, "script", "script", {"project": 1})
        return store, claim(store)

    def test_paid_provider_needs_environment_and_budget(self):
        with patch.dict("os.environ", CLAUDE_ENV), patch("agency.providers.request_json") as api:
            disabled, job = self.setup_job(False)
            with self.assertRaisesRegex(RuleError, "AGENCY_ALLOW_PAID"):
                generate(disabled, job, "Draft")
            store, job = self.setup_job(True)
            with self.assertRaisesRegex(RuleError, "budget"):
                generate(store, job, "Draft")
            api.assert_not_called()

    def test_result_is_charged_once_and_cached(self):
        store, job = self.setup_job(True)
        with store.tx() as db:
            set_setting(db, "budget", {"day": 30_000, "month": 60_000})
        data = {"content": [{"type": "text", "text": '{"scenes": []}'}],
                "usage": {"input_tokens": 20, "output_tokens": 10}}
        with patch.dict("os.environ", CLAUDE_ENV), patch("agency.providers.request_json", return_value=data) as api:
            first = generate(store, job, "Draft")
            self.assertEqual(first, generate(store, job, "Draft"))
            self.assertEqual(api.call_count, 1)
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT actual FROM expenses").fetchone()[0], 210)

    def test_uncertain_provider_failure_reserves_funds_and_prevents_resend(self):
        store, job = self.setup_job(True)
        with store.tx() as db:
            set_setting(db, "budget", {"day": 30_000, "month": 60_000})
        with patch.dict("os.environ", CLAUDE_ENV), patch("agency.providers.request_json", side_effect=URLError("lost")) as api:
            with self.assertRaisesRegex(RuleError, "uncertain"):
                generate(store, job, "Draft")
            with self.assertRaisesRegex(RuleError, "cost record"):
                generate(store, job, "Draft")
            self.assertEqual(api.call_count, 1)
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT status FROM expenses").fetchone()[0], "uncertain")
