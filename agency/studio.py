import csv
from io import StringIO
import json
import time

from .db import RuleError, decode, encode, event, setting
from .editorial import clean, integer


PRESETS = {
    "field_notes": {"name": "Saha Notları", "caption": "sentence", "transition": "cut", "stock": False},
    "explainer": {"name": "Hızlı anlatım", "caption": "dynamic", "transition": "fade", "stock": False},
    "stock": {"name": "Stok görüntülü anlatım", "caption": "dynamic", "transition": "fade", "stock": True},
}
BRAND_DEFAULTS = {
    "name": "Beyond the Interface", "tone": "Curious, clear, fast-paced", "voice": "en-us",
    "rules": "Explain one specific mechanism in plain English. Ground factual claims in primary sources.",
    "interest": "Hidden technology and internet infrastructure", "accent": "#7C3AED", "speed": "1",
}


def upsert_topic(db, topic, brief="", priority=0, topic_id=None):
    topic = clean(topic, "Konu", 100)
    brief = clean(brief, "Yapım notu", 2400) if brief else ""
    priority = integer(priority, "Öncelik", 0, 10)
    key = " ".join(topic.casefold().split())
    if topic_id is None:
        return db.execute(
            """INSERT INTO topic_backlog(topic,topic_key,brief,priority,status,created)
               VALUES (?,?,?,?,'ready',?) ON CONFLICT(topic_key) DO NOTHING RETURNING id""",
            (topic, key, brief, priority, time.time())
        ).fetchone()
    if db.execute("SELECT 1 FROM topic_backlog WHERE topic_key=? AND id!=?", (key, topic_id)).fetchone():
        raise RuleError("Bu konu zaten listede.")
    if not db.execute("""UPDATE topic_backlog SET topic=?,topic_key=?,brief=?,priority=?
                          WHERE id=? AND status!='selected'""",
                      (topic, key, brief, priority, topic_id)).rowcount:
        raise RuleError("Üretime alınmış konu düzenlenemez.")


def import_topics(db, raw, filename):
    import_count = 0
    if not 0 < len(raw) <= 512_000:
        raise RuleError("En çok 512 KB boyutunda bir konu dosyası seç.")
    try:
        text = raw.decode("utf-8-sig")
        if filename.lower().endswith(".json"):
            data = json.loads(text)
            entries = data.get("videos", data.get("topics", [])) if isinstance(data, dict) else data
        elif filename.lower().endswith(".csv"):
            entries = list(csv.DictReader(StringIO(text)))
        else:
            entries = [line.strip() for line in text.splitlines() if line.strip()]
    except (UnicodeError, ValueError, csv.Error) as exc:
        raise RuleError("UTF-8 biçiminde geçerli JSON, CSV veya TXT kullan.") from exc
    if not isinstance(entries, list) or not 0 < len(entries) <= 500:
        raise RuleError("Dosyada 1–500 konu olmalı.")
    for entry in entries:
        if isinstance(entry, str):
            entry = {"topic": entry}
        if not isinstance(entry, dict):
            raise RuleError("Her konu bir metin veya konu nesnesi olmalı.")
        lines = [f"{label}: {entry[key]}" for key, label in (
            ("category", "Category"), ("hook", "Hook idea"),
            ("target_duration_seconds", "Target duration (seconds)")
        ) if entry.get(key)]
        leads = entry.get("source_research_targets")
        if isinstance(leads, list):
            lines.extend(f"Unverified research lead: {lead[:180]}" for lead in leads[:5] if isinstance(lead, str))
        hints = entry.get("brief") or "\n".join(lines)[:2400]
        import_count += bool(upsert_topic(db, entry.get("topic", entry.get("title")), hints, entry.get("priority") or 0))
    return import_count


def topic_status(db, topic_id, status):
    if status not in {"ready", "archived"}:
        raise RuleError("Bu konu işlemi desteklenmiyor.")
    if not db.execute("UPDATE topic_backlog SET status=? WHERE id=? AND status!='selected'", (status, topic_id)).rowcount:
        raise RuleError("Üretime alınmış konu listeden kaldırılamaz.")


def options(db, project_id):
    row = db.execute("SELECT options FROM project_options WHERE project_id=?", (project_id,)).fetchone()
    return decode(row[0]) if row else {"preset": "field_notes", "music_id": None, "brief": ""}


def select_topic(db):
    if not setting(db, "use_backlog", True):
        return None
    return db.execute("""SELECT * FROM topic_backlog WHERE status='ready'
                         ORDER BY priority DESC,id LIMIT 1""").fetchone()


def freeze_options(db, project_id, selected):
    selected_id = selected["id"] if selected else None
    stored = {"preset": setting(db, "production_preset", "field_notes"),
              "music_id": setting(db, "music_id"), "brief": selected["brief"] if selected else "",
              "text_provider": setting(db, "preferred_text_provider"),
              "text_model": setting(db, "preferred_text_model")}
    db.execute("INSERT INTO project_options VALUES (?,?,?)", (project_id, selected_id, encode(stored)))
    if selected_id:
        db.execute("UPDATE topic_backlog SET status='selected' WHERE id=?", (selected_id,))
        event(db, "topic.selected", topic_id=selected_id, project_id=project_id)


def save_preset(db, key, fields, *, preset_id=None):
    key = clean(key, "Ön ayar adı", 80)
    audience = fields.get("audience")
    fields = {field: fields[field] for field in BRAND_DEFAULTS}
    if audience:
        fields["audience"] = clean(audience, "Hedef kitle", 300)
    if preset_id:
        prior = db.execute("SELECT id FROM brand_presets WHERE name=? AND id!=?", (key, preset_id)).fetchone()
        if prior or not db.execute("UPDATE brand_presets SET name=?,data=? WHERE id=?",
                                   (key, encode(fields), preset_id)).rowcount:
            raise RuleError("Marka ön ayarı güncellenemedi.")
    else:
        db.execute("""INSERT INTO brand_presets(name,data) VALUES (?,?)
                      ON CONFLICT(name) DO UPDATE SET data=excluded.data""", (key, encode(fields)))


def speech_rate(value):
    try:
        rate = float(value)
    except (ValueError, TypeError) as exc:
        raise RuleError("Konuşma hızı 0,75 ile 1,25 arasında olmalı.") from exc
    if not 0.75 <= rate <= 1.25:
        raise RuleError("Konuşma hızı 0,75 ile 1,25 arasında olmalı.")
    return round(rate, 2)
