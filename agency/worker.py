from threading import Event, Thread
import time
from uuid import uuid4

from .engine import run_engine
from .store import unpack


LEASE = 120


def claim(db):
    now = time.time()
    db.execute("""UPDATE studio_jobs SET status='queued',token=NULL,lease_until=NULL
                  WHERE status='running' AND lease_until<?""", (now,))
    row = db.execute("""UPDATE studio_jobs SET status='running',token=?,lease_until=?
                      WHERE id=(SELECT id FROM studio_jobs WHERE status='queued' ORDER BY id LIMIT 1)
                      RETURNING *""", (uuid4().hex, now+LEASE)).fetchone()
    return unpack(row) if row else None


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
    payload = job["payload"]
    experimental = payload["settings"].get("renderer") == "hyperframes"

    def advance(percent, label):
        with store.connection(write=True) as db:
            db.execute("""INSERT INTO studio_job_progress(job_id,percent,label)
                          SELECT id,?,? FROM studio_jobs WHERE id=? AND token=? AND status='running'
                          ON CONFLICT(job_id) DO UPDATE SET percent=excluded.percent,label=excluded.label""",
                       (percent, label, job["id"], job["token"]))

    try:
        root = store.data / "experiments" / "hyperframes" if experimental else store.output
        directory = root / f"{job['id']:05d}-{job['token'][:8]}"
        directory.mkdir(parents=True)
        if experimental:
            from .hyperframes import render
            result = render(payload, directory, advance, snapshot=bool(payload["source"].get("hyperframes", {}).get("example")))
        else:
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
            if experimental and not error:
                db.execute("UPDATE studio_job_progress SET percent=100 WHERE job_id=?", (job["id"],))
            for file in files:
                db.execute("""INSERT INTO studio_videos(job_id,title,mp4,subtitles,poster,duration,created)
                              VALUES(?,?,?,?,?,?,?)""", (job["id"], job["payload"]["title"], *file, time.time()))
    return True


def work(store, stop=None):
    stop = stop or Event()
    while not stop.is_set():
        if not run_once(store):
            stop.wait(1)
