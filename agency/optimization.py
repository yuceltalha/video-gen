from collections import Counter
from datetime import date, datetime, timedelta
from hashlib import sha256
from random import Random
from statistics import mean
import time
from uuid import uuid4
from zoneinfo import ZoneInfo

from .channels import PLATFORMS
from .db import RuleError, decode, event
from .editorial import by_id, clean, integer, propose, require_approved


PATTERNS = {
    "opening": ("hook", "opening", "intro"),
    "captions": ("caption", "subtitle", "readability"),
    "evidence": ("source", "fact", "evidence", "claim"),
    "repetition": ("repetitive", "repetition", "repeat", "duplicate"),
    "pacing": ("pacing", "too long", "too slow", "too fast"),
}


def feedback(db):
    rows = db.execute("""SELECT d.reason,d.action,d.rating,v.kind,v.number FROM decisions d
                         JOIN versions v ON v.id=d.version_id WHERE v.kind IN ('video','facts')
                         ORDER BY d.id DESC LIMIT 30""").fetchall()
    counts = Counter()
    for item in rows:
        if item["action"] in {"reject", "revise"}:
            reason = item["reason"].casefold()
            for category, words in PATTERNS.items():
                if any(word in reason for word in words):
                    counts[category] += 1
    recent = [dict(r) for r in rows]
    return {"recent": recent, "repeated": {key: count for key, count in counts.items() if count >= 2}}


def apply_local_feedback(scenes, memory):
    # Apply mechanically safe preferences only; revised editorial policy needs approval.
    if "opening" in memory["repeated"] and "?" in scenes[0]["script"]:
        opening, instruction = scenes[0]["script"].split("?", 1)
        if instruction.strip():
            scenes[0]["script"] = instruction.strip()
    return scenes


def create_experiment(db, platform, title, hypothesis, control, variant, target):
    strategy = require_approved(db, "strategy")
    if platform not in PLATFORMS:
        raise RuleError("Choose a supported platform")
    if db.execute("SELECT 1 FROM experiments WHERE status='active'").fetchone():
        raise RuleError("End the active experiment before starting another")
    first, second = clean(control, "Control hook", 75), clean(variant, "Variant hook", 75)
    if first.casefold() == second.casefold():
        raise RuleError("The hook variants must be different")
    row = db.execute("""INSERT INTO experiments(strategy_id,platform,title,hypothesis,control,variant,target,seed,created)
                        VALUES(?,?,?,?,?,?,?,?,?) RETURNING id""",
                     (strategy["id"], platform, clean(title, "Experiment title", 100),
                      clean(hypothesis, "Hypothesis", 500), first, second,
                      integer(target, "Target per arm", 4, 50), uuid4().hex, time.time())).fetchone()
    event(db, "experiment.created", experiment_id=row["id"])
    return row["id"]


def active_experiment(db, strategy):
    item = db.execute("SELECT * FROM experiments WHERE status='active'").fetchone()
    if not item:
        return None
    baseline = by_id(db, item["strategy_id"])["data"]
    current = strategy["data"]
    if any(current[k] != baseline[k] for k in ("brand_id", "niche_id", "format")):
        return None
    if current["topics"][0] != baseline["topics"][0]:
        return None
    return item


def assign(db, item, project_id):
    position = db.execute("SELECT count(*) FROM assignments WHERE experiment=?", (item["id"],)).fetchone()[0]
    if position >= item["target"] * 2:
        return
    seed = sha256(f"{item['seed']}:{position // 2}".encode()).digest()
    arm = ("control", "variant")[(seed[0] + position) % 2]
    db.execute("INSERT INTO assignments(experiment,project,arm,position) VALUES(?,?,?,?)",
               (item["id"], project_id, arm, position))


def assigned_hook(db, project_id):
    row = db.execute("""SELECT a.arm,e.control,e.variant FROM assignments a JOIN experiments e ON e.id=a.experiment
                        WHERE a.project=?""", (project_id,)).fetchone()
    return row[row["arm"]] if row else None


def end_experiment(db, experiment_id):
    if not db.execute("UPDATE experiments SET status='closed' WHERE id=? AND status='active'",
                      (experiment_id,)).rowcount:
        raise RuleError("This experiment is already closed or unavailable")
    event(db, "experiment.closed", experiment_id=experiment_id)


def comparison(db, config, item):
    zone = ZoneInfo(config.timezone)
    snapshots = db.execute("""SELECT a.arm,p.id,p.package,p.published,m.collected,m.data FROM assignments a
                               JOIN publications p ON p.project=a.project JOIN metrics m ON m.publication=p.id
                               WHERE a.experiment=? AND p.platform=? AND p.status='published'
                               ORDER BY m.id DESC""", (item["id"], item["platform"])).fetchall()
    readings = {}
    for row in snapshots:
        package = decode(row["package"])
        if package["revision"] != 1 or package["hook"] != item[row["arm"]]:
            continue
        published = datetime.fromtimestamp(row["published"], zone).date()
        if date.fromisoformat(row["collected"]) == published + timedelta(days=2):
            views = decode(row["data"])["views"]
            if views is not None:
                readings.setdefault(row["id"], (row["arm"], views))
    groups = {arm: [views for group, views in readings.values() if group == arm]
              for arm in ("control", "variant")}
    first, second = groups.values()
    result = {"control_count": len(first), "variant_count": len(second),
              "control_mean_views": mean(first) if first else None,
              "variant_mean_views": mean(second) if second else None,
              "outcome": "Collect a views snapshot on the second calendar day after release for each short."}
    if len(first) >= item["target"] and len(second) >= item["target"]:
        random = Random(item["seed"])
        samples = sorted(mean(random.choices(second, k=len(second))) -
                         mean(random.choices(first, k=len(first))) for _ in range(1000))
        result.update(outcome="Observed difference in mean views. Consider sample size and publication timing.",
                      mean_difference=mean(second) - mean(first),
                      bootstrap_interval=[samples[25], samples[974]])
    return result


def strategy_change(db, report_id, topic, goal):
    report = by_id(db, report_id)
    if report["kind"] != "performance" or report["status"] != "approved":
        raise RuleError("Approve a performance report before proposing a strategy change")
    active = require_approved(db, "strategy")
    data = dict(active["data"])
    data["topics"] = [clean(topic, "Lead topic", 100), *data["topics"][1:]]
    data["goal"] = clean(goal, "Editorial goal", 500)
    if data == active["data"]:
        raise RuleError("Enter a change from the approved strategy")
    return propose(db, "strategy_change", "studio", {
        "base_strategy": active["id"], "report": report_id, "strategy": data,
        "feedback": feedback(db)["repeated"],
    })
