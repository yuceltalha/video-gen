from threading import Event, Thread
import time
from uuid import uuid4

from .engine import run_engine
from .store import StudioError, unpack


LEASE = 120


def claim(db):
    now = time.time()
    db.execute("""UPDATE studio_jobs SET status='queued',token=NULL,lease_until=NULL
                  WHERE status='running' AND lease_until<?""", (now,))
    row = db.execute("""UPDATE studio_jobs SET status='running',token=?,lease_until=?
                      WHERE id=(SELECT id FROM studio_jobs WHERE status='queued' ORDER BY id LIMIT 1)
                      RETURNING *""", (uuid4().hex, now+LEASE)).fetchone()
    return unpack(row) if row else None


def inputs(db, store, job):
    payload = job["payload"]
    settings = payload["settings"]
    visuals, music = [], None
    for asset_id, kind in [(value, "visual") for value in settings.get("visuals", [])] + (
        [(settings["music"], "music")] if settings.get("music") else []
    ):
        asset = db.execute("SELECT * FROM studio_assets WHERE id=? AND kind=?", (asset_id, kind)).fetchone()
        if not asset:
            raise StudioError("Seçilen medya artık kullanılamıyor.")
        media = {**dict(asset), "path": str(store.path(asset["relative_path"]))}
        if kind == "music":
            music = media
        else:
            visuals.append(media)
    return {**payload, "visuals": visuals, "music": music}


def run_once(store):
    with store.connection(write=True) as db:
        job = claim(db)
    if not job:
        return False
    stopped = Event()

    def heartbeat():
        while not stopped.wait(25):
            with store.connection(write=True) as db:
                if not db.execute("""UPDATE studio_jobs SET lease_until=?
                                     WHERE id=? AND token=? AND status='running'""",
                                  (time.time()+LEASE, job["id"], job["token"])).rowcount:
                    return

    thread = Thread(target=heartbeat, daemon=True)
    thread.start()
    error, files = None, []
    try:
        directory = store.output / f"{job['id']:05d}-{job['token'][:8]}"
        directory.mkdir()
        with store.connection() as db:
            payload = inputs(db, store, job)
        result = run_engine(store, "video", payload, output=directory)
        for item in result["videos"]:
            files.append((store.relative(directory / item["mp4"]),
                          store.relative(directory / item["subtitles"]) if item["subtitles"] else None,
                          store.relative(directory / item["poster"]), item["duration"]))
    except Exception as exc:
        error = str(exc)[:650] or type(exc).__name__
    finally:
        stopped.set()
        thread.join()
    with store.connection(write=True) as db:
        if db.execute("""UPDATE studio_jobs SET status=?,finished=?,error=?,lease_until=NULL,token=NULL
                         WHERE id=? AND token=?""",
                      ("failed" if error else "completed", time.time(), error, job["id"], job["token"])).rowcount:
            for file in files:
                db.execute("""INSERT INTO studio_videos(job_id,title,mp4,subtitles,poster,duration,created)
                              VALUES(?,?,?,?,?,?,?)""", (job["id"], job["payload"]["title"], *file, time.time()))
    return True


def work(store, stop=None):
    stop = stop or Event()
    while not stop.is_set():
        if not run_once(store):
            stop.wait(1)
