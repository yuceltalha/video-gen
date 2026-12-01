from base64 import b64encode
from io import BytesIO
import os
import re
import time
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit

from PIL import Image, ImageOps, UnidentifiedImageError

from .db import RuleError, event
from .editorial import by_id, clean, source_url
from .providers import request_json


def add_evidence(db, competitor, url, attribution, rights, notes, transcript="", visual=""):
    row = by_id(db, competitor)
    if row["kind"] != "competitor" or row["status"] != "approved":
        raise RuleError("Önce rakip hesabını onayla.")
    url = source_url(url)
    attribution, rights = clean(attribution, "Atıf"), clean(rights, "Lisans")
    notes = clean(notes, "Araştırma notları", 2200) if notes else ""
    transcript = clean(transcript, "Transkript", 12_000) if transcript else ""
    visual = clean(visual, "Görsel açıklaması", 1500) if visual else ""
    if not any((notes, transcript, visual)):
        raise RuleError("Not, transkript veya görsel ekle.")
    cursor = db.execute("""INSERT INTO research_evidence(competitor,source,attribution,license,notes,
                           transcript,visual_summary,collected) VALUES (?,?,?,?,?,?,?,?)""",
                        (competitor, url, attribution, rights, notes, transcript, visual, time.time()))
    db.execute("INSERT INTO research_search(rowid,notes,transcript,visual_summary) VALUES (?,?,?,?)",
               (cursor.lastrowid, notes, transcript, visual))
    event(db, "research.evidence_added", evidence_id=cursor.lastrowid, competitor=competitor)
    return cursor.lastrowid


def retrieve(db, query, limit=4):
    ignored = {"the", "and", "how", "why", "what", "with", "does", "are", "for", "bir", "ile", "nasıl"}
    tokens = [word for word in dict.fromkeys(re.findall(r"[^\W_]{3,}", query.casefold()))
              if word not in ignored][:14]
    if not tokens:
        return []
    search = " OR ".join(f'"{token}"' for token in tokens)
    rows = db.execute("""SELECT e.id,e.source,e.attribution,e.license,e.notes,e.transcript,e.visual_summary
                         FROM research_search s JOIN research_evidence e ON e.id=s.rowid
                         JOIN versions v ON v.id=e.competitor
                         WHERE research_search MATCH ? AND EXISTS(
                           SELECT 1 FROM versions a WHERE a.kind='competitor' AND a.scope=v.scope
                           AND a.status='approved')
                         ORDER BY bm25(research_search, 2.0, 1.0, 1.0),e.id DESC LIMIT ?""", (search, limit))
    return [{**dict(row), "notes": row["notes"][:750], "transcript": row["transcript"][:700],
             "visual_summary": row["visual_summary"][:350]} for row in rows]


def analyze_image(contents):
    if not contents:
        return ""
    if len(contents) > 4_000_000:
        raise RuleError("Araştırma görseli 4 MB’tan küçük olmalı.")
    try:
        with Image.open(BytesIO(contents), formats=("PNG", "JPEG")) as image:
            if image.width * image.height > 16_000_000:
                raise RuleError("Araştırma görseli en çok 16 megapiksel olmalı.")
            frame = ImageOps.exif_transpose(image).convert("RGB")
            frame.thumbnail((640, 640))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise RuleError("Geçerli bir JPEG veya PNG kullan.") from exc
    model = os.environ.get("AGENCY_VISION_MODEL", "")
    if model:
        if not re.fullmatch(r"[\w.:-]{1,100}", model) or "cloud" in model.casefold():
            raise RuleError("AGENCY_VISION_MODEL yerel bir Ollama modeli olmalı.")
        buffer = BytesIO()
        frame.save(buffer, format="JPEG")
        try:
            response = request_json("http://127.0.0.1:11434/api/generate", payload={
                "model": model, "stream": False, "images": [b64encode(buffer.getvalue()).decode()],
                "prompt": "In English, summarize only observable composition, objects, framing, and style. Do not infer identity or facts.",
                "options": {"num_predict": 220},
            }, timeout=75)
            return clean(response.get("response"), "Görsel analizi", 1500)
        except (URLError, TimeoutError, ValueError) as exc:
            raise RuleError("Yerel görsel model yanıt vermedi.") from exc
    downsample = frame.resize((1, 1)).getpixel((0, 0))
    color = "#{:02X}{:02X}{:02X}".format(*downsample)
    aspect = "portrait" if frame.width < frame.height else "landscape" if frame.width > frame.height else "square"
    return f"{aspect} frame, average color {color}"


def youtube_reference(account, video_url):
    if account["kind"] != "competitor" or account["status"] != "approved" or account["data"]["platform"] != "YouTube":
        raise RuleError("Onaylı bir YouTube rakibi seç.")
    parsed = urlsplit(source_url(video_url))
    match = re.fullmatch(r"/shorts/([A-Za-z0-9_-]{11})/?", parsed.path)
    if not match or parsed.netloc not in {"youtube.com", "www.youtube.com"}:
        raise RuleError("YouTube Shorts video adresi gir.")
    api_key = os.environ.get("AGENCY_YOUTUBE_RESEARCH_KEY")
    if not api_key:
        raise RuleError("AGENCY_YOUTUBE_RESEARCH_KEY yapılandırılmalı.")
    root = "https://www.googleapis.com/youtube/v3/"
    def get(endpoint, query):
        return request_json(root + endpoint + "?" + urlencode(query), headers={"X-Goog-Api-Key": api_key})
    try:
        channel = get("channels", {"part": "id", "forHandle": account["data"]["handle"]})["items"][0]["id"]
        video_record = get("videos", {"part": "snippet,contentDetails,statistics", "id": match[1]})["items"][0]
        video = video_record["snippet"]
        if video["channelId"] != channel:
            raise RuleError("Video seçili rakip hesaba ait değil.")
    except (URLError, TimeoutError, IndexError, KeyError) as exc:
        raise RuleError("YouTube video veya kanal verisini döndürmedi.") from exc
    views = video_record.get("statistics", {}).get("viewCount")
    duration = video_record.get("contentDetails", {}).get("duration")
    metrics = [f"{label}: {value}" for label, value in (("Views at collection", views), ("Duration", duration))
               if value is not None]
    return {"url": f"https://www.youtube.com/shorts/{match[1]}", "attribution": video["channelTitle"],
            "rights": "YouTube Data API public metadata. No permission to reuse the video.",
            "notes": "\n".join([video["title"], video.get("description", "")[:1200], *metrics])}
