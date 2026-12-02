from datetime import datetime
from io import BytesIO
import json
from secrets import compare_digest, token_urlsafe

from flask import Flask, abort, flash, redirect, render_template, request, send_file, session, url_for
from werkzeug.utils import secure_filename

from .engine import detect, run_engine
from .media import import_url
from .scenes import build_scenes, scene_overrides
from .settings import NARRATORS, TRANSITIONS, VOICES, read_settings
from .store import (PORTABLE_SETTINGS, StudioError, enqueue, import_topics, preferences, presets, rows,
                    save_preferences, save_preset, save_topic, topic, topic_settings, unpack, upload)


NAV = (("create", "Video Oluştur"), ("media", "Medya Kütüphanesi"),
       ("videos", "Videolarım"), ("settings", "Ayarlar"))
TITLES = dict(NAV)


def create_app(store):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=token_urlsafe(32), MAX_CONTENT_LENGTH=50_000_000,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"])

    @app.before_request
    def protect():
        session.setdefault("csrf", token_urlsafe(32))
        if request.method == "POST" and not compare_digest(session["csrf"], request.form.get("csrf", "")):
            abort(403)

    @app.after_request
    def secure(response):
        response.headers["Content-Security-Policy"] = ("default-src 'self'; object-src 'none'; "
                                                       "frame-ancestors 'none'; form-action 'self'; base-uri 'none'; "
                                                       "media-src 'self' blob:")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.template_filter("date_tr")
    def date_tr(value):
        return datetime.fromtimestamp(value).strftime("%d.%m.%Y · %H:%M")

    @app.get("/konular")
    def archived_topics_url():
        return redirect(url_for("page", page="create", _anchor="projeler"))

    @app.get("/kutuphane")
    def archived_library_url():
        return redirect(url_for("page", page="videos"))

    @app.get("/", defaults={"page": "create"})
    @app.get("/olustur", defaults={"page": "create"})
    @app.get("/medya", defaults={"page": "media"})
    @app.get("/videolar", defaults={"page": "videos"})
    @app.get("/ayarlar", defaults={"page": "settings"})
    def page(page):
        with store.connection() as db:
            prefs = preferences(db)
            context = {"prefs": prefs, "nav": NAV, "page": page, "title": TITLES[page],
                       "narrators": NARRATORS, "transitions": TRANSITIONS, "default_voices": VOICES,
                       "form_settings": prefs}
            if page in {"media", "create", "settings"}:
                context["assets"] = rows(db, "SELECT * FROM studio_assets ORDER BY title COLLATE NOCASE")
            if page == "create":
                ident = request.args.get("id", type=int)
                context["projects"] = rows(db, "SELECT id,title,script,version FROM studio_topics ORDER BY updated DESC,id DESC")
                context.update(item=None, scenes=[])
                if ident:
                    try:
                        item = topic(db, ident)
                    except StudioError:
                        abort(404)
                    context.update(item=item, form_settings=topic_settings(db, item), scenes=build_scenes(item))
            if page in {"create", "settings"}:
                context["presets"] = presets(db)
                ident = request.args.get("preset", type=int)
                picked = next((item for item in context["presets"] if item["id"] == ident), None)
                context["picked"] = picked
                if picked:
                    context["form_settings"] = {**context["form_settings"], **picked["options"]}
            if page == "videos":
                context["jobs"] = [unpack(row) for row in db.execute("""SELECT j.*,p.percent,p.label FROM studio_jobs j
                                   LEFT JOIN studio_job_progress p ON p.job_id=j.id ORDER BY j.id DESC LIMIT 12""")]
                context["busy"] = db.execute("SELECT 1 FROM studio_jobs WHERE status IN ('queued','running')").fetchone()
                context["videos"] = rows(db, """SELECT v.*,j.cost_microusd FROM studio_videos v
                                                LEFT JOIN studio_jobs j ON j.id=v.job_id
                                                ORDER BY v.created DESC,v.id DESC""")
        if page in {"settings", "create"}:
            context["services"] = detect()
        return render_template("studio_single.html", **context)

    def location(name, ident=None):
        options = {"id": ident} if ident else {}
        return url_for("page", page=name, **options)

    @app.post("/islem/<action>")
    def action(action):
        form = request.form
        target = form.get("page", "create")
        if target not in TITLES:
            abort(400)
        ident = form.get("topic_id", type=int)
        try:
            if action in {"settings", "theme", "preset"}:
                with store.connection(write=True) as db:
                    prefs = preferences(db)
                    if action == "theme":
                        save_preferences(db, {**prefs, "theme": "dark" if prefs["theme"] == "light" else "light"})
                    else:
                        values = read_settings(form, prefs)
                        if action == "preset":
                            save_preset(db, form.get("preset_name", ""), values)
                            flash("Üretim ön ayarı kaydedildi.")
                        else:
                            save_preferences(db, values)
                            flash("Tercihler kaydedildi.")
            elif action == "import":
                source = request.files.get("file")
                if not source:
                    raise StudioError("Bir JSON dosyası seç.")
                with store.connection(write=True) as db:
                    added = import_topics(db, source.read(4_000_001))
                flash(f"{added} yeni proje eklendi. Var olan kimlikler güncellendi.")
            elif action == "asset":
                item = request.files.get("file")
                url = form.get("url", "").strip()
                args = (store, form.get("kind"), form.get("title"))
                attribution = form.get("source", "")
                license_name = form.get("license", "")
                if item and not url:
                    upload(*args, attribution, license_name, item)
                elif url and not item:
                    import_url(*args, url, attribution, license_name)
                else:
                    raise StudioError("Bir medya dosyası veya bir HTTPS bağlantısı gir.")
                flash("Medya kütüphaneye eklendi.")
            elif action == "batch":
                try:
                    selected = [int(value) for value in form.getlist("selected")]
                except ValueError as exc:
                    raise StudioError("Geçerli projeler seç.") from exc
                with store.connection(write=True) as db:
                    count = enqueue(db, selected)
                flash(f"{count} video işi kuyruğa alındı.")
                target = "videos"
            elif action in {"save", "produce", "preview"}:
                with store.connection() as db:
                    existing = topic(db, ident) if ident else None
                    options = read_settings(form, topic_settings(db, existing) if existing else preferences(db))
                if action == "preview":
                    if options["renderer"] == "hyperframes":
                        voice = options["voice"] if options["voice"].startswith(("am_", "af_", "bm_", "bf_")) else "am_adam"
                        options = {**options, "language": "en", "narrator": "kokoro", "voice": voice}
                    sample = ("This is how the selected narrator sounds at this speed."
                              if options["language"] == "en" else "Bu, seçilen anlatıcının bu hızdaki örnek sesidir.")
                    audio = run_engine(store, "preview", {"script": sample, "settings": options})
                    return send_file(BytesIO(audio), mimetype="audio/mpeg", max_age=0)
                title, script = form.get("title", ""), form.get("script", "")
                source = {**(existing["source"] if existing else {}), "notes": form.get("notes", "")[:6000]}
                if options["renderer"] == "hyperframes" and "animation_code" in form:
                    from .hyperframes import validate_options
                    source["hyperframes"] = {**source.get("hyperframes", {}),
                                             "code": form["animation_code"], "sfx": form.get("animation_sfx") == "yes"}
                    validate_options(source)
                source["studio_scene_overrides"] = scene_overrides(form, {"script": script, "source": source})
                with store.connection(write=True) as db:
                    if existing and topic(db, ident)["version"] != form.get("version", existing["version"], type=int):
                        raise StudioError("Taslak başka bir işlemde değişti. Sayfayı yenile.")
                    ident = save_topic(db, title, script, existing=existing, options=options, source=source)
                    if action == "produce":
                        enqueue(db, [ident])
                if action == "produce":
                    flash("Video üretimi kuyruğa alındı.")
                    return redirect(location("videos"), 303)
                flash("Taslak kaydedildi.")
            elif action == "cost":
                try:
                    from decimal import Decimal, InvalidOperation
                    amount = Decimal(form.get("usd", "").replace(",", "."))
                    if not amount.is_finite() or not 0 <= amount <= 100_000:
                        raise InvalidOperation
                except (InvalidOperation, ValueError) as exc:
                    raise StudioError("Geçerli bir USD tutarı gir.") from exc
                with store.connection(write=True) as db:
                    db.execute("UPDATE studio_jobs SET cost_microusd=? WHERE id=? AND status='completed'",
                               (round(amount * 1_000_000), form.get("job_id", type=int)))
                flash("Maliyet kaydedildi.")
            else:
                abort(404)
        except StudioError as exc:
            if action == "preview":
                return str(exc), 422, {"Content-Type": "text/plain; charset=utf-8"}
            flash(str(exc), "error")
        return redirect(location(target, ident if target == "create" else None), 303)

    @app.get("/medya/<int:ident>")
    def asset_preview(ident):
        with store.connection() as db:
            asset = db.execute("SELECT * FROM studio_assets WHERE id=?", (ident,)).fetchone()
        if not asset:
            abort(404)
        try:
            file = store.path(asset["relative_path"])
        except StudioError:
            abort(404)
        if file.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".webm", ".mp3", ".wav", ".m4a"}:
            abort(404)
        return send_file(file, conditional=True, max_age=0)

    @app.get("/video/<int:ident>/<kind>")
    def media(ident, kind):
        if kind not in {"mp4", "poster", "subtitles", "sources"}:
            abort(404)
        with store.connection() as db:
            row = db.execute("SELECT * FROM studio_videos WHERE id=?", (ident,)).fetchone()
        if not row:
            abort(404)
        try:
            path = (str(store.path(row["mp4"]).parent.relative_to(store.data) / "kaynaklar.json")
                    if kind == "sources" else row[kind])
            file = store.path(path) if path else None
        except StudioError:
            abort(404)
        if not file:
            abort(404)
        name = f"{secure_filename(row['title']) or 'video'}-{ident}.mp4" if kind == "mp4" else file.name
        return send_file(file, conditional=True, max_age=0,
                         mimetype={"mp4": "video/mp4", "poster": "image/jpeg", "subtitles": "application/x-subrip",
                                   "sources": "application/json"}[kind],
                         as_attachment=request.args.get("indir") == "1" or kind in {"subtitles", "sources"},
                         download_name=name)

    @app.get("/konular.json")
    def export_topics():
        with store.connection() as db:
            topics = [unpack(row) for row in db.execute("SELECT * FROM studio_topics ORDER BY id")]
        data = {"schema_version": "1.0", "videos": [{**item["source"],
                "id": item["identity"].removeprefix("json:"), "topic": item["title"], "script": item["script"],
                "studio_settings": {key: value for key, value in item["options"].items() if key in PORTABLE_SETTINGS}}
                for item in topics]}
        return send_file(BytesIO(json.dumps(data, ensure_ascii=False, indent=2).encode()),
                         mimetype="application/json", as_attachment=True, download_name="konular.json", max_age=0)

    return app
