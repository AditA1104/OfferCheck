-- One-time operator migration on a new dedicated database. Never run on app startup.
BEGIN;
CREATE SCHEMA offercheck;
SET LOCAL search_path = offercheck;
CREATE TABLE policy (
 id INTEGER PRIMARY KEY CHECK (id=1),
 ceiling INTEGER NOT NULL CHECK (ceiling BETWEEN 1 AND 10000),
 trial INTEGER NOT NULL CHECK (trial BETWEEN 0 AND ceiling),
 enabled INTEGER NOT NULL CHECK (enabled IN (0,1)),
 expires BIGINT NOT NULL,
 key_tag TEXT NOT NULL CHECK (length(key_tag)=64)
);
CREATE TABLE runs (
 id TEXT PRIMARY KEY, scope TEXT NOT NULL, session TEXT NOT NULL,
 started BIGINT NOT NULL, held INTEGER NOT NULL CHECK (held>=0),
 active INTEGER NOT NULL CHECK (active IN (0,1)), invited INTEGER NOT NULL
);
CREATE TABLE calls (
 run TEXT NOT NULL REFERENCES runs(id), provider TEXT NOT NULL,
 stage TEXT NOT NULL CHECK (stage IN ('search','execute')),
 fingerprint TEXT, done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0,1))
);
CREATE UNIQUE INDEX unresolved ON calls(fingerprint) WHERE stage='execute' AND done=0;
CREATE UNIQUE INDEX once_per_run ON calls(run,fingerprint) WHERE stage='execute';
CREATE INDEX visitor ON runs(session,started);
CREATE INDEX scope_time ON runs(scope,started);
CREATE INDEX dispatches ON calls(run);
COMMIT;
