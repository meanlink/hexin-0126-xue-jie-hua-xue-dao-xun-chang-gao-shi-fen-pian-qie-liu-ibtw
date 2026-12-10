"""Route ski-patrol status through continuous feeds and independent closure authority."""
from dataclasses import dataclass

from domain import bulletins, feeds, leases, runs, zones
from domain.contract import require_int, require_text
from runtime.errors import BusinessError

STATES = {'open', 'closed', 'inspection'}


@dataclass(frozen=True)
class Watermark:
    source: str
    revision: int
    cursor: int
    priority: int
    gap: int | None


def deliver(conn, body, role):
    source = require_text(body, 'source', limit=80)
    trail = require_text(body, 'trail', limit=80)
    step = require_int(body, 'sequence', 1, 10_000_000)
    current = require_text(body, 'state', limit=20)
    feed = feeds.read_live(conn, source)
    run = runs.read_live(conn, trail)
    if feed is None or run is None or feed['zones_ref'] != run['zones_ref']:
        raise BusinessError('This feed is not authoritative for the trail', code='wrong_partition')
    if current not in STATES or step <= feed['checkpoint']:
        raise BusinessError('Event must advance the approved checkpoint', code='bad_sequence')
    existing = conn.execute(
        'SELECT trail,state FROM patrol_stream_events WHERE feed=? AND version=? AND sequence=?',
        (source, feed['revision'], step),
    ).fetchone()
    if existing is not None and tuple(existing) != (trail, current):
        raise BusinessError('Sequence already refers to another event', code='sequence_conflict')
    conn.execute('INSERT OR IGNORE INTO patrol_stream_events VALUES(?,?,?,?,?)',
                 (source, feed['revision'], step, trail, current))
    return {'status': 'duplicate' if existing else 'recorded', 'feed': source, 'sequence': step}


def watermarks(conn, area):
    rows = conn.execute('SELECT ref FROM feeds_current WHERE zones_ref=? ORDER BY ref', (area,))
    for row in rows:
        feed = feeds.read_live(conn, row['ref'])
        if feed is None:
            continue
        cursor = feed['checkpoint']
        gap = None
        for event in conn.execute('SELECT sequence FROM patrol_stream_events WHERE feed=? AND version=? ORDER BY sequence',
                                  (feed['ref'], feed['revision'])):
            next_step = event['sequence']
            if next_step != cursor + 1:
                gap = cursor + 1
                break
            cursor = next_step
        yield Watermark(feed['ref'], feed['revision'], cursor, feed['priority'], gap)


def local_alert(conn, body, role):
    trail = require_text(body, 'trail', limit=80)
    notice = require_text(body, 'notice', limit=80)
    reason = require_text(body, 'reason', limit=200)
    if runs.read_live(conn, trail) is None:
        raise BusinessError('Trail is outside the patrol register', code='wrong_partition')
    prior = conn.execute('SELECT trail,reason FROM local_patrol_closures WHERE notice=?', (notice,)).fetchone()
    if prior and tuple(prior) != (trail, reason):
        raise BusinessError('Local notice reference is already assigned', code='notice_conflict')
    conn.execute('INSERT OR IGNORE INTO local_patrol_closures VALUES(?,?,?)', (notice, trail, reason))
    return {'status': 'closed', 'trail': trail, 'notice': notice}


def open_state(conn, selected, trail):
    status = conn.execute('SELECT state FROM patrol_stream_events WHERE feed=? AND version=? AND sequence<=? AND trail=? ORDER BY sequence DESC LIMIT 1',
                          (selected.source, selected.revision, selected.cursor, trail)).fetchone()
    return status['state'] if status else 'inspection'


def route(conn, body, role):
    bulletin_key = require_text(body, 'bulletin', limit=80)
    minimum = require_int(body, 'minimum_cursor', 1, 10_000_000, default=1)
    bulletin = bulletins.read_live(conn, bulletin_key)
    if bulletin is None:
        return {'status': 'unavailable', 'reason': 'bulletin_inactive'}
    run = runs.read_live(conn, bulletin['runs_ref'])
    lease = leases.read_live(conn, bulletin['leases_ref'])
    region = zones.read_live(conn, run['zones_ref'])
    candidates = list(watermarks(conn, region['ref']))
    sufficient = [source for source in candidates if source.cursor >= max(minimum, lease['minimum'])]
    available = min(sufficient, key=lambda source: (-source.priority, -source.cursor, source.source), default=None)
    closure = conn.execute('SELECT notice,reason FROM local_patrol_closures WHERE trail=? ORDER BY notice LIMIT 1',
                           (run['ref'],)).fetchone()
    route_result = {'trail': run['trail'], 'sector_revision': region['revision'], 'lease_revision': lease['revision'],
                    'gaps': {item.source: item.gap for item in candidates if item.gap is not None}}
    if closure:
        return {**route_result, 'status': 'closed', 'notice': closure['notice'], 'reason': closure['reason'], 'source': 'patrol'}
    if available is None or bulletin['publication_mode'] != 'verified':
        return {**route_result, 'status': 'inspection', 'reason': 'insufficient_source_watermark', 'source': None}
    return {**route_result, 'status': 'routed', 'trail_state': open_state(conn, available, run['ref']),
            'source': available.source, 'cursor': available.cursor, 'feed_revision': available.revision}
