CREATE TABLE IF NOT EXISTS studio_preferences (
    name TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_presets (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, options TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_topics (
    id INTEGER PRIMARY KEY, identity TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
    script TEXT NOT NULL, source TEXT NOT NULL, options TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_topic_versions (
    topic_id INTEGER NOT NULL REFERENCES studio_topics(id), version INTEGER NOT NULL,
    title TEXT NOT NULL, script TEXT NOT NULL, source TEXT NOT NULL, options TEXT NOT NULL,
    created REAL NOT NULL, PRIMARY KEY(topic_id,version)
);
CREATE TABLE IF NOT EXISTS studio_assets (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, relative_path TEXT NOT NULL UNIQUE, digest TEXT NOT NULL,
    title TEXT NOT NULL, source TEXT NOT NULL, license TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_jobs (
    id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL REFERENCES studio_topics(id),
    version INTEGER NOT NULL, batch TEXT NOT NULL, payload TEXT NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, finished REAL, lease_until REAL,
    error TEXT, cost_microusd INTEGER NOT NULL DEFAULT 0, token TEXT
);
CREATE INDEX IF NOT EXISTS studio_job_queue ON studio_jobs(status,id);
CREATE TABLE IF NOT EXISTS studio_job_progress (
    job_id INTEGER PRIMARY KEY REFERENCES studio_jobs(id), percent INTEGER NOT NULL, label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_videos (
    id INTEGER PRIMARY KEY, job_id INTEGER REFERENCES studio_jobs(id), title TEXT NOT NULL,
    mp4 TEXT NOT NULL UNIQUE, subtitles TEXT, poster TEXT, duration REAL, created REAL NOT NULL
);
