from dataclasses import dataclass
import logging
import sqlite3
from threading import Event, Thread
import time
from uuid import uuid4

from .db import RuleError, Store, decode, encode, event, setting


@dataclass(frozen=True)
class Job:
    id: int
    kind: str
    payload: dict
    token: str
    attempts: int


def enqueue(db, kind: str, key: str, payload: dict, *, available=None, max_attempts=3):
    now = time.time()
    row = db.execute(
        """INSERT INTO jobs(job_key,kind,payload,available,max_attempts,created)
           VALUES(?,?,?,?,?,?) ON CONFLICT(job_key) DO NOTHING RETURNING id""",
        (key, kind, encode(payload), now if available is None else available, max_attempts, now)
    ).fetchone()
    if row:
        event(db, "job.queued", job_id=row["id"], kind=kind)
        return row["id"]
    existing = db.execute("SELECT id,kind,payload FROM jobs WHERE job_key=?", (key,)).fetchone()
    if existing["kind"] != kind or decode(existing["payload"]) != payload:
        raise RuleError("A different task already uses this request key")
    return existing["id"]


def claim(store: Store, *, lease=90):
    with store.tx() as db:
        if setting(db, "stop", False) or setting(db, "pause", False):
            return None
        now = time.time()
        expired = db.execute(
            """UPDATE jobs SET status=CASE WHEN attempts>=max_attempts THEN 'failed' ELSE 'queued' END,
               token=NULL,lease_until=NULL,error='Worker lease expired'
               WHERE status='running' AND lease_until<=? RETURNING id,status""", (now,)
        ).fetchall()
        for row in expired:
            db.execute("""UPDATE postiz_drafts SET status='uncertain' WHERE job_id=?
                          AND status IN ('uploading','creating')""", (row["id"],))
            event(db, "job.lease_expired", job_id=row["id"], status=row["status"])
        token = uuid4().hex
        row = db.execute(
            """UPDATE jobs SET status='running',token=?,lease_until=?,attempts=attempts+1
               WHERE id=(SELECT id FROM jobs WHERE status='queued' AND available<=? AND
               attempts<max_attempts ORDER BY available,id LIMIT 1) RETURNING *""",
            (token, now + lease, now)
        ).fetchone()
        if row:
            event(db, "job.running", job_id=row["id"], attempt=row["attempts"])
            return Job(row["id"], row["kind"], decode(row["payload"]), token, row["attempts"])
        return None


def owns(db, job):
    return db.execute(
        "SELECT * FROM jobs WHERE id=? AND token=? AND status='running' AND lease_until>?",
        (job.id, job.token, time.time())
    ).fetchone()


def checkpoint(db, job):
    if not owns(db, job):
        raise RuleError("Job is no longer active")
    if setting(db, "stop", False) or setting(db, "pause", False):
        raise InterruptedError("Workflow paused by operator")


def control(db, job_id: int, action: str):
    transitions = {
        "pause": ("paused", ("queued", "running")),
        "resume": ("queued", ("paused",)),
        "cancel": ("cancelled", ("queued", "paused", "running", "failed")),
        "retry": ("queued", ("failed", "cancelled")),
    }
    if action not in transitions:
        raise RuleError("Unknown workflow action")
    target, sources = transitions[action]
    row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row or row["status"] not in sources:
        raise RuleError("This workflow cannot change to the requested state")
    if row["kind"] == "postiz_draft" and db.execute(
        "SELECT 1 FROM postiz_drafts WHERE job_id=? AND status IN ('uploading','creating')", (job_id,)
    ).fetchone():
        raise RuleError("Postiz aktarımı başladı. Sonucu doğrulamadan bu işi değiştirme.")
    if row["kind"] == "publication":
        item = db.execute("SELECT * FROM publications WHERE job_id=?", (job_id,)).fetchone()
        if not item or item["status"] not in {"scheduled", "cancelled"}:
            raise RuleError("This publication has crossed the delivery boundary or is stale")
        if action == "retry" and db.execute(
            """SELECT 1 FROM publications WHERE project=? AND platform=? AND id!=?
               AND status IN ('scheduled','running','published','uploaded_private','uncertain')""",
            (item["project"], item["platform"], item["id"])
        ).fetchone():
            raise RuleError("A newer or delivered publication already exists for this platform")
        db.execute("UPDATE publications SET status=? WHERE id=?",
                   ("cancelled" if action == "cancel" else "scheduled", item["id"]))
    attempts = min(row["attempts"], row["max_attempts"] - 1) if action in {"retry", "resume"} else row["attempts"]
    available = time.time() if action == "retry" else row["available"]
    db.execute("UPDATE jobs SET status=?,attempts=?,available=?,token=NULL,lease_until=NULL WHERE id=?",
               (target, attempts, available, job_id))
    event(db, "job." + action, job_id=job_id)


def run_once(store: Store, handlers: dict) -> bool:
    job = claim(store)
    if job is None:
        return False
    done = Event()

    def renew():
        while not done.wait(20):
            try:
                with store.tx() as db:
                    if not owns(db, job):
                        return
                    db.execute("UPDATE jobs SET lease_until=? WHERE id=?", (time.time() + 90, job.id))
            except sqlite3.Error:
                logging.getLogger("agency").warning("Job lease renewal failed")

    heartbeat = Thread(target=renew, daemon=True)
    heartbeat.start()
    status, result, error = "completed", None, None
    try:
        # Long-running handlers prepare resources outside a transaction, then return
        # a function whose writes commit atomically with the job completion record.
        commit = handlers[job.kind](store, job)
        with store.tx() as db:
            checkpoint(db, job)
            result = commit(db)
            finish(db, job, status, result, error)
    except InterruptedError as exc:
        status, error = "queued", str(exc)
    except RuleError as exc:
        status, error = "failed", str(exc)
    except Exception as exc:
        status, error = "retry", type(exc).__name__
    finally:
        done.set()
        heartbeat.join()
    if status != "completed":
        with store.tx() as db:
            if owns(db, job):
                finish(db, job, status, result, error)
    return True


def finish(db, job, status, result, error):
    row = owns(db, job)
    if not row:
        return
    available = row["available"]
    attempts = row["attempts"]
    if status == "retry":
        status = "failed" if attempts >= row["max_attempts"] else "queued"
        available = time.time() + 2 ** min(attempts, 8)
    elif status == "queued":
        attempts -= 1
    db.execute("""UPDATE jobs SET status=?,result=?,error=?,available=?,attempts=?,
                  token=NULL,lease_until=NULL WHERE id=?""",
               (status, encode(result), error, available, attempts, job.id))
    event(db, "job." + status, job_id=job.id)
