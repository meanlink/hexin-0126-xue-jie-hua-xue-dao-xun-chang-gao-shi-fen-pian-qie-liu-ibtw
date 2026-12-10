CREATE TABLE leases_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    minimum INTEGER NOT NULL CHECK (minimum BETWEEN 0 AND 10000000),
mutable INTEGER NOT NULL CHECK (mutable IN (0,1)),
purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 1 AND 400),
write_mode TEXT NOT NULL,
gap_policy TEXT NOT NULL,
feeds_ref TEXT NOT NULL,
feeds_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES leases_revisions (ref, revision),
FOREIGN KEY (feeds_ref,feeds_revision) REFERENCES feeds_revisions (ref, revision)
);
CREATE INDEX leases_unwithdrawn_reference ON leases_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX leases_by_timestamp ON leases_revisions (recorded_at, ref, revision);
CREATE VIEW leases_current AS
    SELECT r.* FROM leases_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM leases_revisions AS v WHERE v.ref=r.ref
    );
