from datetime import datetime
import os
from secrets import compare_digest, token_urlsafe
from zoneinfo import ZoneInfo

from flask import (Flask, abort, flash, redirect, render_template, request, send_file,
                   session, url_for)

from . import editorial as ed
from . import production as prod
from . import distribution as dist
from . import optimization as opt
from .channels import PLATFORMS
from .db import RuleError, decode, set_setting, setting, event
from .jobs import control
from .research_import import import_observations


NAV = (
    ("Studio", (("dashboard", "Dashboard"), ("research", "Research"), ("competitors", "Competitors"),
                ("brand", "Brand identity"), ("strategy", "Content strategy"), ("calendar", "Content calendar"))),
    ("Production", (("production", "Production queue"), ("approvals", "Video & approvals"),
                    ("revisions", "Revision requests"), ("publication", "Publication"), ("comments", "Comment approval"))),
    ("Operations", (("performance", "Performance reports"), ("experiments", "Experiments"),
                    ("budget", "Budget"), ("workflows", "Workflow monitoring"), ("settings", "System settings"))),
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
        return datetime.fromtimestamp(value, ZoneInfo(store.config.timezone)).strftime("%b %d, %Y · %H:%M") if value else "—"

    @app.template_filter("label")
    def label(value):
        return str(value).replace("_", " ").capitalize()

    @app.get("/")
    @app.get("/<page>")
    def index(page="dashboard"):
        if page not in TITLES:
            abort(404)
        with store.connection() as db:
            data = context(db, store, page)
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
            if action == "asset":
                upload = request.files.get("file")
                if upload is None:
                    raise RuleError("Choose a media file")
                prod.add_asset(store, request.form.get("kind"), upload.read(12_000_001),
                               request.form.get("source"), request.form.get("license"))
            elif action == "import_observations":
                upload = request.files.get("file")
                if upload is None:
                    raise RuleError("Choose a CSV file")
                competitor = ed.integer(request.form.get("competitor"), "Competitor", 1)
                with store.tx() as db:
                    count = import_observations(db, competitor, upload.read(250_001))
                flash(f"Imported {count} observations.", "success")
                return redirect(url_for("index", page=page), code=303)
            else:
                with store.tx() as db:
                    handle(db, store, action, request.form)
            flash("Saved.", "success")
        except RuleError as exc:
            flash(str(exc), "error")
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
    elif action == "brand":
        ed.brand_proposal(db, get("name"), get("tone"), get("voice"), get("rules"), get("accent"))
    elif action == "strategy":
        ed.strategy_recommendation(db)
    elif action == "start":
        prod.start_project(db, store.config)
    elif action == "revise":
        values = {key: get(key) for key in ("title", "script", "caption", "visual_id", "audio_id")}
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
        raise RuleError("Unknown operation")
