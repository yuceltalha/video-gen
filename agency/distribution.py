from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
import os
from statistics import median
import time
from urllib.error import URLError
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from . import channels
from .budget import settle
from .db import RuleError, decode, encode, event, setting
from .editorial import by_id, clean, integer, propose, require_approved
from .jobs import checkpoint, enqueue
from .production import assert_video, cut, media_path, project, start_project
from .studio import options


METRICS = ("views", "reach", "watch_seconds", "retention_pct", "engagement", "follower_growth")


def publication(db, publication_id):
    row = db.execute("SELECT * FROM publications WHERE id=?", (publication_id,)).fetchone()
    if not row:
        raise RuleError("Publication was not found")
    return {**dict(row), "package": decode(row["package"])}


def next_slot(db, config, platform, now=None):
    zone = ZoneInfo(config.timezone)
    now = now or datetime.now(zone)
    earliest = now.date() - timedelta(days=90)
    recent = db.execute(
        """SELECT p.id,p.published,m.collected,m.data FROM publications p
           JOIN metrics m ON m.publication=p.id WHERE p.status='published'
           AND p.platform=? AND m.collected>=? ORDER BY m.id DESC""",
        (platform, earliest.isoformat())
    )
    slots = {}
    counted = set()
    for row in recent:
        released = datetime.fromtimestamp(row["published"], zone)
        if row["id"] in counted or row["collected"] != (released.date() + timedelta(days=2)).isoformat():
            continue
        views = decode(row["data"])["views"]
        if views is not None:
            counted.add(row["id"])
            slots.setdefault(released.hour, []).append(views)
    viable = [(median(values), hour) for hour, values in slots.items() if len(values) >= 3]
    hour = max(viable)[1] if len(viable) > 1 else {"youtube": 18, "instagram": 19, "tiktok": 20}[platform]
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    while db.execute("""SELECT 1 FROM publications WHERE platform=? AND scheduled=? AND
                        status IN ('scheduled','running','simulated','uploaded_private','published','uncertain')""",
                     (platform, target.timestamp())).fetchone():
        target += timedelta(days=1)
    return target.timestamp()


def schedule(db, config, version_id, platform, *, live=False, now=None):
    if platform not in channels.PLATFORMS:
        raise RuleError("Choose a platform")
    if live and (platform != "youtube" or os.environ.get("AGENCY_ALLOW_YOUTUBE_UPLOAD") != "yes" or
                 not os.environ.get("AGENCY_YOUTUBE_UPLOAD_TOKEN")):
        raise RuleError("Live authorization is unavailable. Use a dry-run package.")
    if setting(db, "stop", False):
        raise RuleError("Clear the emergency stop before scheduling")
    row, _ = assert_video(db, config, version_id, approved=True)
    scope, data = int(row["scope"]), row["data"]
    prior = db.execute("SELECT id,mode FROM publications WHERE version_id=? AND platform=?",
                       (version_id, platform)).fetchone()
    mode = "youtube_private" if live else "dry_run"
    if prior:
        if prior["mode"] != mode:
            raise RuleError("This version and platform already have a publication record")
        return prior["id"]
    if db.execute("""SELECT 1 FROM publications WHERE project=? AND platform=? AND
                     status IN ('scheduled','running','published','uploaded_private','uncertain')""",
                  (scope, platform)).fetchone():
        raise RuleError("This project already has an active or delivered publication for this platform")
    if already_planned_media(db, platform, data["sha256"]):
        raise RuleError("The same video file already has a publication record for this platform")
    scheduled = next_slot(db, config, platform, now)
    current = cut(db, scope, data["revision"])
    item = project(db, scope)
    strategy = by_id(db, item["strategy_id"])["data"]
    plan = options(db, scope)
    package = {
        "platform": channels.PLATFORMS[platform], "version": version_id, "revision": data["revision"],
        "video_sha256": data["sha256"], "captions_sha256": data["captions_sha256"],
        "metadata": channels.metadata(platform, data["title"], data["synthetic"], data["sources"],
                                      caption=plan.get("publication_caption"), hashtags=plan.get("hashtags", ())),
        "scheduled_at": datetime.fromtimestamp(scheduled, ZoneInfo(config.timezone)).isoformat(),
        "sources": data["sources"], "topic": item["topic"], "format": strategy["format"],
        "hook": current["scenes"][0]["title"], "mode": mode, "music": data.get("music"),
        "production_preset": data.get("production_preset"),
    }
    inserted = db.execute(
        """INSERT INTO publications(project,version_id,platform,status,scheduled,mode,package)
           VALUES(?,?,?,'scheduled',?,?,?) RETURNING id""",
        (scope, version_id, platform, scheduled, mode, encode(package))
    ).fetchone()
    publication_id = inserted["id"]
    job_id = enqueue(db, "publication", f"publication:{publication_id}", {"publication": publication_id},
                     available=scheduled)
    db.execute("UPDATE publications SET job_id=? WHERE id=?", (job_id, publication_id))
    event(db, "publication.scheduled", publication_id=publication_id, platform=platform, mode=mode)
    return publication_id


