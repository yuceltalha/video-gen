"""Versioned interchange. Imported assertions never authorize workflow actions."""
from hashlib import sha256
import json
import math
import re
import time

from .db import RuleError, decode, encode, event
from .editorial import clean, integer, source_url
from .studio import BRAND_DEFAULTS, PRESETS, save_preset, speech_rate, upsert_topic


LIMIT = 4_000_000
PLATFORMS = {"instagram", "youtube", "tiktok"}
RESOLUTIONS = ([720, 1280], [1080, 1920])


def fail(path, detail):
    raise RuleError(f"{path}: {detail}")


def obj(value, path, required=(), optional=()):
    if not isinstance(value, dict):
        fail(path, "JSON nesnesi olmalı.")
    unknown = value.keys() - set(required) - set(optional)
    missing = set(required) - value.keys()
    if unknown or missing:
        fail(path, f"Eksik alanlar: {', '.join(sorted(missing)) or '—'}. Bilinmeyen alanlar: {', '.join(sorted(unknown)) or '—'}.")
    return value


def array(value, path, maximum, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        fail(path, f"{minimum}–{maximum} öğeli bir liste olmalı.")
    return value


def nullable(value, path, limit):
    if value is not None:
        clean(value, path, limit)


def key(value, path):
    if type(value) is int and 0 < value <= 10**12:
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", value):
        return value
    fail(path, "Geçersiz kalıcı kimlik.")


def identity(value):
    return " ".join(value.strip().casefold().split())


def json_input(raw):
    if not raw or len(raw) > LIMIT:
        raise RuleError("JSON dosyası 1 bayt ile 4 MB arasında olmalı.")

    def unique_pairs(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError(f"Yinelenen JSON alanı: {name}")
            result[name] = value
        return result

    def invalid_number(value):
        raise ValueError(f"Geçersiz JSON sayısı: {value}")

    try:
        def finite_float(value):
            number = float(value)
            return number if math.isfinite(number) else invalid_number(value)

        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs,
                          parse_constant=invalid_number, parse_float=finite_float)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise RuleError(f"Geçersiz UTF-8 JSON: {exc}") from exc


def validate_production(value, path):
    required = ("voice", "visual_style", "aspect_ratio", "resolution", "fps", "background_music",
                "video_path", "subtitle_path")
    p = obj(value, path, required, ("preset", "speed", "music_asset_id"))
    clean(p["voice"], path + ".voice", 130)
    clean(p["visual_style"], path + ".visual_style", 250)
    nullable(p["background_music"], path + ".background_music", 250)
    for field in ("video_path", "subtitle_path"):
        nullable(p[field], path + "." + field, 1000)
    resolution = array(p["resolution"], path + ".resolution", 2, 2)
    if (p["aspect_ratio"] != "9:16" or resolution not in RESOLUTIONS
            or any(type(dimension) is not int for dimension in resolution)
            or type(p["fps"]) is not int or p["fps"] != 30):
        fail(path, "Desteklenen biçimler 720×1280 veya 1080×1920, 9:16, 30 FPS.")
    if "preset" in p and (not isinstance(p["preset"], str) or p["preset"] not in PRESETS):
        fail(path + ".preset", "Bilinmeyen üretim ön ayarı.")
    if "speed" in p:
        if type(p["speed"]) not in {int, float}:
            fail(path + ".speed", "JSON sayısı olmalı.")
        speech_rate(p["speed"])
    if p.get("music_asset_id") is not None:
        key(p["music_asset_id"], path + ".music_asset_id")


def validate_record(record, path):
    required = ("id", "status", "topic", "hook", "category", "language", "target_duration_seconds",
                "scenes", "source_research_targets", "fact_check_status", "final_video_approval",
                "publication", "production", "metrics")
    obj(record, path, required, ("priority", "costs", "approvals"))
    key(record["id"], path + ".id")
    for field, length in (("topic", 100), ("hook", 350), ("category", 250), ("status", 80),
                          ("fact_check_status", 80), ("final_video_approval", 80)):
        clean(record[field], path + "." + field, length)
    if record["language"] not in ("en", "en-US", "en-GB"):
        fail(path + ".language", "İngilizce dil kodu bekleniyor.")
    if type(record["target_duration_seconds"]) is not int:
        fail(path + ".target_duration_seconds", "Tam sayı olmalı.")
    integer(record["target_duration_seconds"], path + ".target_duration_seconds", 5, 90)
    if "priority" in record:
        if type(record["priority"]) is not int:
            fail(path + ".priority", "Tam sayı olmalı.")
        integer(record["priority"], path + ".priority", 0, 10)
    for target in array(record["source_research_targets"], path + ".source_research_targets", 30):
        clean(target, path + ".source_research_targets", 350)
    for i, scene in enumerate(array(record["scenes"], path + ".scenes", 5, 2), 1):
        scene_path = f"{path}.scenes[{i}]"
        obj(scene, scene_path, ("title", "script", "caption", "visual_prompt", "asset_search_terms",
                               "visual_id", "audio_id", "claims"))
        for field, size in (("title", 80), ("script", 350), ("caption", 350),
                            ("visual_prompt", 350), ("asset_search_terms", 120)):
            clean(scene[field], f"{scene_path}.{field}", size)
        for field in ("visual_id", "audio_id"):
            if scene[field] is not None:
                key(scene[field], f"{scene_path}.{field}")
        for claim in array(scene["claims"], scene_path + ".claims", 5):
            obj(claim, scene_path + ".claims", ("claim", "url", "excerpt", "status"))
            clean(claim["claim"], scene_path + ".claim", 350)
            clean(claim["status"], scene_path + ".claim.status", 80)
            if claim["url"] is not None:
                source_url(claim["url"])
            nullable(claim["excerpt"], scene_path + ".claim.excerpt", 1000)
    validate_production(record["production"], path + ".production")
    pub = obj(record["publication"], path + ".publication", ("status", "platforms", "caption", "hashtags", "external_ids"))
    clean(pub["status"], path + ".publication.status", 80)
    nullable(pub["caption"], path + ".publication.caption", 2400)
    for platform in array(pub["platforms"], path + ".publication.platforms", 3):
        if not isinstance(platform, str) or platform not in PLATFORMS:
            fail(path + ".publication.platforms", "Bilinmeyen platform.")
    for tag in array(pub["hashtags"], path + ".publication.hashtags", 30):
        clean(tag, path + ".publication.hashtags", 80)
    for platform, external_id in obj(pub["external_ids"], path + ".publication.external_ids", optional=PLATFORMS).items():
        clean(external_id, path + ".publication.external_ids." + platform, 150)
    if record["metrics"] is not None and not isinstance(record["metrics"], (dict, list)):
        fail(path + ".metrics", "Nesne, liste veya null olmalı.")
    for name in ("costs", "approvals"):
        if name in record:
            for row in array(record[name], path + "." + name, 500):
                if not isinstance(row, dict):
                    fail(path + "." + name, "Kayıtlar JSON nesnesi olmalı.")
    encode(record)
    return record


def validate_bundle(raw):
    data = obj(json_input(raw), "Belge", ("schema_version", "purpose", "brand", "defaults", "videos"),
               ("assets", "history", "sqlite"))
    if data["schema_version"] != "1.0":
        fail("schema_version", "Desteklenen sürüm 1.0.")
    if "sqlite" in data and not isinstance(data["sqlite"], dict):
        fail("sqlite", "Anlık görüntü bir JSON nesnesi olmalı.")
    clean(data["purpose"], "purpose", 500)
    brand = obj(data["brand"], "brand", ("name", "niche", "audience", "tone", "voice", "accent", "rules"))
    for field, size in (("name", 48), ("niche", 100), ("audience", 300), ("tone", 100), ("voice", 130), ("rules", 1400)):
        clean(brand[field], f"brand.{field}", size)
    if not isinstance(brand["accent"], str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", brand["accent"]):
        fail("brand.accent", "Geçerli renk kodu gerekli.")
    defaults = obj(data["defaults"], "defaults", ("language", "duration_seconds_range",
                   "human_approval_required", "auto_publish", "source_policy", "asset_policy"))
    if defaults["language"] not in ("en", "en-US", "en-GB") or type(defaults["auto_publish"]) is not bool:
        fail("defaults", "İngilizce dil kodu ve bir boolean auto_publish değeri gerekli.")
    lengths = array(defaults["duration_seconds_range"], "defaults.duration_seconds_range", 2, 2)
    if any(type(n) is not int for n in lengths) or not 5 <= lengths[0] <= lengths[1] <= 90:
        fail("defaults.duration_seconds_range", "5–90 arasında artan tam sayılar gerekli.")
    for field in ("source_policy", "asset_policy"):
        clean(defaults[field], f"defaults.{field}", 1000)
    for entry in array(defaults["human_approval_required"], "defaults.human_approval_required", 30):
        clean(entry, "defaults.human_approval_required", 80)
    seen_ids, seen_topics = set(), set()
    for n, record in enumerate(array(data["videos"], "videos", 500), 1):
        path = f"videos[{n}]"
        validate_record(record, path)
        external_id = key(record["id"], path + ".id")
        topic = identity(record["topic"])
        if external_id in seen_ids or topic in seen_topics:
            fail(path, "Yinelenen video kimliği veya konu.")
        seen_ids.add(external_id)
        seen_topics.add(topic)
    seen_assets = set()
    for asset in array(data.get("assets", []), "assets", 1500):
        obj(asset, "assets", ("id", "kind", "sha256", "source", "license"))
        asset_key = key(asset["id"], "assets.id")
        if asset_key in seen_assets or asset["kind"] not in ("visual", "audio", "music"):
            fail("assets", "Yinelenen medya kimliği veya geçersiz tür.")
        seen_assets.add(asset_key)
        if not isinstance(asset["sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", asset["sha256"]):
            fail("assets.sha256", "64 haneli SHA-256 gerekli.")
        clean(asset["source"], "assets.source")
        clean(asset["license"], "assets.license")
    history = data.get("history", {})
    if not isinstance(history, dict) or not history.keys() <= seen_ids:
        fail("history", "Geçmiş yalnızca bu belgedeki video kimliklerini içermeli.")
    for external_id, revisions in history.items():
        for record in array(revisions, f"history.{external_id}", 500):
            validate_record(record, f"history.{external_id}")
            if key(record["id"], "history.id") != external_id:
                fail("history.id", "Geçmişteki video kimliği eşleşmiyor.")
    return data


def latest(db, topic_id):
    row = db.execute("""SELECT v.* FROM backlog_revisions v JOIN backlog_records r USING(external_id)
                        WHERE r.topic_id=? ORDER BY v.number DESC LIMIT 1""", (topic_id,)).fetchone()
    return {**dict(row), "data": decode(row["data"])} if row else None


def checksum(data):
    return sha256(encode(data).encode()).hexdigest()


def asset_requirements(record):
    for scene in record["scenes"]:
        yield scene["visual_id"], "visual"
        yield scene["audio_id"], "audio"
    yield record["production"].get("music_asset_id"), "music"


def asset_descriptor(db, reference, kind):
    asset_key = key(reference, "Medya kimliği")
    row = db.execute("SELECT data FROM backlog_assets WHERE asset_key=?", (asset_key,)).fetchone()
    if not row or decode(row["data"])["kind"] != kind:
        raise RuleError(f"{asset_key} için {kind} türünde bir medya bildirimi gerekli.")
    return decode(row["data"])


def save_record(db, record, *, expected=None, history=()):
    external_id = key(record["id"], "id")
    for reference, kind in asset_requirements(record):
        if reference is not None:
            asset_descriptor(db, reference, kind)
    existing = db.execute("SELECT topic_id FROM backlog_records WHERE external_id=?", (external_id,)).fetchone()
    digest = checksum(record)
    if existing:
        topic_id = existing["topic_id"]
        previous = latest(db, topic_id)
        if expected is not None and previous["id"] != expected:
            raise RuleError("Bu taslak değişti. Sayfayı yenile ve yeniden dene.")
        if previous["digest"] == digest or (expected is None and db.execute(
            "SELECT 1 FROM backlog_revisions WHERE external_id=? AND digest=?", (external_id, digest)
        ).fetchone()):
            return False
        number = previous["number"] + 1
    else:
        target = db.execute("SELECT id FROM topic_backlog WHERE topic_key=?", (identity(record["topic"]),)).fetchone()
        if target:
            topic_id = target["id"]
            if db.execute("SELECT 1 FROM backlog_records WHERE topic_id=?", (topic_id,)).fetchone():
                raise RuleError(f"{record['topic']} başka bir video kimliğiyle kayıtlı.")
        else:
            topic_id = upsert_topic(db, record["topic"], record["hook"], record.get("priority", 0))["id"]
        db.execute("INSERT INTO backlog_records VALUES (?,?)", (external_id, topic_id))
        number = 1
        for historical in history:
            for reference, kind in asset_requirements(historical):
                if reference is not None:
                    asset_descriptor(db, reference, kind)
            db.execute("INSERT INTO backlog_revisions(external_id,number,digest,data,created) VALUES (?,?,?,?,?)",
                       (external_id, number, checksum(historical), encode(historical), time.time()))
            number += 1
    conflict = db.execute("SELECT 1 FROM topic_backlog WHERE topic_key=? AND id!=?",
                          (identity(record["topic"]), topic_id)).fetchone()
    if conflict:
        raise RuleError(f"{record['topic']} başka bir konu kaydıyla çakışıyor.")
    db.execute("""UPDATE topic_backlog SET topic=?,topic_key=?,brief=?,priority=coalesce(?,priority)
                  WHERE id=?""", (record["topic"], identity(record["topic"]), record["hook"],
                                  record.get("priority"), topic_id))
    db.execute("INSERT INTO backlog_revisions(external_id,number,digest,data,created) VALUES (?,?,?,?,?)",
               (external_id, number, digest, encode(record), time.time()))
    if number > 1:
        db.execute("UPDATE topic_backlog SET status='ready' WHERE id=? AND status='selected'", (topic_id,))
    return True


def import_bundle(db, raw):
    data = validate_bundle(raw)
    manifest = {name: data[name] for name in ("schema_version", "purpose", "brand", "defaults")}
    added = db.execute("""INSERT INTO backlog_documents(digest,data,imported) VALUES (?,?,?)
                         ON CONFLICT(digest) DO NOTHING RETURNING id""",
                      (checksum(manifest), encode(manifest), time.time())).fetchone()
    if added:
        brand = data["brand"]
        fields = {**BRAND_DEFAULTS, **{k: brand[k] for k in ("name", "tone", "voice", "rules", "accent")},
                  "interest": brand["niche"], "audience": brand["audience"]}
        # Keep edited presets. The import is a suggestion until submitted for review.
        if not db.execute("SELECT 1 FROM brand_presets WHERE name=?", (brand["name"],)).fetchone():
            save_preset(db, brand["name"], fields)
    for asset in data.get("assets", []):
        asset_key = key(asset["id"], "assets.id")
        previous = db.execute("SELECT data FROM backlog_assets WHERE asset_key=?", (asset_key,)).fetchone()
        if previous and decode(previous["data"]) != asset:
            raise RuleError(f"Medya kimliği {asset_key} farklı bir dosyaya ait.")
        db.execute("INSERT OR IGNORE INTO backlog_assets VALUES (?,?)", (asset_key, encode(asset)))
    changed = sum(save_record(db, record, history=data.get("history", {}).get(key(record["id"], "id"), ()))
                  for record in data["videos"])
    if changed:
        event(db, "backlog.imported", changed=changed, total=len(data["videos"]))
    return changed


def local_asset(db, descriptor):
    matches = db.execute("""SELECT id FROM assets WHERE kind=? AND sha256=? AND source=? AND license=?
                           ORDER BY id LIMIT 1""", tuple(descriptor[k] for k in ("kind", "sha256", "source", "license"))).fetchone()
    if not matches:
        raise RuleError(f"{descriptor['id']} medyasını aynı kaynak, lisans ve dosya özetiyle stüdyoya yükle.")
    return matches["id"]


def production_plan(db, imported, brand):
    record = imported["data"]
    production = record["production"]
    if brand["voice"] != production["voice"] or ("speed" in production and
            speech_rate(production["speed"]) != brand.get("speed", 1.0)):
        raise RuleError("İçe aktarılan anlatıcı ve hız için marka kimliğini ve ardından stratejiyi onayla.")
    plan = {"preset": production.get("preset", "explainer"), "resolution": production["resolution"],
            "fps": production["fps"], "target_duration_seconds": record["target_duration_seconds"],
            "visual_style": production["visual_style"], "background_music": production["background_music"],
            "publication_caption": record["publication"]["caption"], "hashtags": record["publication"]["hashtags"],
            "platforms": record["publication"]["platforms"]}
    if production.get("music_asset_id") is not None:
        plan["music_id"] = local_asset(db, asset_descriptor(db, production["music_asset_id"], "music"))
    scenes = []
    for raw in record["scenes"]:
        scene = {**raw, "visual_query": raw["asset_search_terms"]}
        for field, kind in (("visual_id", "visual"), ("audio_id", "audio")):
            if raw[field] is not None:
                scene[field] = local_asset(db, asset_descriptor(db, raw[field], kind))
        scenes.append(scene)
    return plan, scenes


def export_bundle(db, *, include_runtime=True):
    manifest = db.execute("SELECT data FROM backlog_documents ORDER BY id DESC LIMIT 1").fetchone()
    if not manifest:
        raise RuleError("Henüz bir stüdyo JSON belgesi içe aktarılmadı.")

    def rows(sql, *params, json_fields=()):
        return [{key: (decode(value) if key in json_fields and value is not None else value)
                 for key, value in dict(row).items()} for row in db.execute(sql, params)]

    videos, records, asset_ids, histories = [], [], set(), {}
    for item in rows("""SELECT t.* FROM topic_backlog t JOIN backlog_records r ON r.topic_id=t.id ORDER BY t.id"""):
        current = latest(db, item["id"])
        videos.append(current["data"])
        history = rows("SELECT * FROM backlog_revisions WHERE external_id=? ORDER BY number",
                       current["external_id"], json_fields=("data",))
        if len(history) > 1:
            histories[current["external_id"]] = [entry["data"] for entry in history[:-1]]
        if not include_runtime:
            continue
        projects = rows("""SELECT p.*, b.revision_id,o.options FROM backlog_projects b JOIN projects p ON p.id=b.project_id
                           JOIN project_options o ON o.project_id=p.id JOIN backlog_revisions r ON r.id=b.revision_id
                           WHERE r.external_id=? ORDER BY p.id""", current["external_id"], json_fields=("options",))
        for project in projects:
            project_id = project["id"]
            project["cuts"] = rows("SELECT * FROM cuts WHERE project=? ORDER BY revision", project_id, json_fields=("scenes",))
            for cut in project["cuts"]:
                asset_ids.update(scene[field] for scene in cut["scenes"] for field in ("visual_id", "audio_id")
                                 if scene.get(field) is not None)
            if project["options"].get("music_id") is not None:
                asset_ids.add(project["options"]["music_id"])
            project["approvals"] = rows("""SELECT * FROM versions WHERE (kind IN ('facts','video') AND scope=?)
                                           OR id IN (?,?) OR id=(SELECT json_extract(data,'$.niche_id')
                                           FROM versions WHERE id=?) ORDER BY id""", str(project_id), project["brand_id"],
                                        project["strategy_id"],
                                        project["strategy_id"], json_fields=("data",))
            for version in project["approvals"]:
                version["decisions"] = rows("SELECT * FROM decisions WHERE version_id=? ORDER BY id", version["id"])
            jobs = rows("""SELECT * FROM jobs WHERE json_extract(payload,'$.project')=? OR
                           json_extract(payload,'$.publication') IN (SELECT id FROM publications WHERE project=?)
                           ORDER BY id""", project_id, project_id, json_fields=("payload", "result"))
            for job in jobs:
                job.pop("token", None)
            project["jobs"] = jobs
            project["costs"] = rows("""SELECT * FROM expenses WHERE operation=? OR operation LIKE ? OR operation IN
                                        (SELECT 'claude:'||id FROM jobs WHERE kind='script'
                                         AND json_extract(payload,'$.project')=?) ORDER BY id""",
                                      f"script:{project_id}", f"render:{project_id}:%", project_id, json_fields=("usage",))
            project["publications"] = rows("SELECT * FROM publications WHERE project=? ORDER BY id", project_id,
                                           json_fields=("package",))
            for publication in project["publications"]:
                publication["metrics"] = rows("SELECT * FROM metrics WHERE publication=? ORDER BY id",
                                               publication["id"], json_fields=("data",))
                publication["notes"] = rows("SELECT * FROM publication_notes WHERE publication=? ORDER BY created",
                                             publication["id"])
                publication["postiz_drafts"] = rows("SELECT * FROM postiz_drafts WHERE publication=?",
                                                     publication["id"])
        records.append({"external_id": current["external_id"], "topic": item, "revisions": history, "projects": projects})
    bundle = {**decode(manifest["data"]), "videos": videos,
              "assets": [decode(row["data"]) for row in db.execute("SELECT data FROM backlog_assets ORDER BY asset_key")]}
    if histories:
        bundle["history"] = histories
    if include_runtime:
        preferences = rows("""SELECT * FROM settings WHERE key IN (
                           'production_preset','music_id','use_backlog','preferred_text_provider',
                           'preferred_text_model','budget','daily_production','auto_platforms','pause','stop')
                           ORDER BY key""", json_fields=("value",))
        bundle["sqlite"] = {"records": records, "settings": {item["key"]: item["value"] for item in preferences},
                            "assets": [asset for asset in rows("SELECT * FROM assets ORDER BY id")
                                       if asset["id"] in asset_ids]}
    return bundle
