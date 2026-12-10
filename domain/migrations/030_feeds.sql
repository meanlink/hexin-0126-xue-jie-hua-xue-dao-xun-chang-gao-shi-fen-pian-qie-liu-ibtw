CREATE TABLE feeds_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    source_name TEXT NOT NULL CHECK(length(source_name) BETWEEN 1 AND 400),
checkpoint INTEGER NOT NULL CHECK (checkpoint BETWEEN 0 AND 10000000),
priority INTEGER NOT NULL CHECK (priority BETWEEN 0 AND 20),
trust_band TEXT NOT NULL,
priority_route INTEGER NOT NULL CHECK (priority_route IN (0,1)),
zones_ref TEXT NOT NULL,
zones_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES feeds_revisions (ref, revision),
FOREIGN KEY (zones_ref,zones_revision) REFERENCES zones_revisions (ref, revision)
);
CREATE INDEX feeds_unwithdrawn_reference ON feeds_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX feeds_by_timestamp ON feeds_revisions (recorded_at, ref, revision);
CREATE VIEW feeds_current AS
    SELECT r.* FROM feeds_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM feeds_revisions AS v WHERE v.ref=r.ref
    );
