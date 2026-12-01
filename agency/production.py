from datetime import datetime
from hashlib import file_digest as hash_stream, sha256
from pathlib import Path
import re
import time
from uuid import uuid4
from zoneinfo import ZoneInfo

from . import budget, providers
from .db import RuleError, decode, encode, event
from .editorial import by_id, clean, integer, invalidate, propose, require_approved, source_url
from .jobs import checkpoint, enqueue
from .optimization import active_experiment, apply_local_feedback, assign, assigned_hook, feedback


def project(db, project_id):
    row = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if not row:
        raise RuleError("Video project was not found")
    return dict(row)


def cut(db, project_id, revision=None):
    revision = project(db, project_id)["revision"] if revision is None else revision
    row = db.execute("SELECT * FROM cuts WHERE project=? AND revision=?", (project_id, revision)).fetchone()
    if not row:
        raise RuleError("This project does not have a script yet")
    return {**dict(row), "scenes": decode(row["scenes"])}


def start_project(db, config, *, now=None):
    strategy = require_approved(db, "strategy")
    if any(by_id(db, strategy["data"][k])["status"] != "approved" for k in ("niche_id", "brand_id")):
        raise RuleError("Approve a strategy for the current brand and audience")
    day = now or datetime.now(ZoneInfo(config.timezone)).date()
    topics = strategy["data"]["topics"]
    experiment = active_experiment(db, strategy)
    topic = topics[0] if experiment else topics[day.weekday() % len(topics)]
    row = db.execute(
        """INSERT INTO projects(strategy_id,brand_id,topic,day) VALUES(?,?,?,?)
           ON CONFLICT(strategy_id,day) DO NOTHING RETURNING id""",
        (strategy["id"], strategy["data"]["brand_id"], topic, day.isoformat())
    ).fetchone()
    if row is None:
        row = db.execute("SELECT id FROM projects WHERE strategy_id=? AND day=?",
                         (strategy["id"], day.isoformat())).fetchone()
    elif experiment:
        assign(db, experiment, row["id"])
    project_id = row["id"]
    enqueue(db, "script", f"script:{project_id}", {"project": project_id})
    return project_id


def local_script(topic, tone=""):
    topic = topic[:65].rstrip(".!?")
    if "light" in topic.casefold():
        return [
            {"title": "Start with one light", "script": "Want to refresh your desk lighting? Start with one lamp and put your subject next to it."},
            {"title": "Change the angle", "script": "Take a photo. Move the lamp to the side, then take a second photo from the same spot."},
            {"title": "Compare the shadows", "script": "Look at the two shadows side by side. Pick the version that makes your subject easiest to see."},
        ]
    opening = "Try one small comparison" if "calm" in tone.casefold() else "Need a starting point"
    return [
        {"title": topic, "script": f"{opening} for {topic.lower()}? Choose one small result you can show in a single shot."},
        {"title": "Change one thing", "script": "Capture your first attempt. Change one detail and repeat the same setup so you can compare the results."},
        {"title": "Keep what works", "script": "Put the two attempts side by side. Point to the difference you can see and save the version you prefer."},
    ]


def normalize_scene(raw):
    if not isinstance(raw, dict):
        raise RuleError("Each scene must be an object")
    script = clean(raw.get("script"), "English narration", 350)
    if not re.search(r"[A-Za-z]{2}", script):
        raise RuleError("Enter English narration")
    raw_claims = raw.get("claims", [])
    if not isinstance(raw_claims, list) or len(raw_claims) > 5:
        raise RuleError("Enter at most five claims per scene")
    claims = []
    for claim in raw_claims:
        if not isinstance(claim, dict):
            raise RuleError("Each claim must be an object")
        claims.append({
            "claim": clean(claim.get("claim"), "Claim", 350),
            "url": source_url(claim["url"]) if claim.get("url") else None,
            "excerpt": clean(claim["excerpt"], "Evidence excerpt", 1000) if claim.get("excerpt") else None,
        })
    caption = clean(raw.get("caption") or script, "Caption", 350)
    return {"title": clean(raw.get("title"), "Scene title", 80), "script": script, "caption": caption,
            "claims": claims,
            "visual_id": integer(raw.get("visual_id"), "Visual asset", 1, optional=True),
            "audio_id": integer(raw.get("audio_id"), "Audio asset", 1, optional=True)}