def already_planned_media(db, platform, digest):
    return db.execute(
        """SELECT 1 FROM publications
           WHERE platform=? AND json_extract(package,'$.video_sha256')=?
           AND status IN ('scheduled','simulated','published','uploaded_private','uncertain')""",
        (platform, digest),
    ).fetchone() is not None


def schedule_on_approval(db, config, row):
    if setting(db, "stop", False):
        return
    for platform in setting(db, "auto_platforms", []):
        occupied = db.execute(
            """SELECT 1 FROM publications WHERE project=? AND platform=?
               AND status IN ('scheduled','running','published','uploaded_private','uncertain')""",
            (int(row["scope"]), platform)).fetchone()
        if not occupied and not already_planned_media(db, platform, row["data"]["sha256"]):
            schedule(db, config, row["id"], platform)


def invalidate_publication(db, project_id):
    postiz = db.execute("""UPDATE postiz_drafts SET status='stale' WHERE publication IN
                           (SELECT id FROM publications WHERE project=?) RETURNING job_id""", (project_id,)).fetchall()
    for row in postiz:
        db.execute("""UPDATE jobs SET status='cancelled',token=NULL,lease_until=NULL,error='Video cut changed'
                      WHERE id=? AND status IN ('queued','paused','running','failed')""", (row["job_id"],))
    jobs = db.execute("""UPDATE publications SET status='stale' WHERE project=? AND status IN
                         ('scheduled','simulated') RETURNING job_id""", (project_id,)).fetchall()
    for row in jobs:
        db.execute("""UPDATE jobs SET status='cancelled',token=NULL,lease_until=NULL,error='Video cut changed'
                      WHERE id=? AND status IN ('queued','paused','running','failed')""", (row["job_id"],))


def approval_package(db, config, publication_id):
    item = publication(db, publication_id)
    if item["status"] in {"cancelled", "abandoned", "stale"}:
        raise RuleError("This publication package is no longer active")
    video, path = assert_video(db, config, item["version_id"], approved=True)
    archive = BytesIO()
    with ZipFile(archive, "w") as zip_file:
        zip_file.write(path, "video.mp4")
        zip_file.write(media_path(config, video["data"]["captions"]), "captions.srt")
        zip_file.writestr("publication.json", encode(item["package"]))
    archive.seek(0)
    return archive


