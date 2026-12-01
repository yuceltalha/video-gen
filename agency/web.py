from datetime import datetime
import json
import os
import re
from io import BytesIO
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from flask import (Flask, abort, flash, make_response, redirect, render_template, request, send_file,
                   session, url_for)

from . import editorial as ed
from . import production as prod
from . import distribution as dist
from . import optimization as opt
from .channels import PLATFORMS
from .db import RuleError, decode, set_setting, setting, event
from .jobs import control
from .locale_tr import display, label, message
from .research import add_evidence, analyze_image, retrieve, youtube_reference
from .speech import VOICES, chatterbox_ready
from . import backlog, studio
from .research_import import import_observations


NAV = (
    ("Stüdyo", (("dashboard", "Genel bakış"), ("setup", "Kurulum"), ("research", "Araştırma"), ("competitors", "Rakipler"),
                ("brand", "Marka kimliği"), ("strategy", "İçerik stratejisi"),
                ("topics", "Konu listesi"), ("calendar", "İçerik takvimi"))),
    ("Üretim", (("production", "Üretim kuyruğu"), ("approvals", "Video ve onaylar"),
                    ("revisions", "Revizyon talepleri"), ("publication", "Yayın"), ("comments", "Yorum onayı"))),
    ("Operasyonlar", (("performance", "Performans raporları"), ("experiments", "Deneyler"),
                    ("budget", "Bütçe"), ("workflows", "İş akışı takibi"), ("settings", "Sistem ayarları"))),
)
TITLES = {key: title for _, items in NAV for key, title in items}