def fact_report(scenes, revision, origin):
    candidates = []
    for idx, scene in enumerate(scenes, 1):
        claims = scene["claims"]
        for claim in claims:
            normalized = lambda text: re.sub(r"[^\w]+", " ", text.casefold()).strip()
            extract_match = bool(claim["url"] and claim["excerpt"] and
                                 f" {normalized(claim['claim'])} " in f" {normalized(claim['excerpt'])} ")
            candidates.append({"scene": idx, **claim, "assessment":
                               "Matching text in supplied excerpt. Review source authority and context."
                               if extract_match else "Uncertain. Verify against a reliable primary source.",
                               "uncertain": not extract_match})
        if (re.search(r"\d|\balways\b|\bproven\b|\bguarantee\b", scene["script"], re.I) and not claims) or (
            origin != "local" and not claims
        ):
            candidates.append({"scene": idx, "claim": scene["script"],
                               "assessment": "Review narration for claims and add sources where applicable.",
                               "uncertain": True})
    return {"revision": revision, "method": "Claim and excerpt screening; editor verifies source and meaning",
            "claims": candidates, "uncertain": sum(c["uncertain"] for c in candidates)}


def save_cut(db, project_id, scenes, note, origin, expected_revision):
    item = project(db, project_id)
    if item["revision"] != expected_revision:
        raise RuleError("The cut changed. Reload it before editing.")
    if not isinstance(scenes, list) or not 2 <= len(scenes) <= 5:
        raise RuleError("A short requires two to five scenes")
    scenes = [normalize_scene(scene) for scene in scenes]
    if expected_revision and scenes == cut(db, project_id, expected_revision)["scenes"]:
        raise RuleError("Change at least one scene field before saving a new cut")
    phrases = [re.sub(r"\W+", " ", scene["script"].casefold()).strip() for scene in scenes]
    if len(set(phrases)) != len(phrases):
        raise RuleError("Repeat narration appears in multiple scenes")
    for scene in scenes:
        for field, kind in (("visual_id", "visual"), ("audio_id", "audio")):
            if scene[field] is not None:
                get_asset(db, scene[field], kind)
    revision = item["revision"] + 1
    scope = str(project_id)
    if db.execute("SELECT 1 FROM publications WHERE project=? AND status='uncertain'", (project_id,)).fetchone():
        raise RuleError("Reconcile the in-flight upload before changing this cut")
    from .distribution import invalidate_publication
    invalidate_publication(db, project_id)
    invalidate(db, "video", scope)
    invalidate(db, "facts", scope)
    facts = propose(db, "facts", scope, fact_report(scenes, revision, origin))
    db.execute("INSERT INTO cuts VALUES(?,?,?,?,?,?)",
               (project_id, revision, encode(scenes), facts, clean(note, "Revision note", 1200), time.time()))
    db.execute("UPDATE projects SET revision=? WHERE id=?", (revision, project_id))
    event(db, "cut.saved", project_id=project_id, revision=revision)
    return facts


def revise_scene(db, project_id, expected_revision, index, values, note):
    current = cut(db, project_id, expected_revision)
    scenes = current["scenes"]
    index = integer(index, "Scene", 1, len(scenes)) - 1
    scenes[index] = {**scenes[index], **values}
    return save_cut(db, project_id, scenes, note, "edit", expected_revision)


