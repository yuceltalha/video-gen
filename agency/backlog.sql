CREATE TABLE IF NOT EXISTS backlog_documents (
    id INTEGER PRIMARY KEY, digest TEXT UNIQUE NOT NULL, data TEXT NOT NULL, imported REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS backlog_records (
    external_id TEXT PRIMARY KEY, topic_id INTEGER NOT NULL UNIQUE REFERENCES topic_backlog(id)
);
CREATE TABLE IF NOT EXISTS backlog_revisions (
    id INTEGER PRIMARY KEY, external_id TEXT NOT NULL REFERENCES backlog_records(external_id),
    number INTEGER NOT NULL, digest TEXT NOT NULL, data TEXT NOT NULL,
    created REAL NOT NULL, UNIQUE(external_id, number)
);
CREATE INDEX IF NOT EXISTS backlog_revisions_digest ON backlog_revisions(external_id,digest);
CREATE TABLE IF NOT EXISTS backlog_assets (
    asset_key TEXT PRIMARY KEY, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS backlog_projects (
    project_id INTEGER PRIMARY KEY REFERENCES projects(id),
    revision_id INTEGER NOT NULL UNIQUE REFERENCES backlog_revisions(id)
);