def publication_job(store, job):
    publication_id = job.payload["publication"]
    with store.tx() as db:
        checkpoint(db, job)
        item = publication(db, publication_id)
        if item["status"] in {"uploaded_private", "published"}:
            return lambda db: {"publication": publication_id, "status": item["status"]}
        if item["status"] != "scheduled":
            raise RuleError("Publication requires reconciliation or is no longer scheduled")
        _, video = assert_video(db, store.config, item["version_id"], approved=True)
        if item["mode"] == "youtube_private":
            if os.environ.get("AGENCY_ALLOW_YOUTUBE_UPLOAD") != "yes" or not os.environ.get("AGENCY_YOUTUBE_UPLOAD_TOKEN"):
                raise RuleError("YouTube upload authorization is unavailable")
            # Reserve delivery before crossing the external side-effect boundary.
            db.execute("UPDATE publications SET status='uncertain' WHERE id=?", (publication_id,))
            event(db, "publication.upload_started", publication_id=publication_id)
    if item["mode"] == "youtube_private":
        try:
            external_id = channels.youtube_private_upload(video, item["package"]["metadata"])
        except (URLError, TimeoutError, ValueError, KeyError, OSError) as exc:
            raise RuleError("Upload result is uncertain. Reconcile it in YouTube Studio before retrying.") from exc
        # Persist the external receipt even if a pause interrupts the worker's final commit.
        with store.tx() as db:
            db.execute("UPDATE publications SET status='uploaded_private',external_id=? WHERE id=?",
                       (external_id, publication_id))
            event(db, "publication.uploaded_private", publication_id=publication_id)
        return lambda db: {"publication": publication_id, "status": "uploaded_private"}

    def commit(db):
        current = publication(db, publication_id)
        if current["status"] == "published":
            return {"publication": publication_id, "status": "published"}
        assert_video(db, store.config, current["version_id"], approved=True)
        if current["status"] != "scheduled":
            raise RuleError("Publication is no longer scheduled")
        db.execute("UPDATE publications SET status='simulated' WHERE id=?", (publication_id,))
        event(db, "publication.simulated", publication_id=publication_id)
        return {"publication": publication_id, "status": "simulated"}
    return commit


def confirm_published(db, config, publication_id, external_id, when):
    item = publication(db, publication_id)
    if item["status"] not in {"simulated", "scheduled", "uncertain", "uploaded_private"}:
        raise RuleError("This publication cannot receive a new receipt")
    external_id = channels.external_identifier(item["platform"], clean(external_id, "Platform ID", 100))
    if item["external_id"] and item["external_id"] != external_id:
        raise RuleError("The platform ID does not match the recorded upload")
    if db.execute("SELECT 1 FROM publications WHERE id!=? AND platform=? AND external_id=?",
                  (publication_id, item["platform"], external_id)).fetchone():
        raise RuleError("The platform ID is already recorded")
    try:
        instant = datetime.fromisoformat(when)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=ZoneInfo(config.timezone))
        if instant.timestamp() > time.time() + 60:
            raise ValueError
    except (ValueError, TypeError):
        raise RuleError("Enter a valid historical publication date and time") from None
    assert_video(db, config, item["version_id"], approved=True)
    db.execute("UPDATE publications SET status='published',external_id=?,published=? WHERE id=?",
               (external_id, instant.timestamp(), publication_id))
    db.execute("UPDATE jobs SET status='completed',token=NULL,lease_until=NULL WHERE id=? AND status IN ('queued','paused')",
               (item["job_id"],))
    event(db, "publication.receipt", publication_id=publication_id)


def abandon_upload(db, publication_id, reason):
    item = publication(db, publication_id)
    if item["status"] != "uncertain":
        raise RuleError("Only an uncertain upload can be reconciled this way")
    if db.execute("SELECT status FROM jobs WHERE id=?", (item["job_id"],)).fetchone()[0] == "running":
        raise RuleError("Wait for the upload worker to finish or its lease to expire")
    reason = clean(reason, "Reconciliation reason", 1200)
    db.execute("UPDATE publications SET status='abandoned' WHERE id=?", (publication_id,))
    db.execute("INSERT INTO publication_notes(publication,created,note) VALUES(?,?,?)",
               (publication_id, time.time(), reason))
    event(db, "publication.reconciled_without_receipt", publication_id=publication_id)


