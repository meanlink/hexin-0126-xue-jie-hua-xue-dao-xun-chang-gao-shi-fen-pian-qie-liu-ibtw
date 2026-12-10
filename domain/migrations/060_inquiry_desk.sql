-- 连续来源水位物化表：每个 feed 版本一行，避免查询时全表扫描事件流。
-- patrol_stream_events 仍为权威事件日志；本表只是增量维护的连续前缀缓存。
CREATE TABLE patrol_feed_watermarks (
    feed TEXT NOT NULL,
    version INTEGER NOT NULL,
    cursor INTEGER NOT NULL CHECK(cursor >= 0),
    gap INTEGER,
    PRIMARY KEY (feed, version),
    FOREIGN KEY (feed, version) REFERENCES feeds_revisions (ref, revision)
);

-- 每个巡场告示最多签认一个答询岗（一部答询电台）。
-- bulletin/trail 单列在各自的版本化表里不是唯一键，引用完整性由领域层
-- 的 read_live 校验保证；feed 版本是复合主键，保留数据库外键。
CREATE TABLE patrol_inquiry_desk (
    bulletin TEXT PRIMARY KEY,
    feed TEXT NOT NULL,
    feed_version INTEGER NOT NULL,
    trail TEXT NOT NULL,
    trail_version INTEGER NOT NULL,
    desk_label TEXT NOT NULL CHECK(length(desk_label) BETWEEN 1 AND 80),
    rationale TEXT NOT NULL CHECK(length(rationale) BETWEEN 1 AND 200),
    assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (feed, feed_version) REFERENCES feeds_revisions (ref, revision)
);
CREATE INDEX patrol_inquiry_desk_feed ON patrol_inquiry_desk (feed, feed_version);
