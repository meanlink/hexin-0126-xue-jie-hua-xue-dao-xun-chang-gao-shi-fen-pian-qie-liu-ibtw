# 请求字段和参照关系

- `ski-zone` 读取 resort, elevation, patrol_window，关联 无外部记录。示例请求 `{"ref": "north-bowl", "resort": "北岙", "elevation": 1750, "patrol_window": 30}`。
- `ski-run` 读取 trail, grade, width，关联 zones。示例请求 `{"ref": "run-pine", "trail": "松径", "grade": "blue", "width": 19, "zones": "north-bowl"}`。
- `patrol-feed` 读取 source_name, checkpoint, priority，关联 zones。示例请求 `{"ref": "north-wire", "source_name": "岭端中继", "checkpoint": 50, "priority": 10, "zones": "north-bowl"}`。
- `patrol-lease` 读取 minimum, mutable, purpose，关联 feeds。示例请求 `{"ref": "north-lease", "minimum": 52, "mutable": true, "purpose": "傍晚巡场", "feeds": "north-wire"}`。
- `patrol-bulletin` 读取 scheduled, pass_kind, report_window，关联 runs, leases。示例请求 `{"ref": "north-notice", "scheduled": true, "pass_kind": "full", "report_window": 20, "runs": "run-pine", "leases": "north-lease"}`。
- `assign-patrol-desk` 读取 bulletin，关联其 runs、leases 与同分区各 patrol-feed。无额外字段；操作/管理角色可调用，建议带 `Idempotency-Key`。示例请求 `{"bulletin": "north-notice"}`，成功回执含 `status`(`assigned`/`already_assigned`)、`feed`、`feed_version`、`desk_label`、`assigned_at`。
- `read-patrol-bulletin` 读取 bulletin、minimum_cursor，回执在原路由字段外增加 `desk`（未签岗为 `null`，否则含 feed、feed_version、desk_label、assigned_at）。
