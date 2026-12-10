# 雪界 · 滑雪道巡场告示分片切流

造雪封道分区变更流 → 注明游标及封道来源的巡场提示

## 工作台命令

| 操作 | HTTP / CLI 命令 | 主输入 | 结果字段 |
|---|---|---|---|
| 滑行分区 | `ski-zone` | resort, elevation, patrol_window | summary, min_visibility |
| 区内滑道 | `ski-run` | trail, grade, width | routing_eligible, category |
| 巡场告示输入 | `patrol-feed` | source_name, checkpoint, priority | trust_band, priority_route |
| 分区强制水位 | `patrol-lease` | minimum, mutable, purpose | write_mode, gap_policy |
| 巡场告示签发 | `patrol-bulletin` | scheduled, pass_kind, report_window | publication_mode, operator_check |

首次启动需要 Python 3.11.2，无需安装依赖。数据库默认写到 `data/service.sqlite3`。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app commands --role operator
python3 -m app call inspect-patrol-bulletin --body '{"ref": "north-notice"}' 
python3 -m unittest
pytest -q
docker compose up -d --build --wait
```

HTTP 的 `POST /session` 接收 `role` 与 `password`，业务指令由 `POST /commands/<命令>` 执行。观测、操作、管理角色的本地开发密码依次为 `viewer-demo`、`operator-demo`、`admin-demo`。

每个业务命令都有 `inspect-`、`history-`、`withdraw-` 和 `list-` 对应入口。首次登记使用 0 版；更新携带 `expected_revision`。查询会逐层核对发布或撤回记录。只有管理角色可撤回记录，历史读取限于操作和管理角色。

运行说明见 [HTTP 命令](docs/http.md)、[持久化](docs/persistence.md)、[业务操作](docs/workflow.md)。采用 MIT 许可证。


## 在线接口

按输入分片顺序枚举游标。达不到巡场水位时，从可连续读取的备用流切换或仅保留待巡状态。独立巡场封道即时覆盖任何开放结果。

```sh
python3 -m app call read-patrol-bulletin --body '{"bulletin": "north-notice", "minimum_cursor": 52}'
```

确认数据的在线传播时，查询 `inspect-patrol` 可读取持久化回执。
