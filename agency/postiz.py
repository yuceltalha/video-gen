from datetime import datetime, timezone
from html import escape
import os
import re
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from uuid import uuid4

from .db import RuleError, event
from .distribution import publication
from .jobs import checkpoint, enqueue
from .production import assert_video
from .providers import request_json


def configuration(platform):
    base = os.environ.get("AGENCY_POSTIZ_API", "https://api.postiz.com/public/v1").rstrip("/")
    token = os.environ.get("AGENCY_POSTIZ_KEY")
    integration = os.environ.get("AGENCY_POSTIZ_" + platform.upper() + "_ID")
    parsed = urlsplit(base)
    local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if (not token or not integration or not re.fullmatch(r"[\w-]{1,150}", integration)
            or parsed.scheme not in ({"http", "https"} if local else {"https"})
            or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or not parsed.path.endswith("/public/v1")
            or os.environ.get("AGENCY_POSTIZ_ALLOW_DRAFT") != "yes"):
        raise RuleError("Postiz taslak aktarımı için API, anahtar, kanal ve açık izin yapılandırılmalı.")
    return base, {"Authorization": token}, integration


def queue_draft(db, config, publication_id):
    item = publication(db, publication_id)
    if item["mode"] != "dry_run" or item["status"] not in {"scheduled", "simulated"}:
        raise RuleError("Postiz aktarımı için etkin bir deneme yayını seç.")
    _, _, channel = configuration(item["platform"])
    assert_video(db, config, item["version_id"], approved=True)
    row = db.execute("SELECT job_id FROM postiz_drafts WHERE publication=?", (publication_id,)).fetchone()
    if row:
        return row["job_id"]
    job_id = enqueue(db, "postiz_draft", f"postiz:{publication_id}", {"publication": publication_id})
    db.execute("INSERT INTO postiz_drafts(publication,status,job_id,integration_id,created) VALUES(?, 'queued', ?, ?, ?)",
               (publication_id, job_id, channel, time.time()))
    return job_id


def upload(base, headers, path):
    from urllib.request import Request, build_opener
    import json
    from .providers import NoRedirect
    boundary = uuid4().hex
    part = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="video.mp4"\r\n'
            'Content-Type: video/mp4\r\n\r\n').encode()
    if path.stat().st_size > 75_000_000:
        raise RuleError("Postiz taslağı için video en çok 75 MB olabilir.")
    body = part + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request = Request(base + "/upload", body, {**headers, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with build_opener(NoRedirect()).open(request, timeout=70) as response:
        return json.loads(response.read(1_000_000))


def draft_payload(item, channel, media):
    metadata = item["package"]["metadata"]
    description = (metadata.get("snippet", {}).get("description") or metadata.get("caption")
                   or metadata.get("post_info", {}).get("title"))
    if not description:
        raise RuleError("Yayın açıklaması bulunamadı.")
    return {"type": "draft", "date": datetime.fromtimestamp(item["scheduled"], timezone.utc).isoformat(),
            "shortLink": False, "tags": [], "posts": [{"integration": {"id": channel}, "settings": {},
            "value": [{"content": escape(description).replace("\n", "<br>"),
                       "image": [{"id": media["id"], "path": media["path"]}]}]}]}


def draft_job(store, job):
    publication_id = job.payload["publication"]
    with store.tx() as db:
        checkpoint(db, job)
        item = publication(db, publication_id)
        draft = db.execute("SELECT * FROM postiz_drafts WHERE publication=?", (publication_id,)).fetchone()
        if draft["status"] == "draft":
            return lambda db: {"publication": publication_id, "postiz": draft["external_id"]}
        if draft["status"] != "queued" or item["status"] not in {"scheduled", "simulated"}:
            raise RuleError("Postiz aktarım durumu doğrulanmalı veya yayın paketi güncel değil.")
        base, headers, channel = configuration(item["platform"])
        if channel != draft["integration_id"]:
            raise RuleError("Postiz kanalı onaydan sonra değişti.")
        _, path = assert_video(db, store.config, item["version_id"], approved=True)
        db.execute("UPDATE postiz_drafts SET status='uploading' WHERE publication=?", (publication_id,))
    try:
        media = upload(base, headers, path)
        with store.tx() as db:
            checkpoint(db, job)
            assert_video(db, store.config, item["version_id"], approved=True)
            db.execute("UPDATE postiz_drafts SET status='creating',asset_path=? WHERE publication=?",
                       (media["path"], publication_id))
        receipt = request_json(base + "/posts", headers=headers, payload=draft_payload(item, channel, media))
        row = receipt[0] if isinstance(receipt, list) else receipt
        external = row.get("postId") or row.get("id")
        if not external:
            raise ValueError("Missing Postiz draft receipt")
    except (URLError, ValueError, KeyError, TypeError, IndexError, OSError) as exc:
        with store.tx() as db:
            db.execute("UPDATE postiz_drafts SET status='uncertain' WHERE publication=?", (publication_id,))
        raise RuleError("Postiz sonucu belirsiz. Tekrar göndermeden önce Postiz’i kontrol et.") from exc
    with store.tx() as db:
        db.execute("UPDATE postiz_drafts SET status='draft',external_id=? WHERE publication=?",
                   (str(external), publication_id))
        event(db, "postiz.draft_created", publication_id=publication_id)
    return lambda db: {"publication": publication_id, "postiz": external}