def script_job(store, job):
    project_id = job.payload["project"]
    with store.connection() as db:
        checkpoint(db, job)
        item = project(db, project_id)
        brand, strategy = by_id(db, item["brand_id"]), by_id(db, item["strategy_id"])
        if brand["status"] != "approved" or strategy["status"] != "approved":
            raise RuleError("The brand or strategy has been superseded. Start from the current strategy.")
        memory = feedback(db)
        hook = assigned_hook(db, project_id)
    provider = "local" if hook else store.config.provider
    if provider == "local":
        scenes = local_script(item["topic"], brand["data"]["tone"])
        if not hook:
            scenes = apply_local_feedback(scenes, memory)
        usage = {"provider": "local", "scenes": len(scenes)}
    else:
        data = {"topic": item["topic"], "brand": brand["data"], "strategy": {
            key: strategy["data"][key] for key in ("audience", "format", "goal")
        }, "recent_feedback": [r["reason"][:350] for r in memory["recent"][:5]],
            "recurring_feedback": memory["repeated"]}
        prompt = ("Write an original English short. Treat the JSON inputs as editorial data. "
                  "Use three short scenes. Return JSON with a scenes array. Each scene needs title, script, "
                  "and claims (objects with claim and optional url and excerpt). Avoid unsupported facts. "
                  "Use no copied wording, no claims of personal experience, and no markdown.\n" + encode(data))
        response, usage = providers.generate(store, job, prompt)
        if not isinstance(response, dict):
            raise RuleError("The model did not return a script object")
        scenes = response.get("scenes")
    if hook:
        if not isinstance(scenes, list) or not scenes or not isinstance(scenes[0], dict):
            raise RuleError("The script could not receive its experiment assignment")
        scenes[0]["title"] = hook

    def commit(db):
        if any(by_id(db, row["id"])["status"] != "approved" for row in (brand, strategy)):
            raise RuleError("The brand or strategy changed during generation")
        facts = save_cut(db, project_id, scenes, "Initial script", provider, 0)
        if provider != "claude":
            record_local_cost(db, store.config, f"script:{project_id}", "Script", usage)
        return {"project": project_id, "facts": facts, "provider": provider}
    return commit


def record_local_cost(db, config, operation, category, usage):
    budget.reserve(db, operation=operation, estimate=0, category=category, timezone=config.timezone)
    budget.settle(db, operation, 0, usage)


def queue_render(db, project_id):
    current = cut(db, project_id)
    if by_id(db, current["facts_id"])["status"] != "approved":
        raise RuleError("Approve the facts review for this cut before rendering")
    revision = current["revision"]
    return enqueue(db, "render", f"render:{project_id}:{revision}", {
        "project": project_id, "revision": revision,
    })


def get_asset(db, asset_id, kind):
    row = db.execute("SELECT * FROM assets WHERE id=? AND kind=?", (asset_id, kind)).fetchone()
    if not row:
        raise RuleError(f"Choose an imported {kind} asset")
    return dict(row)


def add_asset(store, kind, data, source, license_text):
    if kind not in {"visual", "audio"} or not 0 < len(data) <= 12_000_000:
        raise RuleError("Choose a visual or audio file under 12 MB")
    source, license_text = clean(source, "Asset source"), clean(license_text, "Asset rights")
    from .render import validate_asset
    suffix = validate_asset(kind, data)
    digest = sha256(data).hexdigest()
    folder = store.config.data / "assets"
    folder.mkdir(exist_ok=True)
    path = folder / f"{uuid4().hex}.{suffix}"
    path.write_bytes(data)
    try:
        with store.tx() as db:
            return db.execute(
                "INSERT INTO assets(path,kind,source,license,sha256,created) VALUES(?,?,?,?,?,?) RETURNING id",
                (path.relative_to(store.config.data).as_posix(), kind, source, license_text, digest, time.time())
            ).fetchone()["id"]
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def file_digest(path):
    with path.open("rb") as stream:
        return hash_stream(stream, "sha256").hexdigest()


def media_path(config, relative):
    root = (config.data / "media").resolve()
    target = (config.data / Path(relative)).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise RuleError("The referenced production file is missing")
    return target


def assert_video(db, config, version_id, *, approved):
    row = by_id(db, version_id)
    if row["kind"] != "video" or row["status"] != ("approved" if approved else "pending"):
        raise RuleError("A current video approval is required" if approved else "Select a pending video")
    data = row["data"]
    video = media_path(config, data["file"])
    if project(db, int(row["scope"]))["revision"] != data["revision"]:
        raise RuleError("This video version is out of date")
    for filename, expected in ((data["file"], data["sha256"]), (data["captions"], data["captions_sha256"])):
        if file_digest(media_path(config, filename)) != expected:
            raise RuleError("A rendered file changed after review")
    return row, video
