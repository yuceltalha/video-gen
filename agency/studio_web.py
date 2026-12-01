from datetime import datetime
from io import BytesIO
import json
from secrets import compare_digest, token_urlsafe

from flask import Flask, abort, flash, redirect, render_template, request, send_file, session, url_for
from werkzeug.utils import secure_filename

from .engine import detect, run_engine
from .settings import NARRATORS, TRANSITIONS, VOICES, read_settings
from .store import (PORTABLE_SETTINGS, StudioError, enqueue, import_topics, imported_options, preferences, rows,
                    save_preferences, save_topic, topic, unpack, upload)


NAV = (("home", "Ana Sayfa"), ("create", "Video Oluştur"), ("topics", "Konu Listesi"),
       ("library", "Video Kütüphanesi"), ("settings", "Ayarlar"))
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

    @app.get("/", defaults={"page": "home"})
    @app.get("/olustur", defaults={"page": "create"})
    @app.get("/konular", defaults={"page": "topics"})
    @app.get("/kutuphane", defaults={"page": "library"})
    @app.get("/ayarlar", defaults={"page": "settings"})
    def page(page="home"):
        with store.connection() as db:
            prefs = preferences(db)
            context = {"prefs": prefs, "nav": NAV, "page": page, "title": TITLES[page],
                       "narrators": NARRATORS, "transitions": TRANSITIONS, "default_voices": VOICES}
            if page == "home":
                context["stats"] = {key: db.execute(sql).fetchone()[0] for key, sql in (
                    ("topics", "SELECT count(*) FROM studio_topics"),
                    ("videos", "SELECT count(*) FROM studio_videos"),
                    ("active", "SELECT count(*) FROM studio_jobs WHERE status IN ('queued','running')"))}
                context["videos"] = rows(db, "SELECT * FROM studio_videos ORDER BY created DESC,id DESC LIMIT 3")
            if page in {"home", "library"}:
                context["jobs"] = [unpack(row) for row in db.execute("SELECT * FROM studio_jobs ORDER BY id DESC LIMIT 10")]
                context["busy"] = any(item["status"] in {"queued", "running"} for item in context["jobs"])
            if page == "library":
                context["videos"] = rows(db, """SELECT v.*,j.cost_microusd FROM studio_videos v
                                                LEFT JOIN studio_jobs j ON j.id=v.job_id ORDER BY v.created DESC,v.id DESC""")
            if page == "topics":
                context["topics"] = rows(db, "SELECT id,title,identity,script,version FROM studio_topics ORDER BY id")
            if page in {"settings", "create"}:
                context["assets"] = rows(db, "SELECT id,kind,title,source,license FROM studio_assets ORDER BY title")
                context["form_settings"] = prefs
            topic_id = request.args.get("id", type=int)
            if page == "create":
                context["item"] = None
                if topic_id:
                    try:
                        item = topic(db, topic_id)
                    except StudioError:
                        abort(404)
                    context.update(item=item, form_settings={**prefs, **imported_options(item["source"]), **item["options"]})
        if page in {"settings", "create"}:
            context["services"] = detect()
        return render_template("studio_single.html", **context)

    def location(name, ident=None):
        options = {"id": ident} if ident else {}
        return url_for("page", page=name, **options)

    @app.post("/islem/<action>")
    def action(action):
        form = request.form
        target = form.get("page", "home")
        if target not in TITLES:
            abort(400)
        ident = form.get("topic_id", type=int)
        try:
            if action in {"settings", "theme"}:
                with store.connection(write=True) as db:
                    prefs = preferences(db)
                    values = read_settings(form, prefs) if action == "settings" else {
                        **prefs, "theme": "dark" if prefs["theme"] == "light" else "light"}
                    save_preferences(db, values)
                if action == "settings":
                    flash("Tercihler kaydedildi.")
            elif action == "import":
                source = request.files.get("file")
                if not source:
                    raise StudioError("Bir JSON dosyası seç.")
                with store.connection(write=True) as db:
                    added = import_topics(db, source.read(4_000_001))
                flash(f"{added} yeni konu eklendi.")
            elif action == "asset":
                item = request.files.get("file")
                if not item:
                    raise StudioError("Bir medya dosyası seç.")
                upload(store, form.get("kind"), form.get("title"), form.get("source"), form.get("license"), item)
                flash("Medya kütüphaneye eklendi.")
            elif action == "batch":
                try:
                    selected = [int(value) for value in form.getlist("selected")]
                except ValueError as exc:
                    raise StudioError("Geçerli konular seç.") from exc
                with store.connection(write=True) as db:
                    count = enqueue(db, selected)
                flash(f"{count} video işi kuyruğa alındı.")
                target = "library"
            elif action in {"save", "script", "produce", "preview"}:
                with store.connection() as db:
                    existing = topic(db, ident) if ident else None
                    prior = {**imported_options(existing["source"]), **existing["options"]} if existing else {}
                    options = read_settings(form, {**preferences(db), **prior})
                if action == "preview":
                    sample = ("This is how the selected narrator sounds at this speed."
                              if options["language"] == "en" else "Bu, seçilen anlatıcının bu hızdaki örnek sesidir.")
                    content = run_engine(store, "preview", {"script": sample, "settings": options})
                    return send_file(BytesIO(content), mimetype="audio/mpeg", max_age=0)
                title, script = form.get("title", ""), form.get("script", "")
                if action == "script":
                    from .store import text
                    script = run_engine(store, "script", {"title": text(title, "Konu", 220), "settings": options})["script"]
                with store.connection(write=True) as db:
                    if existing and topic(db, ident)["version"] != existing["version"]:
                        raise StudioError("Taslak başka bir işlemde değişti. Sayfayı yenile.")
                    source = {**(existing["source"] if existing else {}), "notes": form.get("notes", "")[:6000]}
                    ident = save_topic(db, title, script, existing=existing, options=options, source=source)
                    if action == "produce":
                        enqueue(db, [ident])
                if action == "produce":
                    flash("Video üretimi kuyruğa alındı.")
                    return redirect(location("library"), 303)
                flash("Senaryo oluşturuldu." if action == "script" else "Taslak kaydedildi.")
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
                               (round(amount*1_000_000), form.get("job_id", type=int)))
                flash("Maliyet kaydedildi.")
            else:
                abort(404)
        except StudioError as exc:
            if action == "preview":
                return str(exc), 422, {"Content-Type": "text/plain; charset=utf-8"}
            flash(str(exc), "error")
        return redirect(location(target, ident if target == "create" else None), 303)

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
