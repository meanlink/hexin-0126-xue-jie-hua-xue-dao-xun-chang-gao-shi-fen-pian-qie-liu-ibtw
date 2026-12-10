# 业务操作路径

造雪封道分区变更流 → 注明游标及封道来源的巡场提示

| 接续来源 | 操作 | 可核验结果 |
|---|---|---|
| 上游登记 | `ski-zone` | `{"summary": "北岙-高海拔巡场", "min_visibility": 250}` |
| zones | `ski-run` | `{"routing_eligible": 1, "category": "regular"}` |
| zones | `patrol-feed` | `{"trust_band": "preferred", "priority_route": 1}` |
| feeds | `patrol-lease` | `{"write_mode": "live", "gap_policy": "closure_only"}` |
| runs、leases | `patrol-bulletin` | `{"publication_mode": "verified", "operator_check": 0}` |

先执行 `python3 -m app demo`。示例会在临时数据库内重放当前结果、传入脏输入、撤回源记录、重新读取下游结果。`fixtures/desk.json` 可作为真实输入格式示例。


`submit-patrol-event` 接收来源、滑道、游标和状态，`close-trail-on-patrol` 接收现场封锁凭证和理由。游标从来源登记的已批准检查点开始，待巡状态禁止自动报开。

## 答询岗与查询语义

`read-patrol-bulletin` 只在来源对**本滑道**的最新回报为开放时才采用该来源：一条关于隔壁滑道的回报会推进该来源的连续游标，却不会把本滑道的告示从开放带偏。多个达标来源按优先级、游标、来源名排序选源。独立现场封道始终立即覆盖任何开放结果，并在回执里保留现场单号。

`assign-patrol-desk` 在所有达到本班水位的岗都“回报齐号（无缺口）且对本道报开放”后，为告示签认唯一一部答询电台，签给优先级最高的岗（同频压雪进度、能直接答复教练追问者优先）。每个告示至多一行派岗记录：重复签岗返回 `already_assigned`，携带同一 `Idempotency-Key` 的重试回放首次结果，绝不重复派岗。派岗结果与晚到封道互不影响——封道后凭原班号重读，道况报封闭并带现场单号，当班答询岗仍可查到。

连续前缀水位物化在 `patrol_feed_watermarks`：事件写入时增量推进，首次查询或旁路写入后惰性重建（止于首个缺口）。因此即便单条来源积累上万条事件，告示查询也只走索引、不扫描整条事件流。

