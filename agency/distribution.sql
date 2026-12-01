CREATE TABLE IF NOT EXISTS publications (
    id INTEGER PRIMARY KEY, project INTEGER NOT NULL REFERENCES projects(id),
    version_id INTEGER NOT NULL REFERENCES versions(id), platform TEXT NOT NULL,
    status TEXT NOT NULL, scheduled REAL NOT NULL, mode TEXT NOT NULL, package TEXT NOT NULL,
    external_id TEXT, published REAL, job_id INTEGER REFERENCES jobs(id),
    UNIQUE(version_id,platform), UNIQUE(platform,external_id)
);
CREATE INDEX IF NOT EXISTS publication_project ON publications(project,platform,status);
CREATE TABLE IF NOT EXISTS publication_notes (
    publication INTEGER NOT NULL REFERENCES publications(id), created REAL NOT NULL, note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY, publication INTEGER NOT NULL REFERENCES publications(id),
    collected TEXT NOT NULL, source TEXT NOT NULL, data TEXT NOT NULL,
    UNIQUE(publication,collected,source)
);
