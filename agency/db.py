from contextlib import contextmanager
import json
import logging
from pathlib import Path
import sqlite3
import time

from .config import Config


class RuleError(ValueError):
    """An operator-visible validation or workflow failure."""


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def decode(value):
    return json.loads(value) if value is not None else None


def event(db, name: str, **detail):
    db.execute("INSERT INTO events (at,name,detail) VALUES (?,?,?)",
               (time.time(), name, encode(detail)))
    logging.getLogger("agency").info(encode({"event": name, **detail}))


class Store:
    def __init__(self, config: Config):
        self.config = config
        config.data.mkdir(parents=True, exist_ok=True)
        self.path = config.data / "agency.sqlite3"
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            for schema in sorted(Path(__file__).parent.glob("*.sql")):
                db.executescript(schema.read_text(encoding="utf-8"))

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            yield db
        finally:
            db.close()

    @contextmanager
    def tx(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()


def setting(db, key, default=None):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return decode(row["value"]) if row else default


def set_setting(db, key, value):
    db.execute("INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, encode(value)))

