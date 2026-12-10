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
