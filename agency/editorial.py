from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import median
import re
import time
from urllib.parse import urlsplit

from .db import RuleError, decode, encode, event, set_setting


KINDS = {
    "competitor", "niche", "brand", "strategy", "facts", "video", "comment",
    "performance", "strategy_change", "budget", "expense", "sponsorship",
}


def clean(value, label, maximum=500):
    if not isinstance(value, str):
        raise RuleError(f"{label} must be text")
    value = value.strip()
    if not value or len(value) > maximum or any(ord(c) < 32 and c not in "\n\t\r" for c in value):
        raise RuleError(f"{label} must contain 1–{maximum} valid characters")
    return value


def integer(value, label, minimum=0, maximum=10**12, optional=False):
    if optional and value in (None, ""):
        return None
    if isinstance(value, bool) or not re.fullmatch(r"[+-]?\d+", str(value)):
        raise RuleError(f"{label} must be an integer")
    result = int(value)
    if not minimum <= result <= maximum:
        raise RuleError(f"{label} must be between {minimum} and {maximum}")
    return result


def source_url(value):
    value = clean(value, "Source URL", 1000)
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
    except ValueError:
        valid = False
    if not valid:
        raise RuleError("Use a public HTTPS source URL")
    return value


def propose(db, kind, scope, data):
    if kind not in KINDS:
        raise RuleError("Unknown approval type")
    scope = clean(scope, "Scope", 300)
    latest = version(db, kind, scope)
    if latest and latest["data"] == data and latest["status"] in {"pending", "approved"}:
        return latest["id"]
    if latest and latest["status"] == "pending":
        db.execute("UPDATE versions SET status='superseded' WHERE id=?", (latest["id"],))
    number = latest["number"] + 1 if latest else 1
    row = db.execute(
        "INSERT INTO versions(kind,scope,number,data,created) VALUES(?,?,?,?,?) RETURNING id",
        (kind, scope, number, encode(data), time.time())
    ).fetchone()
    event(db, "proposal.created", version_id=row["id"], kind=kind)
    return row["id"]


def unpack(row):
    return {**dict(row), "data": decode(row["data"])} if row else None


def by_id(db, version_id):
    row = unpack(db.execute("SELECT * FROM versions WHERE id=?", (version_id,)).fetchone())
    if not row:
        raise RuleError("Approval item was not found")
    return row


def version(db, kind, scope="studio", status=None):
    return unpack(db.execute(
        """SELECT * FROM versions WHERE kind=? AND scope=? AND (? IS NULL OR status=?)
           ORDER BY number DESC LIMIT 1""", (kind, scope, status, status)
    ).fetchone())


def require_approved(db, kind, scope="studio", *, latest=False):
    row = version(db, kind, scope, None if latest else "approved")
    if not row or row["status"] != "approved":
        raise RuleError(f"An approved {kind.replace('_', ' ')} is required")
    return row


def invalidate(db, kind, scope):
    changed = db.execute(
        """UPDATE versions SET status='superseded' WHERE kind=? AND scope=? AND
           status IN ('approved','pending') RETURNING id""", (kind, scope)
    ).fetchall()
    for row in changed:
        event(db, "approval.invalidated", version_id=row["id"])


