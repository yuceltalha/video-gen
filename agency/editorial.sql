CREATE TABLE IF NOT EXISTS versions (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, scope TEXT NOT NULL, number INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', data TEXT NOT NULL,
    created REAL NOT NULL, UNIQUE(kind,scope,number)
);
CREATE INDEX IF NOT EXISTS version_state ON versions(kind,scope,status,number);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES versions(id),
    action TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL,
    rating INTEGER CHECK(rating BETWEEN 1 AND 5), created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY, competitor INTEGER NOT NULL REFERENCES versions(id),
    source TEXT NOT NULL, collected TEXT NOT NULL, topic TEXT NOT NULL, hook TEXT NOT NULL,
    seconds INTEGER NOT NULL, narration TEXT NOT NULL, visual TEXT NOT NULL,
    views INTEGER, engagement INTEGER, UNIQUE(source,collected)
);

