"""Install stable fixtures and replay the actual command handlers."""
import json
from pathlib import Path

from domain import zones, runs, feeds, leases, bulletins
from runtime.errors import BusinessError

DATA = Path(__file__).resolve().parents[1] / "fixtures" / "desk.json"
MODULES = {
    'zones': zones,
    'runs': runs,
    'feeds': feeds,
    'leases': leases,
    'bulletins': bulletins,
}


def samples():
    return json.loads(DATA.read_text(encoding="utf-8"))


def seed(conn):
    source = samples()
    for key, module in MODULES.items():
        record = source[key]
        if module.current(conn, record["ref"]) is None:
            module.apply(conn, record, "operator")
    if feeds.current(conn, 'valley-wire') is None:
        feeds.apply(conn, {'ref':'valley-wire', 'source_name':'谷口中继', 'checkpoint':50, 'priority':5, 'zones':'north-bowl'}, 'operator')
    conn.executemany('INSERT OR IGNORE INTO patrol_stream_events VALUES(?,?,?,?,?)', [
        ('north-wire', 1, 51, 'run-pine', 'inspection'),
        ('north-wire', 1, 53, 'run-pine', 'open'),
        ('valley-wire', 1, 51, 'run-pine', 'inspection'),
        ('valley-wire', 1, 52, 'run-pine', 'open'),
    ])
    return {"examples": len(source), "desk": 'north-notice'}


def demo(conn):
    source = samples()
    target = source['bulletins']["ref"]
    clean = bulletins.inspect(conn, {"ref": target}, "viewer")
    changed = {**source['bulletins'], **{'scheduled': False}, "ref": "correction-example"}
    dirty = bulletins.apply(conn, changed, "operator")
    reference = source['zones']["ref"]
    stop = zones.withdraw(conn, {"ref": reference, "expected_revision": 1, "reason": "source change"}, "admin")
    now = bulletins.inspect(conn, {"ref": target}, "viewer")
    return {"result": clean, "dirty": dirty, "source_revision": stop, "current_view": now}
