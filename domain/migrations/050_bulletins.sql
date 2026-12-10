CREATE TABLE bulletins_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    scheduled INTEGER NOT NULL CHECK (scheduled IN (0,1)),
pass_kind TEXT NOT NULL CHECK(length(pass_kind) BETWEEN 1 AND 400),
report_window INTEGER NOT NULL CHECK (report_window BETWEEN 5 AND 180),
publication_mode TEXT NOT NULL,
operator_check INTEGER NOT NULL CHECK (operator_check IN (0,1)),
runs_ref TEXT NOT NULL,
runs_revision INTEGER NOT NULL,
leases_ref TEXT NOT NULL,
leases_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES bulletins_revisions (ref, revision),
FOREIGN KEY (runs_ref,runs_revision) REFERENCES runs_revisions (ref, revision),
FOREIGN KEY (leases_ref,leases_revision) REFERENCES leases_revisions (ref, revision)
);
CREATE INDEX bulletins_unwithdrawn_reference ON bulletins_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX bulletins_by_timestamp ON bulletins_revisions (recorded_at, ref, revision);
CREATE VIEW bulletins_current AS
    SELECT r.* FROM bulletins_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM bulletins_revisions AS v WHERE v.ref=r.ref
    );


CREATE TABLE patrol_stream_events (
    feed TEXT NOT NULL,
    version INTEGER NOT NULL,
    sequence INTEGER NOT NULL CHECK(sequence>0),
    trail TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('open','closed','inspection')),
    PRIMARY KEY(feed,version,sequence),
    FOREIGN KEY(feed,version) REFERENCES feeds_revisions(ref,revision)
);
CREATE INDEX ski_latest_by_trail ON patrol_stream_events(trail,feed,version,sequence DESC);
CREATE TABLE local_patrol_closures(
    notice TEXT PRIMARY KEY,
    trail TEXT NOT NULL,
    reason TEXT NOT NULL CHECK(length(reason)>0)
);
CREATE INDEX ski_local_patrol_trail ON local_patrol_closures(trail,notice);
