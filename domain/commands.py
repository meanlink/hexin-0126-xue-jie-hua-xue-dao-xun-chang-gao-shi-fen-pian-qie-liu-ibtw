"""CLI and HTTP command table for 雪界 · 滑雪道巡场告示分片切流."""
from domain import zones, runs, feeds, leases, bulletins

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'ski-zone': (zones.apply, TEAM),
    'inspect-ski-zone': (zones.inspect, ALL),
    'history-ski-zone': (zones.history, TEAM),
    'withdraw-ski-zone': (zones.withdraw, ADMIN),
    'list-ski-zone': (zones.available, ALL),
    'ski-run': (runs.apply, TEAM),
    'inspect-ski-run': (runs.inspect, ALL),
    'history-ski-run': (runs.history, TEAM),
    'withdraw-ski-run': (runs.withdraw, ADMIN),
    'list-ski-run': (runs.available, ALL),
    'patrol-feed': (feeds.apply, TEAM),
    'inspect-patrol-feed': (feeds.inspect, ALL),
    'history-patrol-feed': (feeds.history, TEAM),
    'withdraw-patrol-feed': (feeds.withdraw, ADMIN),
    'list-patrol-feed': (feeds.available, ALL),
    'patrol-lease': (leases.apply, TEAM),
    'inspect-patrol-lease': (leases.inspect, ALL),
    'history-patrol-lease': (leases.history, TEAM),
    'withdraw-patrol-lease': (leases.withdraw, ADMIN),
    'list-patrol-lease': (leases.available, ALL),
    'patrol-bulletin': (bulletins.apply, TEAM),
    'inspect-patrol-bulletin': (bulletins.inspect, ALL),
    'history-patrol-bulletin': (bulletins.history, TEAM),
    'withdraw-patrol-bulletin': (bulletins.withdraw, ADMIN),
    'list-patrol-bulletin': (bulletins.available, ALL),
}

# Reads and policy-sensitive outcomes observe the newest upstream versions.
NO_REPLAY = frozenset({
    'inspect-ski-zone',
    'history-ski-zone',
    'withdraw-ski-zone',
    'list-ski-zone',
    'ski-run',
    'inspect-ski-run',
    'history-ski-run',
    'withdraw-ski-run',
    'list-ski-run',
    'patrol-feed',
    'inspect-patrol-feed',
    'history-patrol-feed',
    'withdraw-patrol-feed',
    'list-patrol-feed',
    'patrol-lease',
    'inspect-patrol-lease',
    'history-patrol-lease',
    'withdraw-patrol-lease',
    'list-patrol-lease',
    'patrol-bulletin',
    'inspect-patrol-bulletin',
    'history-patrol-bulletin',
    'withdraw-patrol-bulletin',
    'list-patrol-bulletin',
})


from domain import patrol_routing
OPERATIONS['read-patrol-bulletin'] = (patrol_routing.route, ('viewer', 'operator', 'admin'))
NO_REPLAY = NO_REPLAY | {'read-patrol-bulletin'}


OPERATIONS['submit-patrol-event'] = (patrol_routing.deliver, TEAM)
OPERATIONS['close-trail-on-patrol'] = (patrol_routing.local_alert, TEAM)
# 派岗是写操作：携带 Idempotency-Key 重试时回放同一结果，绝不重复派岗，
# 因此刻意不加入 NO_REPLAY（NO_REPLAY 会丢弃幂等键）。
OPERATIONS['assign-patrol-desk'] = (patrol_routing.assign_desk, TEAM)