def comment_proposal(db, publication_id, external_id, text, reply=""):
    item = publication(db, publication_id)
    if item["status"] != "published":
        raise RuleError("Record the published video before drafting replies")
    external_id = clean(external_id, "Comment ID", 110)
    text = clean(text, "Comment", 1500)
    title = item["package"]["topic"]
    default = f"Thanks for watching our short on {title.lower()}."
    if "?" in text:
        default += " Which part would you like us to show in more detail?"
    draft = clean(reply, "Reply", 1000) if reply.strip() else default
    return propose(db, "comment", f"{publication_id}:{external_id}", {
        "publication": publication_id, "comment_id": external_id, "comment": text, "reply": draft,
        "platform": item["platform"],
    })


def record_metrics(db, publication_id, collected, source, values):
    item = publication(db, publication_id)
    if item["status"] != "published":
        raise RuleError("Record a publication receipt before recording performance")
    try:
        day = date.fromisoformat(collected)
    except (TypeError, ValueError):
        raise RuleError("Use an ISO collection date") from None
    if day > date.today() + timedelta(days=1):
        raise RuleError("Collection day cannot be in the future")
    data = {}
    for key in METRICS:
        value = values.get(key)
        if key in {"watch_seconds", "retention_pct"}:
            if value in (None, ""):
                data[key] = None
                continue
            try:
                result = Decimal(str(value))
                if not result.is_finite() or not 0 <= result <= 10**14:
                    raise InvalidOperation
            except InvalidOperation:
                raise RuleError(f"Enter a valid {key.replace('_', ' ')} value") from None
            data[key] = float(result)
        else:
            data[key] = integer(value, key.replace("_", " ").capitalize(),
                                minimum=-(10**12) if key == "follower_growth" else 0, optional=True)
    db.execute("""INSERT INTO metrics(publication,collected,source,data) VALUES(?,?,?,?)
                  ON CONFLICT(publication,collected,source) DO UPDATE SET data=excluded.data""",
               (publication_id, day.isoformat(), clean(source, "Metric source"), encode(data)))
    return data


def latest_metrics(db, platform=None, start=None, end=None):
    query = """SELECT m.*,p.platform,p.package,p.published,p.project FROM metrics m
               JOIN publications p ON p.id=m.publication WHERE p.status='published'
               AND (? IS NULL OR p.platform=?) AND (? IS NULL OR m.collected>=?)
               AND (? IS NULL OR m.collected<=?) ORDER BY m.collected DESC,m.id DESC"""
    result = {}
    for row in db.execute(query, (platform, platform, start, start, end, end)):
        result.setdefault(row["publication"], {**dict(row), "package": decode(row["package"]), "data": decode(row["data"])})
    return list(result.values())


def weekly_report(db, config, day=None, *, previous=False):
    zone = ZoneInfo(config.timezone)
    day = day or datetime.now(zone).date()
    start = day - timedelta(days=day.weekday())
    if previous:
        start -= timedelta(days=7)
    end = min(day, start + timedelta(days=6))
    snapshots = latest_metrics(db, start=start.isoformat(), end=end.isoformat())
    groups = {}
    for row in snapshots:
        hour = datetime.fromtimestamp(row["published"], zone).strftime("%H:00")
        for field, value in (("topic", row["package"]["topic"]), ("format", row["package"]["format"]),
                             ("hook", row["package"]["hook"]), ("hour", hour)):
            groups.setdefault((row["platform"], field, value), []).append(row["data"])
    stats = []
    for (platform, field, value), items in sorted(groups.items()):
        metrics = {}
        for key in METRICS:
            available = [i[key] for i in items if i[key] is not None]
            metrics[key] = {"median": median(available) if available else None, "missing": len(items) - len(available)}
        stats.append({"platform": platform, "dimension": field, "value": value, "sample": len(items), "metrics": metrics})
    estimates = db.execute("""SELECT coalesce(sum(actual),0),coalesce(sum(CASE WHEN actual IS NULL THEN estimate ELSE 0 END),0)
                              FROM expenses WHERE day BETWEEN ? AND ?""", (start.isoformat(), end.isoformat())).fetchone()
    return propose(db, "performance", start.isoformat(), {
        "from": start.isoformat(), "through": end.isoformat(), "distinct_videos": len(snapshots),
        "confirmed_cost_microusd": estimates[0], "unsettled_cost_microusd": estimates[1],
        "groups": stats, "notes": "Latest metric snapshot per video, descriptive medians within each platform.",
        "recommendation": ("Compare hooks within one platform and test one change at a time." if snapshots else
                           "Collect platform snapshots before proposing a performance-driven change."),
    })


