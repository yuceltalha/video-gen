CREATE TABLE IF NOT EXISTS topic_backlog (
    id INTEGER PRIMARY KEY, topic TEXT NOT NULL, topic_key TEXT NOT NULL UNIQUE,
    brief TEXT NOT NULL, priority INTEGER NOT NULL, status TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS project_options (
    project_id INTEGER PRIMARY KEY REFERENCES projects(id),
    topic_id INTEGER REFERENCES topic_backlog(id), options TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS brand_presets (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_evidence (
    id INTEGER PRIMARY KEY, competitor INTEGER NOT NULL REFERENCES versions(id),
    source TEXT NOT NULL, attribution TEXT NOT NULL, license TEXT NOT NULL,
    notes TEXT NOT NULL, transcript TEXT NOT NULL, visual_summary TEXT NOT NULL,
    collected REAL NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS research_search USING fts5(notes, transcript, visual_summary, tokenize='unicode61');
CREATE TABLE IF NOT EXISTS postiz_drafts (
    publication INTEGER PRIMARY KEY REFERENCES publications(id),
    status TEXT NOT NULL, external_id TEXT, asset_path TEXT, job_id INTEGER REFERENCES jobs(id),
    integration_id TEXT NOT NULL, created REAL NOT NULL
);
