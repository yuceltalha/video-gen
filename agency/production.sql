CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY, strategy_id INTEGER NOT NULL REFERENCES versions(id),
    brand_id INTEGER NOT NULL REFERENCES versions(id), topic TEXT NOT NULL,
    day TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
    UNIQUE(strategy_id,day)
);
CREATE TABLE IF NOT EXISTS cuts (
    project INTEGER NOT NULL REFERENCES projects(id), revision INTEGER NOT NULL,
    scenes TEXT NOT NULL, facts_id INTEGER NOT NULL REFERENCES versions(id),
    note TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(project,revision)
);
CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, source TEXT NOT NULL,
    license TEXT NOT NULL, sha256 TEXT NOT NULL, created REAL NOT NULL
);