def create_app(store):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=token_urlsafe(32), MAX_CONTENT_LENGTH=13_500_000,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"])

    @app.before_request
    def protect():
        session.setdefault("csrf", token_urlsafe(32))
        if request.method == "POST" and not compare_digest(session["csrf"], request.form.get("csrf", "")):
            abort(403)

    @app.after_request
    def secure(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.template_filter("stamp")
    def stamp(value):
        return datetime.fromtimestamp(value, ZoneInfo(store.config.timezone)).strftime("%d.%m.%Y · %H:%M") if value else "—"

    app.add_template_filter(label)
    app.add_template_filter(message)
    app.add_template_filter(display)

    def local_error(error):
        title, description = {
            400: ("Geçersiz istek", "Adres veya istek bilgilerini kontrol et."),
            403: ("Erişim reddedildi", "Sayfayı yenileyip işlemi tekrar dene."),
            404: ("Sayfa bulunamadı", "Adres değişmiş veya kayıt kaldırılmış olabilir."),
            405: ("İşlem desteklenmiyor", "İşlemi ilgili formdan başlat."),
            409: ("İşlem artık geçerli değil", "Video onayını ve yayın paketinin durumunu kontrol et."),
            413: ("Dosya çok büyük", "Daha küçük bir dosya seç."),
            500: ("Beklenmeyen hata", "Ayrıntılar için uygulamanın terminal çıktısına bak."),
        }[error.code]
        return render_template("error.html", code=error.code, title=title, description=description), error.code

    for code in (400, 403, 404, 405, 409, 413, 500):
        app.register_error_handler(code, local_error)

    @app.get("/")
    @app.get("/<page>")
    def index(page="dashboard"):
        if page not in TITLES:
            abort(404)
        with store.connection() as db:
            data = context(db, store, page)
            if page in {"setup", "brand"}:
                requested = request.args.get("preset", type=int)
                if requested is None and not data["active"]["brand"]:
                    source = db.execute("SELECT data FROM backlog_documents ORDER BY id DESC LIMIT 1").fetchone()
                    if source:
                        name = decode(source["data"])["brand"]["name"]
                        requested = next((row["id"] for row in data["brand_presets"] if row["name"] == name), None)
                chosen = next((row for row in data["brand_presets"] if row["id"] == requested), None)
                if chosen:
                    data.update(brand_fields=chosen["data"], selected_preset=chosen)
            if page == "research":
                query = request.args.get("query", "")[:100]
                data.update(evidence_query=query, evidence_results=retrieve(db, query))
            if page == "topics":
                topic_id = request.args.get("edit", type=int)
                data["edit_record"] = next((item for item in data["backlog"] if item["id"] == topic_id), None)
        return render_template("studio.html", nav=NAV, page=page, title=TITLES[page], **data)

    @app.get("/video/<int:version_id>/<kind>")
    def video(version_id, kind):
        if kind not in {"video", "captions"}:
            abort(404)
        with store.connection() as db:
            try:
                row = ed.by_id(db, version_id)
                if row["kind"] != "video":
                    abort(404)
                path = prod.media_path(store.config, row["data"]["file" if kind == "video" else "captions"])
            except RuleError:
                abort(404)
        return send_file(path, conditional=True, max_age=0,
                         mimetype="video/mp4" if kind == "video" else "application/x-subrip",
                         as_attachment=kind == "captions")

    @app.post("/action/<action>")
    def action(action):
        page = request.form.get("page", "dashboard")
        if page not in TITLES:
            abort(400)
        try:
            if action == "voice_preview":
                from .render import narrate
                voice = ed.clean(request.form.get("voice"), "Anlatıcı", 130)
                speed = studio.speech_rate(request.form.get("speed", "1"))
                with TemporaryDirectory(prefix="agency-preview-") as temp:
                    wav = Path(temp) / "preview.wav"
                    narrate("Here is how this voice sounds when it explains a simple idea.", voice, wav, speed)
                    return send_file(BytesIO(wav.read_bytes()), mimetype="audio/wav", max_age=0)
            elif action == "asset":
                upload = request.files.get("file")
                if upload is None:
                    raise RuleError("Bir medya dosyası seç")
                prod.add_asset(store, request.form.get("kind"), upload.read(12_000_001),
                               request.form.get("source"), request.form.get("license"))
            elif action == "import_observations":
                upload = request.files.get("file")
                if upload is None:
                    raise RuleError("Bir CSV dosyası seç")
                competitor = ed.integer(request.form.get("competitor"), "Competitor", 1)
                with store.tx() as db:
                    count = import_observations(db, competitor, upload.read(250_001))
                flash(f"{count} gözlem içe aktarıldı.", "success")
                return redirect(url_for("index", page=page), code=303)
            elif action == "topic_import":
                upload = request.files.get("file")
                if not upload:
                    raise RuleError("Bir konu dosyası seç.")
                name = upload.filename or ""
                data = upload.read(backlog.LIMIT + 1)
                parsed = backlog.json_input(data) if name.lower().endswith(".json") else None
                with store.tx() as db:
                    if isinstance(parsed, dict) and any(k in parsed for k in ("schema_version", "brand", "defaults")):
                        imported = backlog.import_bundle(db, data)
                    else:
                        imported = studio.import_topics(db, data, name)
                flash(f"{imported} konu içe aktarıldı.", "success")
                return redirect(url_for("index", page=page), code=303)
            elif action in {"evidence", "youtube_reference"}:
                form = request.form
                competitor = ed.integer(form.get("competitor"), "Rakip", 1)
                if action == "youtube_reference":
                    with store.connection() as db:
                        account = ed.by_id(db, competitor)
                        data = context(db, store, "competitors")
                    values = youtube_reference(account, form.get("url"))
                    response = make_response(render_template("studio.html", nav=NAV, page="competitors",
                                             title=TITLES["competitors"], youtube_result=values, **data))
                    response.headers["Cache-Control"] = "no-store"
                    return response
                else:
                    frame = request.files.get("frame")
                    values = dict(url=form.get("url"), attribution=form.get("attribution"),
                                  rights=form.get("rights"), notes=form.get("notes", ""),
                                  transcript=form.get("transcript", ""),
                                  visual=analyze_image(frame.read(4_000_001)) if frame else "")
                with store.tx() as db:
                    add_evidence(db, competitor, **values)
            else:
                with store.tx() as db:
                    handle(db, store, action, request.form)
            flash("Kaydedildi.", "success")
        except RuleError as exc:
            flash(message(exc), "error")
        return redirect(url_for("index", page=page), code=303)

    @app.get("/publication/<int:publication_id>/download")
    def publication_package(publication_id):
        with store.tx() as db:
            try:
                archive = dist.approval_package(db, store.config, publication_id)
            except RuleError:
                abort(409)
        return send_file(archive, as_attachment=True, download_name=f"publication-{publication_id}.zip",
                         mimetype="application/zip", max_age=0)

    @app.get("/backlog.json")
    def download_backlog():
        try:
            with store.tx() as db:
                data = backlog.export_bundle(db, include_runtime=request.args.get("format") != "source")
        except RuleError:
            abort(404)
        payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        response = send_file(BytesIO(payload), mimetype="application/json", as_attachment=True,
                             download_name="studio-backlog.json")
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


def rows(db, statement, params=()):
    return [dict(r) for r in db.execute(statement, params)]


def context(db, store, page):
    proposals = [ed.unpack(r) for r in db.execute("SELECT * FROM versions ORDER BY id DESC LIMIT 100")]
    projects = rows(db, "SELECT * FROM projects ORDER BY id DESC LIMIT 40")
    jobs = rows(db, "SELECT * FROM jobs ORDER BY id DESC LIMIT 50")
    pending = [r for r in proposals if r["status"] == "pending"]
    active = {kind: ed.version(db, kind, status="approved") for kind in ("brand", "niche", "strategy")}
    result = {
        "pending": pending, "active": active, "jobs": jobs, "projects": projects,
        "approvals": [r for r in proposals if r["kind"] not in {"performance", "comment", "budget"}],
        "decisions": rows(db, """SELECT d.*,v.kind,v.number FROM decisions d JOIN versions v
                                  ON v.id=d.version_id ORDER BY d.id DESC LIMIT 60"""),
        "stop": setting(db, "stop", False), "paused": setting(db, "pause", False),
        "budget": setting(db, "budget", {"day": 0, "month": 0}),
        "config": store.config, "counts": {
            "projects": db.execute("SELECT count(*) FROM projects").fetchone()[0],
            "pending": db.execute("SELECT count(*) FROM versions WHERE status='pending'").fetchone()[0],
            "queue": db.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running','paused')").fetchone()[0],
            "cost": db.execute("SELECT coalesce(sum(actual),0) FROM expenses").fetchone()[0],
        },
    }
    if page in {"research", "competitors"}:
        result["research"] = ed.research(db)
        result["competitors"] = [r for r in proposals if r["kind"] == "competitor" and r["status"] in {"pending", "approved"}]
    if page in {"setup", "brand", "settings"}:
        result["voices"] = VOICES
        result["brand_presets"] = [{**r, "data": decode(r["data"])} for r in rows(
            db, "SELECT * FROM brand_presets ORDER BY name")]
        result["brand_fields"] = {**studio.BRAND_DEFAULTS, **(active["brand"]["data"] if active["brand"] else {})}
        if active["niche"]:
            result["brand_fields"]["interest"] = active["niche"]["data"]["niche"]
        result["selected_preset"] = None
        result["production_presets"] = studio.PRESETS
        result["selected_production_preset"] = setting(db, "production_preset", "field_notes")
        result["music"] = rows(db, "SELECT id,source FROM assets WHERE kind='music' ORDER BY id DESC")
        result["selected_music"] = setting(db, "music_id")
        result["use_backlog"] = setting(db, "use_backlog", True)
        result["preferred_text_provider"] = setting(db, "preferred_text_provider")
        result["preferred_text_model"] = setting(db, "preferred_text_model") or ""
    if page == "topics":
        result["backlog"] = rows(db, "SELECT * FROM topic_backlog ORDER BY status='selected',priority DESC,id LIMIT 500")
        result["has_backlog_export"] = bool(db.execute("SELECT 1 FROM backlog_documents").fetchone())
        for item in result["backlog"]:
            imported = backlog.latest(db, item["id"])
            if imported:
                item["imported"] = {**imported, "json": json.dumps(imported["data"], ensure_ascii=False, indent=2)}
    if page in {"production", "revisions"}:
        result["cuts"] = {item["id"]: prod.cut(db, item["id"]) for item in projects if item["revision"]}
        result["assets"] = rows(db, "SELECT id,kind,source,license FROM assets ORDER BY id DESC")
        result["cut_history"] = [{**r, "scenes": decode(r["scenes"])} for r in rows(
            db, """SELECT project,revision,note,created,scenes FROM cuts ORDER BY created DESC LIMIT 30""")]
    if page == "budget":
        result["expenses"] = rows(db, "SELECT * FROM expenses ORDER BY id DESC LIMIT 100")
    result["proposals"] = proposals
    if page == "workflows":
        result["events"] = rows(db, "SELECT * FROM events ORDER BY id DESC LIMIT 40")
    if page in {"publication", "calendar", "comments", "performance", "experiments"}:
        result["publications"] = [{**r, "package": decode(r["package"])} for r in rows(
            db, """SELECT p.*,j.status AS job_status FROM publications p LEFT JOIN jobs j ON j.id=p.job_id
                   ORDER BY p.id DESC LIMIT 100""")]
        result["platforms"] = PLATFORMS
        result["approved_videos"] = [r for r in proposals if r["kind"] == "video" and r["status"] == "approved"]
        result["youtube_live"] = (os.environ.get("AGENCY_ALLOW_YOUTUBE_UPLOAD") == "yes" and
                                  bool(os.environ.get("AGENCY_YOUTUBE_UPLOAD_TOKEN")))
        result["postiz_available"] = os.environ.get("AGENCY_POSTIZ_ALLOW_DRAFT") == "yes"
        result["postiz_drafts"] = {row["publication"]: row for row in rows(db, "SELECT * FROM postiz_drafts")}
    if page == "performance":
        result["snapshots"] = dist.latest_metrics(db)
        result["metrics"] = dist.METRICS
    if page == "experiments":
        result["experiments"] = [{**r, "comparison": opt.comparison(db, store.config, r)}
                                 for r in rows(db, "SELECT * FROM experiments ORDER BY id DESC LIMIT 40")]
        result["feedback"] = opt.feedback(db)
    if page == "settings":
        result["automation"] = {key: setting(db, key, False) for key in
                                ("daily_production", "collect_metrics", "weekly_reports")}
        result["auto_platforms"] = setting(db, "auto_platforms", [])
        result["platforms"] = PLATFORMS
        result["local_provider_settings"] = {
            "Ollama modeli": os.environ.get("AGENCY_MODEL", "qwen2.5:1.5b"),
            "Görsel analiz modeli": os.environ.get("AGENCY_VISION_MODEL") or "Temel yerel görsel analizi",
            "Kokoro adresi": "http://127.0.0.1:8880",
            "Chatterbox dosyaları hazır": chatterbox_ready(),
            "Chatterbox aygıtı": os.environ.get("AGENCY_CHATTERBOX_DEVICE", "cpu"),
        }
    return result


def handle(db, store, action, form):
    def get(key):
        return form.get(key, "")

    def id_field(key):
        return ed.integer(get(key), key.replace("_", " ").capitalize(), 1)

    if action == "decide":
        ed.decide(db, id_field("version_id"), get("decision"), get("actor"), get("reason"),
                  get("rating"), config=store.config)
    elif action == "competitor":
        ed.add_competitor(db, get("platform"), get("handle"), get("url"), get("reason"))
    elif action == "remove":
        ed.remove_competitor(db, id_field("version_id"))
    elif action == "observation":
        ed.record_observation(db, id_field("competitor"), get("url"), get("collected"), get("topic"),
                              get("hook"), get("seconds"), get("narration"), get("visual"),
                              get("views"), get("engagement"))
    elif action == "niche":
        ed.niche_recommendation(db, get("interest"))
    elif action in {"brand", "setup"}:
        fields = {name: get(name) or default for name, default in studio.BRAND_DEFAULTS.items()}
        if get("save_as_preset"):
            preset_id = ed.integer(get("preset_id"), "Ön ayar", 1, optional=True)
            # Validate exactly as a real brand would, without producing an approval row.
            fields["speed"] = studio.speech_rate(fields["speed"])
            for key in studio.BRAND_DEFAULTS.keys() - {"speed"}:
                fields[key] = ed.clean(fields[key], key, 1400 if key == "rules" else 130)
            fields["audience"] = get("audience")
            studio.save_preset(db, get("preset_name"), fields, preset_id=preset_id)
        else:
            ed.brand_proposal(db, fields["name"], fields["tone"], fields["voice"],
                              fields["rules"], fields["accent"], fields["speed"])
            if action == "setup":
                ed.niche_recommendation(db, fields["interest"], audience=get("audience"))
    elif action == "topic":
        topic_id = ed.integer(get("topic_id"), "Konu", 1, optional=True)
        if topic_id and backlog.latest(db, topic_id):
            raise RuleError("İçe aktarılan konuyu video taslağı formundan güncelle.")
        studio.upsert_topic(db, get("topic"), get("brief"), get("priority") or 0, topic_id)
    elif action == "edit_imported":
        current = backlog.latest(db, id_field("topic_id"))
        if not current:
            raise RuleError("İçe aktarılan taslak bulunamadı.")
        if "record" in form:
            record = backlog.json_input(get("record").encode("utf-8"))
        else:
            record = current["data"]
            for field in ("topic", "hook", "category"):
                record[field] = get(field)
            priority = ed.integer(get("priority"), "Öncelik", 0, 10)
            if "priority" in record or priority:
                record["priority"] = priority
            record["target_duration_seconds"] = ed.integer(get("target_duration_seconds"), "Hedef süre", 5, 90)
            production = record["production"]
            for field in ("voice", "visual_style"):
                production[field] = get(field)
            speed = studio.speech_rate(get("speed"))
            if speed != production.get("speed", 1.0):
                production["speed"] = speed
            preset = get("preset")
            if preset != production.get("preset", "explainer"):
                production["preset"] = preset
            resolution = get("resolution")
            if resolution not in {"720", "1080"}:
                raise RuleError("Desteklenen bir çözünürlük seç.")
            production["resolution"] = [1080, 1920] if resolution == "1080" else [720, 1280]
            publication = record["publication"]
            publication["caption"] = get("publication_caption") or None
            for index, scene in enumerate(record["scenes"], 1):
                for field in ("title", "script", "caption", "asset_search_terms"):
                    scene[field] = get(f"scene_{index}_{field}")
        record = backlog.validate_record(record, "Video")
        if backlog.key(record["id"], "id") != current["external_id"]:
            raise RuleError("Video kimliği değiştirilemez.")
        backlog.save_record(db, record, expected=id_field("source_revision"))
    elif action == "topic_status":
        studio.topic_status(db, id_field("topic_id"), get("status"))
    elif action == "production_options":
        preset = get("preset")
        if preset not in studio.PRESETS:
            raise RuleError("Geçerli bir üretim ön ayarı seç.")
        music_id = ed.integer(get("music_id"), "Müzik", 1, optional=True)
        if music_id is not None:
            prod.get_asset(db, music_id, "music")
        provider, model = get("text_provider"), get("text_model").strip()
        if provider not in {"", "ollama", "claude"} or (model and
                (not re.fullmatch(r"[\w.:-]{1,100}", model) or "cloud" in model.casefold())):
            raise RuleError("Desteklenen bir sağlayıcı ve model adı gir.")
        set_setting(db, "production_preset", preset)
        set_setting(db, "music_id", music_id)
        set_setting(db, "use_backlog", get("use_backlog") == "yes")
        set_setting(db, "preferred_text_provider", provider or None)
        set_setting(db, "preferred_text_model", model or None)
    elif action == "postiz_draft":
        if get("authorized") != "yes":
            raise RuleError("Postiz’e medya ve taslak aktarmaya açıkça izin ver.")
        from .postiz import queue_draft
        queue_draft(db, store.config, id_field("publication_id"))
    elif action == "strategy":
        ed.strategy_recommendation(db)
    elif action == "start":
        prod.start_project(db, store.config)
    elif action == "start_topic":
        prod.start_project(db, store.config, topic_id=id_field("topic_id"))
    elif action == "revise":
        values = {key: get(key) for key in ("title", "script", "caption", "visual_id", "audio_id")}
        if "visual_query" in form:
            values["visual_query"] = get("visual_query")
        if get("claim"):
            values["claims"] = [{"claim": get("claim"), "url": get("url"), "excerpt": get("excerpt")}]
        elif get("clear_claims"):
            values["claims"] = []
        prod.revise_scene(db, id_field("project"), id_field("revision"), id_field("index"), values, get("reason"))
    elif action == "job":
        control(db, id_field("job_id"), get("control"))
    elif action in {"stop", "pause"}:
        enabled = get("value") == "on"
        set_setting(db, action, enabled)
        event(db, "operator." + action, enabled=enabled)
    elif action == "budget":
        ed.budget_proposal(db, get("day"), get("month"))
    elif action == "expense":
        dist.expense_proposal(db, get("operation"), get("actual"), get("reason"))
    elif action == "schedule":
        dist.schedule(db, store.config, id_field("version_id"), get("platform"), live=get("live") == "yes")
    elif action == "receipt":
        dist.confirm_published(db, store.config, id_field("publication_id"), get("external_id"), get("when"))
    elif action == "no_receipt":
        dist.abandon_upload(db, id_field("publication_id"), get("reason"))
    elif action == "comment":
        dist.comment_proposal(db, id_field("publication_id"), get("external_id"), get("comment"), get("reply"))
    elif action == "metrics":
        dist.record_metrics(db, id_field("publication_id"), get("collected"), get("source"),
                            {key: get(key) for key in dist.METRICS})
    elif action == "report":
        dist.weekly_report(db, store.config)
    elif action == "strategy_change":
        opt.strategy_change(db, id_field("report_id"), get("topic"), get("goal"))
    elif action == "experiment":
        opt.create_experiment(db, get("platform"), get("name"), get("hypothesis"),
                              get("control"), get("variant"), get("target"))
    elif action == "end_experiment":
        opt.end_experiment(db, id_field("experiment_id"))
    elif action == "automation":
        for key in ("daily_production", "collect_metrics", "weekly_reports"):
            set_setting(db, key, get(key) == "yes")
        set_setting(db, "auto_platforms", [key for key in PLATFORMS if get("auto_" + key) == "yes"])
        event(db, "operator.automation")
    elif action == "sponsorship":
        ed.propose(db, "sponsorship", ed.clean(get("name"), "Sponsor", 100),
                   {"name": ed.clean(get("name"), "Sponsor", 100), "terms": ed.clean(get("reason"), "Terms", 2400)})
    else:
        raise RuleError("Bilinmeyen işlem")