def decide(db, version_id, action, actor, reason, rating=None, *, config=None):
    if action not in {"approve", "reject", "revise"}:
        raise RuleError("Unknown decision")
    row = by_id(db, version_id)
    latest = version(db, row["kind"], row["scope"])
    if row["id"] != latest["id"] or row["status"] != "pending":
        raise RuleError("Only the latest pending version can receive a decision")
    actor = clean(actor, "Editor name", 100)
    reason = clean(reason, "Decision reason", 1200)
    rating = integer(rating, "Rating", 1, 5, optional=True)
    if action == "approve":
        if row["kind"] == "video":
            if config is None:
                raise RuleError("Video approval requires media verification")
            from .production import assert_video
            assert_video(db, config, version_id, approved=False)
        if row["kind"] == "strategy_change":
            data = row["data"]
            strategy = require_approved(db, "strategy")
            if strategy["id"] != data["base_strategy"]:
                raise RuleError("The baseline strategy changed. Generate a new recommendation.")
            if any(by_id(db, data["strategy"][k])["status"] != "approved" for k in ("niche_id", "brand_id")):
                raise RuleError("The strategy needs current approved niche and brand versions")
            strategy_id = propose(db, "strategy", "studio", data["strategy"])
            if strategy_id != strategy["id"]:
                decide(db, strategy_id, "approve", actor, reason, rating)
        if row["kind"] == "strategy":
            if any(by_id(db, row["data"][k])["status"] != "approved" for k in ("niche_id", "brand_id")):
                raise RuleError("The strategy needs current approved niche and brand versions")
        if row["kind"] == "facts":
            report = row["data"]
            if report["uncertain"] and len(reason) < 12:
                raise RuleError("Explain how you resolved the uncertain claims")
        if row["kind"] == "budget":
            set_setting(db, "budget", row["data"])
        if row["kind"] == "expense":
            from .distribution import approve_expense
            approve_expense(db, row["data"])
        db.execute(
            """UPDATE versions SET status='superseded' WHERE kind=? AND scope=? AND status='approved'""",
            (row["kind"], row["scope"])
        )
    state = {"approve": "approved", "reject": "rejected", "revise": "revision_requested"}[action]
    db.execute("UPDATE versions SET status=? WHERE id=?", (state, version_id))
    db.execute("INSERT INTO decisions(version_id,action,actor,reason,rating,created) VALUES(?,?,?,?,?,?)",
               (version_id, action, actor, reason, rating, time.time()))
    if row["kind"] == "facts" and action == "approve":
        from .production import queue_render
        queue_render(db, int(row["scope"]))
    if row["kind"] == "video" and action == "approve":
        from .distribution import schedule_on_approval
        schedule_on_approval(db, config, row)
    event(db, "approval." + state, version_id=version_id, kind=row["kind"])


def add_competitor(db, platform, handle, url, note):
    if platform not in {"Instagram", "YouTube", "TikTok", "Other"}:
        raise RuleError("Choose a supported platform")
    handle = clean(handle, "Account handle", 100).removeprefix("@")
    if not re.fullmatch(r"[\w.-]+", handle):
        raise RuleError("Enter a valid account handle")
    url = source_url(url)
    return propose(db, "competitor", f"{platform}:{handle.casefold()}", {
        "platform": platform, "handle": handle, "url": url, "rationale": clean(note, "Rationale"),
        "screening": "Compare editorial patterns and retain source dates. Use permitted data only.",
    })


def remove_competitor(db, version_id):
    row = by_id(db, version_id)
    if row["kind"] != "competitor":
        raise RuleError("This item is not a competitor account")
    invalidate(db, "competitor", row["scope"])
    event(db, "competitor.removed", version_id=version_id)


def record_observation(db, competitor, source, collected, topic, hook, seconds, narration, visual,
                       views=None, engagement=None):
    account = by_id(db, competitor)
    if account["kind"] != "competitor" or account["status"] != "approved":
        raise RuleError("Approve the competitor account before collecting observations")
    try:
        collected = date.fromisoformat(collected).isoformat()
    except (ValueError, TypeError):
        raise RuleError("Use an ISO collection date") from None
    if collected > date.today().isoformat():
        raise RuleError("Collection date cannot be in the future")
    data = (competitor, source_url(source), collected, clean(topic, "Topic", 100),
            clean(hook, "Hook", 140), integer(seconds, "Duration", 1, 7200),
            clean(narration, "Narration", 160), clean(visual, "Visual style", 160),
            integer(views, "Views", optional=True), integer(engagement, "Engagement", optional=True))
    return db.execute(
        """INSERT INTO observations(competitor,source,collected,topic,hook,seconds,narration,visual,views,engagement)
           VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source,collected) DO UPDATE SET
           competitor=excluded.competitor,topic=excluded.topic,hook=excluded.hook,seconds=excluded.seconds,
           narration=excluded.narration,visual=excluded.visual,views=excluded.views,
           engagement=excluded.engagement RETURNING id""", data
    ).fetchone()["id"]


