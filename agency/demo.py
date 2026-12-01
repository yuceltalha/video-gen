from datetime import datetime, timedelta
from pathlib import Path
from shutil import copyfile
from tempfile import mkdtemp
from zoneinfo import ZoneInfo

from .channels import PLATFORMS
from .config import Config
from .db import RuleError, Store
from .distribution import approval_package, schedule
from .editorial import (add_competitor, brand_proposal, decide, niche_recommendation,
                        record_observation, strategy_recommendation)
from .jobs import run_once
from .production import assert_video, cut, media_path, revise_scene, start_project


def generate_demo(root, handlers):
    root.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="demo-", dir=root))
    store = Store(Config(output, provider="local", demonstration=True))
    day = datetime.now(ZoneInfo(store.config.timezone)).date()

    def approve(db, version_id, reason):
        decide(db, version_id, "approve", "Demo fixture", reason, config=store.config)

    def step(kind):
        if not run_once(store, handlers):
            raise RuleError("The demo workflow has no runnable step")
        with store.connection() as db:
            result = db.execute("SELECT status,error FROM jobs WHERE kind=? ORDER BY id DESC LIMIT 1",
                                (kind,)).fetchone()
            if not result or result["status"] != "completed":
                raise RuleError(result["error"] if result else f"Missing {kind} task")

    with store.tx() as db:
        account = add_competitor(db, "Other", "demo-fixture", "https://example.org/demo",
                                 "Synthetic research data for the demonstration")
        approve(db, account, "Synthetic comparison fixture")
        for index, (hook, views) in enumerate((("Show a concrete change", 300), ("Broad introduction", 90)), 1):
            record_observation(db, account, f"https://example.org/demo/{index}", day.isoformat(),
                               "Desk lighting", hook, 25, "Spoken instruction", "Diagram", views)
        approve(db, niche_recommendation(db, "Desk lighting"), "Demo audience and niche")
        approve(db, brand_proposal(db, "Studio Field Notes", "Curious and clear", "en-us",
                                  "Use original graphics and practical demonstrations."), "Demo identity and narrator")
        approve(db, strategy_recommendation(db, day - timedelta(days=day.weekday())), "Demo production plan")
        project_id = start_project(db, store.config, now=day)
    step("script")
    with store.tx() as db:
        initial = cut(db, project_id)
        decide(db, initial["facts_id"], "revise", "Demo fixture", "Use a shorter opening subtitle")
        current_facts = revise_scene(db, project_id, 1, 1,
                                    {"caption": "Start with one lamp. Place your subject next to it."},
                                    "Shorten the opening subtitle")
        approve(db, current_facts, "The narration gives practical instructions. No factual claims require sourcing.")
    step("render")
    with store.tx() as db:
        version_id = db.execute("SELECT id FROM versions WHERE kind='video'").fetchone()[0]
        approve(db, version_id, "Demonstration MP4 passed local quality checks")
        item, video = assert_video(db, store.config, version_id, approved=True)
        copyfile(video, output / "sample.mp4")
        copyfile(media_path(store.config, item["data"]["captions"]), output / "sample.srt")
        for platform in PLATFORMS:
            publication_id = schedule(db, store.config, version_id, platform)
            (output / f"{platform}.zip").write_bytes(approval_package(db, store.config, publication_id).getvalue())
    return output, item["data"]