def metrics_job(store, job):
    publication_id, day = job.payload["publication"], job.payload["day"]
    with store.connection() as db:
        checkpoint(db, job)
        item = publication(db, publication_id)
    zone = ZoneInfo(store.config.timezone)
    first = datetime.fromtimestamp(item["published"], zone).date().isoformat()
    try:
        values = channels.owned_metrics(item["platform"], item["external_id"], first, day)
    except (URLError, TimeoutError) as exc:
        if getattr(exc, "code", 500) in {400, 401, 403, 404}:
            raise RuleError("Platform metrics access was rejected. Check the account's read scopes.") from exc
        raise
    return lambda db: record_metrics(db, publication_id, day, "Official API", values)


def report_job(store, job):
    return lambda db: {"proposal": weekly_report(db, store.config, date.fromisoformat(job.payload["day"]), previous=True)}


def tick(store):
    now = datetime.now(ZoneInfo(store.config.timezone))
    day = now.date().isoformat()
    with store.tx() as db:
        if setting(db, "stop", False) or setting(db, "pause", False):
            return
        if setting(db, "daily_production", False):
            strategy = require_current_strategy(db)
            if strategy and strategy["data"]["week"] == (now.date() - timedelta(days=now.weekday())).isoformat():
                db.execute("SAVEPOINT daily_production")
                try:
                    start_project(db, store.config, now=now.date())
                except RuleError as exc:
                    db.execute("ROLLBACK TO daily_production")
                    reason = str(exc)
                    logged = db.execute("""SELECT 1 FROM events WHERE name='production.blocked'
                                           AND json_extract(detail,'$.day')=?
                                           AND json_extract(detail,'$.reason')=? LIMIT 1""", (day, reason)).fetchone()
                    if not logged:
                        event(db, "production.blocked", day=day, reason=reason)
                db.execute("RELEASE daily_production")
        if setting(db, "collect_metrics", False):
            for item in db.execute("SELECT id,platform FROM publications WHERE status='published'").fetchall():
                if channels.configured_metrics(item["platform"]):
                    enqueue(db, "metrics", f"metrics:{item['id']}:{day}", {"publication": item["id"], "day": day})
        if setting(db, "weekly_reports", False):
            monday = (now.date() - timedelta(days=now.weekday())).isoformat()
            enqueue(db, "report", "report:" + monday, {"day": monday})


def require_current_strategy(db):
    try:
        strategy = require_approved(db, "strategy")
    except RuleError:
        return None
    return strategy if all(by_id(db, strategy["data"][k])["status"] == "approved"
                           for k in ("niche_id", "brand_id")) else None


def expense_proposal(db, operation, actual, reason):
    row = db.execute("SELECT * FROM expenses WHERE operation=?", (operation,)).fetchone()
    if not row or row["status"] not in {"reserved", "uncertain"}:
        raise RuleError("Choose an unsettled cost record")
    if row["status"] == "reserved" and row["at"] > time.time() - 300:
        raise RuleError("Wait for the provider call to settle")
    amount = integer(actual, "Verified cost")
    return propose(db, "expense", operation, {
        "operation": operation, "actual": amount, "reason": clean(reason, "Reconciliation evidence"),
    })


def approve_expense(db, data):
    settle(db, data["operation"], data["actual"], {"evidence": data["reason"], "reconciled_by_operator": True})
