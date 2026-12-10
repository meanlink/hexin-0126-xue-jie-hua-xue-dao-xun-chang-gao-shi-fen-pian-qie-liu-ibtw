CREATE TABLE zones_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resort TEXT NOT NULL CHECK(length(resort) BETWEEN 1 AND 400),
elevation INTEGER NOT NULL CHECK (elevation BETWEEN 0 AND 4000),
patrol_window INTEGER NOT NULL CHECK (patrol_window BETWEEN 5 AND 240),
summary TEXT NOT NULL,
min_visibility INTEGER NOT NULL CHECK (min_visibility BETWEEN 0 AND 1000),
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES zones_revisions (ref, revision)
);
CREATE INDEX zones_unwithdrawn_reference ON zones_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX zones_by_timestamp ON zones_revisions (recorded_at, ref, revision);
CREATE VIEW zones_current AS
    SELECT r.* FROM zones_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM zones_revisions AS v WHERE v.ref=r.ref
    );