def research(db):
    rows = [dict(r) for r in db.execute(
        """SELECT o.*,v.scope AS account FROM observations o JOIN versions v ON v.id=o.competitor
           WHERE EXISTS (SELECT 1 FROM versions a WHERE a.kind='competitor' AND a.scope=v.scope
           AND a.status='approved') ORDER BY o.collected DESC,o.id DESC"""
    )]
    observations = list({r["source"]: r for r in reversed(rows)}.values())[::-1]
    groups = defaultdict(list)
    for record in observations:
        groups[record["account"]].append(record)

    def example(row):
        keys = ("topic", "hook", "seconds", "narration", "visual", "views", "engagement", "source", "collected")
        return {k: row[k] for k in keys}

    comparisons = []
    for key, items in sorted(groups.items()):
        ranked = sorted((r for r in items if r["views"] is not None), key=lambda r: r["views"])
        if len(ranked) >= 2 and ranked[0]["views"] < ranked[-1]["views"]:
            comparisons.append({"account": key, "sample": len(ranked),
                                "median_views": median(r["views"] for r in ranked),
                                "higher": example(ranked[-1]), "lower": example(ranked[0])})
    topics = list(dict.fromkeys(r["topic"] for r in observations))[:5]
    return {"observations": len(observations), "comparisons": comparisons,
            "topics": topics, "sources": [example(r) for r in observations[:30]],
            "opportunity": f"Test one specific demonstration about {topics[0]} with an original opening."
            if topics else "Collect three permitted examples and test a practical how-to."}


def niche_recommendation(db, interest="Practical creative skills", *, audience=None):
    summary = research(db)
    niche = clean(interest, "Starting niche", 100) if audience or not summary["topics"] else summary["topics"][0]
    return propose(db, "niche", "studio", {
        "niche": niche, "audience": clean(audience, "Hedef kitle", 300) if audience else
                    f"English-speaking beginners interested in {niche.lower()}",
        "opportunity": summary["opportunity"], "evidence": summary,
    })


def brand_proposal(db, name, tone, voice, rules, accent="#6ee7bb", speed=1.0):
    from .studio import speech_rate
    accent = clean(accent, "Accent color", 7)
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise RuleError("Use a six-digit hexadecimal accent color")
    return propose(db, "brand", "studio", {
        "name": clean(name, "Brand name", 48), "tone": clean(tone, "Tone", 100),
        "voice": clean(voice, "Narrator", 130), "rules": clean(rules, "Editorial rules", 1400),
        "accent": accent, "speed": speech_rate(speed),
    })


def strategy_recommendation(db, week=None):
    niche, brand = require_approved(db, "niche"), require_approved(db, "brand")
    summary = research(db)
    if week is None:
        now = date.today()
        week = now - timedelta(days=now.weekday())
    if not isinstance(week, date) or isinstance(week, datetime) or week.weekday() != 0:
        raise RuleError("The strategy week must begin on a Monday")
    topics = summary["topics"][:3] or [niche["data"]["niche"][:100]]
    return propose(db, "strategy", "studio", {
        "week": week.isoformat(), "niche_id": niche["id"], "brand_id": brand["id"],
        "audience": niche["data"]["audience"], "topics": topics,
        "format": "Three-scene practical demonstration",
        "goal": summary["opportunity"], "evidence": summary,
    })


def budget_proposal(db, day, month):
    day, month = integer(day, "Daily limit"), integer(month, "Monthly limit")
    if day > month:
        raise RuleError("The daily limit must fit within the monthly limit")
    return propose(db, "budget", "studio", {"day": day, "month": month})
