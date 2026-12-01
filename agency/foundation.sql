CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, at REAL NOT NULL, name TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY, job_key TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
    payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued', available REAL NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 3,
    lease_until REAL, token TEXT, error TEXT, result TEXT, created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS job_queue ON jobs(status,available);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY, operation TEXT UNIQUE NOT NULL, at REAL NOT NULL,
    day TEXT NOT NULL, month TEXT NOT NULL, category TEXT NOT NULL,
    estimate INTEGER NOT NULL CHECK(estimate>=0), actual INTEGER CHECK(actual>=0),
    status TEXT NOT NULL, usage TEXT
);

