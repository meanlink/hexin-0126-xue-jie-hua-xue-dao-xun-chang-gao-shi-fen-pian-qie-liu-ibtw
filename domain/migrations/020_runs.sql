CREATE TABLE runs_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    trail TEXT NOT NULL CHECK(length(trail) BETWEEN 1 AND 400),
grade TEXT NOT NULL CHECK(length(grade) BETWEEN 1 AND 400),
width INTEGER NOT NULL CHECK (width BETWEEN 1 AND 200),
routing_eligible INTEGER NOT NULL CHECK (routing_eligible IN (0,1)),
category TEXT NOT NULL,
zones_ref TEXT NOT NULL,
zones_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES runs_revisions (ref, revision),
FOREIGN KEY (zones_ref,zones_revision) REFERENCES zones_revisions (ref, revision)
);
CREATE INDEX runs_unwithdrawn_reference ON runs_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX runs_by_timestamp ON runs_revisions (recorded_at, ref, revision);
CREATE VIEW runs_current AS
    SELECT r.* FROM runs_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM runs_revisions AS v WHERE v.ref=r.ref
    );
