CREATE TABLE IF NOT EXISTS experiments (
    id INTEGER PRIMARY KEY, strategy_id INTEGER NOT NULL REFERENCES versions(id),
    platform TEXT NOT NULL, title TEXT NOT NULL, control TEXT NOT NULL, variant TEXT NOT NULL,
    hypothesis TEXT NOT NULL, target INTEGER NOT NULL, seed TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active', created REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS active_experiment_per_studio
ON experiments(status) WHERE status='active';
CREATE TABLE IF NOT EXISTS assignments (
    experiment INTEGER NOT NULL REFERENCES experiments(id), project INTEGER PRIMARY KEY REFERENCES projects(id),
    arm TEXT NOT NULL CHECK(arm IN ('control','variant')), position INTEGER NOT NULL,
    UNIQUE(experiment,position)
);
CREATE TABLE IF NOT EXISTS provider_outputs (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id), data TEXT NOT NULL, usage TEXT NOT NULL
);
