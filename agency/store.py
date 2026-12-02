from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
DEFAULTS = {
    "language": "en", "narrator": "kokoro", "voice": "am_adam", "rate": 1.0,
    "resolution": "1080", "aspect": "9:16", "fps": 30, "subtitles": True, "gpu": "auto",
    "stock": "auto", "transition": "FadeIn", "music": "", "theme": "light",
    "fit": "cover", "motion": "zoom", "captions": "sentence", "music_gain": .12,
    "renderer": "moneyprinterturbo",
}
PORTABLE_SETTINGS = set(DEFAULTS) - {"theme", "music"}
SETTINGS_KEYS = set(DEFAULTS) | {"visuals"}


class StudioError(ValueError):
    pass


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def rows(db, sql, params=()):
    return [dict(row) for row in db.execute(sql, params)]


def table(db, name):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def text(value, label, limit, *, optional=False):
    if not isinstance(value, str):
        raise StudioError(f"{label} metin olmalı.")
    value = value.strip()
    if len(value) > limit or (not value and not optional) or "\x00" in value:
        raise StudioError(f"{label} için geçerli bir metin gir (en çok {limit} karakter).")
    return value


class Store:
    def __init__(self, data=None):
        self.data = Path(data or os.environ.get("AGENCY_DATA", ROOT / "data")).resolve()
        self.output = self.data / "output"
        self.output.mkdir(parents=True, exist_ok=True)
        self.db_file = self.data / "agency.sqlite3"
        with closing(sqlite3.connect(self.db_file, timeout=12, isolation_level=None)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(Path(__file__).with_name("studio_db.sql").read_text(encoding="utf-8"))
        with self.connection(write=True) as db:
            if not db.execute("SELECT 1 FROM studio_preferences WHERE name='migration_v1'").fetchone():
                migrate(db, self)
                db.execute("INSERT INTO studio_preferences VALUES('migration_v1','true')")
            if not db.execute("SELECT 1 FROM studio_preferences WHERE name='presets_v1'").fetchone():
                for name, options in (
                    ("Dikey kısa video", {"aspect": "9:16", "fit": "cover", "motion": "zoom"}),
                    ("Yatay anlatım", {"aspect": "16:9", "fit": "contain", "motion": "zoom"}),
                    ("Kare sosyal video", {"aspect": "1:1", "transition": "SlideIn", "captions": "word_by_word"}),
                ):
                    save_preset(db, name, {**DEFAULTS, **options})
                db.execute("INSERT INTO studio_preferences VALUES('presets_v1','true')")

    @contextmanager
    def connection(self, *, write=False):
        db = sqlite3.connect(self.db_file, timeout=12, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def path(self, relative):
        path = (self.data / relative).resolve()
        if not path.is_relative_to(self.data) or not path.is_file():
            raise StudioError("Dosya bulunamadı.")
        return path

    def relative(self, file):
        return Path(file).resolve().relative_to(self.data).as_posix()


def preferences(db):
    item = db.execute("SELECT value FROM studio_preferences WHERE name='studio'").fetchone()
    return {**DEFAULTS, **supported_settings(json.loads(item["value"]) if item else {})}


def supported_settings(values):
    values = {key: value for key, value in values.items() if key in SETTINGS_KEYS}
    if values.get("narrator", "kokoro") not in ("kokoro", "chatterbox"):
        values.update(narrator="kokoro", voice=DEFAULTS["voice"])
    return values


def topic_settings(db, item):
    return {**preferences(db), **imported_options(item["source"]), **supported_settings(item["options"])}


def presets(db):
    return [{"id": row["id"], "name": row["name"], "options": json.loads(row["options"])}
            for row in db.execute("SELECT * FROM studio_presets ORDER BY name COLLATE NOCASE")]


def save_preset(db, name, options):
    name = text(name, "Ön ayar adı", 80)
    values = {key: value for key, value in options.items() if key in PORTABLE_SETTINGS | {"music"}}
    db.execute("""INSERT INTO studio_presets(name,options) VALUES(?,?)
                  ON CONFLICT(name) DO UPDATE SET options=excluded.options""", (name, json_text(values)))


def save_preferences(db, values):
    db.execute("""INSERT INTO studio_preferences VALUES('studio',?) ON CONFLICT(name)
                  DO UPDATE SET value=excluded.value""", (json_text(values),))


def topic(db, topic_id):
    row = db.execute("SELECT * FROM studio_topics WHERE id=?", (topic_id,)).fetchone()
    if not row:
        raise StudioError("Konu bulunamadı.")
    return unpack(row)


def unpack(row):
    item = dict(row)
    for key in ("source", "options", "payload"):
        if key in item:
            item[key] = json.loads(item[key])
    return item


def save_topic(db, title, script, *, identity=None, source=None, options=None, existing=None):
    title, script = text(title, "Konu", 220), text(script, "Senaryo", 12000, optional=True)
    identity = identity or (existing["identity"] if existing else "manual:" + uuid4().hex)
    source = source if source is not None else (existing["source"] if existing else {})
    options = options if options is not None else (existing["options"] if existing else {})
    encoded = (title, script, json_text(source), json_text(options))
    now = time.time()
    if existing:
        previous = (existing["title"], existing["script"], json_text(existing["source"]), json_text(existing["options"]))
        if previous == encoded:
            return existing["id"]
        version = existing["version"] + 1
        db.execute("UPDATE studio_topics SET title=?,script=?,source=?,options=?,version=?,updated=? WHERE id=?",
                   (*encoded, version, now, existing["id"]))
        topic_id = existing["id"]
    else:
        row = db.execute("""INSERT INTO studio_topics(identity,title,script,source,options,created,updated)
                          VALUES(?,?,?,?,?,?,?) RETURNING id""", (identity, *encoded, now, now)).fetchone()
        topic_id, version = row["id"], 1
    db.execute("INSERT INTO studio_topic_versions VALUES(?,?,?,?,?,?,?)", (topic_id, version, *encoded, now))
    return topic_id


def imported_records(raw):
    if not 0 < len(raw) <= 4_000_000:
        raise StudioError("En fazla 4 MB boyutunda bir JSON dosyası seç.")
    try:
        document = json.loads(raw.decode("utf-8-sig"))
        json_text(document)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise StudioError("Geçerli bir UTF-8 JSON dosyası seç.") from exc
    if isinstance(document, dict):
        if document.get("schema_version", "1.0") != "1.0":
            raise StudioError("JSON belge sürümü desteklenmiyor.")
        document = document.get("videos")
    if not isinstance(document, list) or not 1 <= len(document) <= 500:
        raise StudioError("JSON dosyasında 1–500 video olmalı.")
    seen = set()
    for index, record in enumerate(document, 1):
        if not isinstance(record, dict):
            raise StudioError(f"{index}. video kaydı nesne olmalı.")
        title = text(record.get("topic", record.get("title")), f"{index}. konu", 220)
        identifier = record.get("id")
        if identifier is not None and type(identifier) not in {str, int}:
            raise StudioError(f"{index}. video kimliği metin veya tamsayı olmalı.")
        identity = text(str(identifier if identifier is not None else title.casefold()), f"{index}. kimlik", 220)
        if identity in seen:
            raise StudioError(f"Yinelenen video kimliği: {identity}")
        seen.add(identity)
        scenes = record.get("scenes", [])
        if not isinstance(scenes, list) or len(scenes) > 50:
            raise StudioError(f"{title} için en çok 50 sahne kullanılabilir.")
        parts = []
        for scene in scenes:
            if not isinstance(scene, dict):
                raise StudioError(f"{title} için sahneler JSON nesnesi olmalı.")
            parts.append(text(scene.get("script"), "Sahne metni", 4000))
            for field in ("title", "asset_search_terms"):
                if scene.get(field) is not None:
                    text(scene[field], "Sahne bilgisi", 500, optional=True)
            media = scene.get("media_id")
            if media is not None and (type(media) is not int or not 0 < media < 10**12):
                raise StudioError("Sahne medyası bir kütüphane kimliği olmalı.")
        overrides = record.get("studio_scene_overrides", {})
        if not isinstance(overrides, dict) or len(overrides) > 50:
            raise StudioError("JSON sahne atamaları geçersiz.")
        for patch in overrides.values():
            if not isinstance(patch, dict):
                raise StudioError("JSON sahne ataması bir nesne olmalı.")
            media = patch.get("media_id")
            if media is not None and (type(media) is not int or not 0 < media < 10**12):
                raise StudioError("Sahne medyası bir kütüphane kimliği olmalı.")
            if "query" in patch:
                text(patch["query"], "Stok araması", 180, optional=True)
        script = text(record.get("script", "\n\n".join(parts)), "Senaryo", 12000, optional=True)
        studio_settings = record.get("studio_settings")
        if "hyperframes" in record or (isinstance(studio_settings, dict)
                                       and studio_settings.get("renderer") == "hyperframes"):
            from .hyperframes import validate_options
            validate_options(record)
        yield identity, title, script, record


def import_topics(db, raw):
    added = 0
    for identity, title, script, source in imported_records(raw):
        options = imported_options(source)
        key = f"json:{identity}"
        found = db.execute("SELECT * FROM studio_topics WHERE identity=?", (key,)).fetchone()
        if found:
            item = unpack(found)
            if item["source"] != source:
                save_topic(db, title, script, source=source, options={**options, **item["options"]}, existing=item)
        else:
            save_topic(db, title, script, identity=key, source=source, options=options)
            added += 1
    return added


def imported_options(source):
    from .settings import CHOICES, read_settings

    production = source.get("production", {})
    if not isinstance(production, dict):
        raise StudioError("Üretim ayarları bir JSON nesnesi olmalı.")
    values = {}
    language = source.get("language")
    if isinstance(language, str) and language.split("-")[0] in CHOICES["language"]:
        values["language"] = language.split("-")[0]
    if "aspect_ratio" in production:
        values["aspect"] = production["aspect_ratio"]
    if "fps" in production:
        values["fps"] = production["fps"]
    if "resolution" in production:
        dimensions = production["resolution"]
        if (not isinstance(dimensions, list) or len(dimensions) != 2
                or any(type(value) is not int for value in dimensions)):
            raise StudioError("Çözünürlük iki tamsayıdan oluşmalı.")
        values["resolution"] = str(min(dimensions))
    if "voice" in production:
        voice = production["voice"]
        if not isinstance(voice, str):
            raise StudioError("Ses kimliği metin olmalı.")
        narrator, separator, name = voice.partition(":")
        if separator and narrator in CHOICES["narrator"]:
            values.update(narrator=narrator, voice=name)
        elif not separator:
            values["voice"] = voice
    portable = source.get("studio_settings", {})
    if not isinstance(portable, dict):
        raise StudioError("Stüdyo ayarları bir JSON nesnesi olmalı.")
    values.update(supported_settings({key: value for key, value in portable.items() if key in PORTABLE_SETTINGS}))
    if "subtitles" in values:
        if not isinstance(values["subtitles"], bool):
            raise StudioError("Altyazı ayarı true veya false olmalı.")
        values["settings_form"] = "yes"
        values["subtitles"] = "yes" if values["subtitles"] else ""
    checked = read_settings(values, DEFAULTS)
    return {key: checked[key] for key in values if key in PORTABLE_SETTINGS}


def migrate(db, store):
    if table(db, "backlog_records") and table(db, "backlog_revisions"):
        for row in db.execute("""SELECT r.external_id,b.data FROM backlog_records r JOIN backlog_revisions b
                                ON b.external_id=r.external_id AND b.number=(SELECT max(number)
                                FROM backlog_revisions WHERE external_id=r.external_id)"""):
            import_topics(db, json_text([json.loads(row["data"])]).encode())
    if table(db, "topic_backlog"):
        linked = ({row["topic_id"] for row in db.execute("SELECT topic_id FROM backlog_records")}
                  if table(db, "backlog_records") else set())
        for row in db.execute("SELECT * FROM topic_backlog"):
            if row["id"] not in linked:
                save_topic(db, row["topic"], "", identity=f"legacy:{row['id']}", source={"notes": row["brief"]})
    seed = ROOT / "hidden_technology_video_backlog.json"
    if seed.is_file():
        for identity, title, script, record in imported_records(seed.read_bytes()):
            identity = f"json:{identity}"
            if not db.execute("SELECT 1 FROM studio_topics WHERE identity=?", (identity,)).fetchone():
                save_topic(db, title, script, identity=identity, source=record, options=imported_options(record))
    if table(db, "versions"):
        for row in db.execute("SELECT data FROM versions WHERE kind='video' ORDER BY rowid"):
            item = json.loads(row["data"])
            register_legacy(db, store, item.get("file"), item.get("title"), item.get("captions"), item.get("seconds"))
    if table(db, "assets"):
        for row in db.execute("SELECT * FROM assets WHERE kind IN ('visual','music') ORDER BY id"):
            try:
                asset_path = store.relative(store.path(row["path"]))
            except StudioError:
                continue
            db.execute("""INSERT OR IGNORE INTO studio_assets(kind,relative_path,digest,title,source,license,created)
                          VALUES(?,?,?,?,?,?,?)""", (row["kind"], asset_path, row["sha256"], row["source"][:160],
                                                   row["source"], row["license"], row["created"]))
    for folder in (store.data / "demo").glob("*/sample.mp4"):
        caption = folder.with_suffix(".srt")
        register_legacy(db, store, store.relative(folder), "Örnek video", store.relative(caption) if caption.is_file() else None)


def register_legacy(db, store, file, title=None, captions=None, seconds=None):
    if not file:
        return
    try:
        path = store.path(file)
    except StudioError:
        return
    if captions:
        try:
            captions = store.relative(store.path(captions))
        except StudioError:
            captions = None
    db.execute("""INSERT OR IGNORE INTO studio_videos(title,mp4,subtitles,duration,created)
                  VALUES(?,?,?,?,?)""", (title or path.stem, store.relative(path), captions,
                                        seconds, path.stat().st_mtime))


def upload(store, kind, title, source, license_name, upload):
    suffix = Path(upload.filename or "").suffix.lower()
    choices = {"visual": {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".webm"},
               "music": {".wav", ".mp3", ".m4a"}}
    if kind not in choices or suffix not in choices[kind]:
        raise StudioError("Desteklenen bir görüntü veya ses dosyası seç.")
    title = text(title, "Medya başlığı", 160)
    source, license_name = text(source, "Kaynak", 600), text(license_name, "Lisans", 300)
    data = upload.read(48_000_001)
    if not 0 < len(data) <= 48_000_000:
        raise StudioError("Medya 48 MB veya daha küçük olmalı.")
    digest = sha256(data).hexdigest()
    relative = f"studio-assets/{uuid4().hex}{suffix}"
    target = store.data / relative
    with store.connection(write=True) as db:
        existing = db.execute("""SELECT id FROM studio_assets WHERE kind=? AND digest=? AND source=? AND license=?""",
                              (kind, digest, source, license_name)).fetchone()
        if existing:
            return existing["id"]
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)
        try:
            return db.execute("""INSERT INTO studio_assets(kind,relative_path,digest,title,source,license,created)
                                VALUES(?,?,?,?,?,?,?) RETURNING id""",
                             (kind, relative, digest, title, source, license_name, time.time())).fetchone()["id"]
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def enqueue(db, ids, override=None):
    from .scenes import build_scenes

    ids = list(dict.fromkeys(ids))
    if not 1 <= len(ids) <= 100:
        raise StudioError("Bir seferde en çok 100 konu seç.")
    batch, count = uuid4().hex, 0
    for topic_id in ids:
        item = topic(db, topic_id)
        if not item["script"]:
            raise StudioError(f"{item['title']} için önce bir senaryo yaz.")
        settings = {**topic_settings(db, item), **(override or {})}
        scenes = build_scenes(item)
        if settings["renderer"] == "hyperframes":
            from .hyperframes import validate_options
            validate_options(item["source"])
            if not 1 <= len(scenes) <= 20:
                raise StudioError("HyperFrames için 1–20 İngilizce sahne gerekli.")
        else:
            for scene in scenes:
                asset = scene.get("media_id")
                if asset and not db.execute("SELECT 1 FROM studio_assets WHERE kind='visual' AND id=?", (asset,)).fetchone():
                    raise StudioError(f"{scene['title']} için seçilen medya bu kütüphanede bulunamadı.")
        payload = json_text({**item, "settings": settings, "scenes": scenes})
        exists = db.execute("""SELECT 1 FROM studio_jobs WHERE topic_id=? AND version=? AND payload=?
                              AND status IN ('queued','running')""", (topic_id, item["version"], payload)).fetchone()
        if not exists:
            db.execute("""INSERT INTO studio_jobs(topic_id,version,batch,payload,status,created)
                          VALUES(?,?,?,?,'queued',?)""", (topic_id, item["version"], batch, payload, time.time()))
            count += 1
    return count
