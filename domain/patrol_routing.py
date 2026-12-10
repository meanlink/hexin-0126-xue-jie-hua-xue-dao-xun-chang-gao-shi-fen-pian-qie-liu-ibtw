"""Route ski-patrol status through continuous feeds and independent closure authority.

The event log ``patrol_stream_events`` stays the source of truth.  A small
materialised table, ``patrol_feed_watermarks``, remembers the contiguous prefix
of every feed version so a bulletin query never scans the whole stream.  The
prefix is advanced incrementally on :func:`deliver` and rebuilt lazily (bounded
by the first gap) when rows were inserted outside the command path.
"""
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


def _base_cursor(feed):
    """Approved checkpoint a feed starts its contiguous prefix from."""
    return feed['checkpoint']


def _refresh_watermark(conn, feed):
    """(Re)build the contiguous prefix for one feed version, stopping at the gap."""
    cursor = _base_cursor(feed)
    gap = None
    rows = conn.execute(
        'SELECT sequence FROM patrol_stream_events WHERE feed=? AND version=? ORDER BY sequence',
        (feed['ref'], feed['revision']),
    )
    for event in rows:
        step = event['sequence']
        if step != cursor + 1:
            gap = cursor + 1
            break
        cursor = step
    conn.execute(
        'INSERT INTO patrol_feed_watermarks(feed, version, cursor, gap) VALUES(?,?,?,?) '
        'ON CONFLICT(feed, version) DO UPDATE SET cursor=excluded.cursor, gap=excluded.gap',
        (feed['ref'], feed['revision'], cursor, gap),
    )
    return cursor, gap


def _advance_watermark(conn, feed, step):
    """Advance the cached prefix by one event when it extends it contiguously."""
    row = conn.execute(
        'SELECT cursor, gap FROM patrol_feed_watermarks WHERE feed=? AND version=?',
        (feed['ref'], feed['revision']),
    ).fetchone()
    if row is None:
        cursor, gap = _refresh_watermark(conn, feed)
        return
    cursor, gap = row['cursor'], row['gap']
    if gap is not None or step != cursor + 1:
        # Out-of-order delivery or a known gap: recompute once to stay correct.
        _refresh_watermark(conn, feed)
        return
    conn.execute(
        'UPDATE patrol_feed_watermarks SET cursor=? WHERE feed=? AND version=?',
        (step, feed['ref'], feed['revision']),
    )


def watermark(conn, feed):
    row = conn.execute(
        'SELECT cursor, gap FROM patrol_feed_watermarks WHERE feed=? AND version=?',
        (feed['ref'], feed['revision']),
    ).fetchone()
    if row is None:
        cursor, gap = _refresh_watermark(conn, feed)
    else:
        cursor, gap = row['cursor'], row['gap']
    return Watermark(feed['ref'], feed['revision'], cursor, feed['priority'], gap)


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
    if existing is None:
        _advance_watermark(conn, feed, step)
    return {'status': 'duplicate' if existing else 'recorded', 'feed': source, 'sequence': step}


def watermarks(conn, area):
    rows = conn.execute('SELECT ref FROM feeds_current WHERE zones_ref=? ORDER BY ref', (area,))
    for row in rows:
        feed = feeds.read_live(conn, row['ref'])
        if feed is None:
            continue
        yield watermark(conn, feed)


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


def _ranking(source):
    # Higher priority wins, then the furthest cursor, then a stable feed name.
    return (-source.priority, -source.cursor, source.source)


def current_desk(conn, bulletin_key):
    return conn.execute(
        'SELECT bulletin, feed, feed_version, trail, desk_label, rationale, assigned_at '
        'FROM patrol_inquiry_desk WHERE bulletin=?',
        (bulletin_key,),
    ).fetchone()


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
    required = max(minimum, lease['minimum'])
    # A feed only vouches for THIS trail when its own latest event for the trail
    # is open; a report about a neighbouring trail must not flip this bulletin.
    sufficient = [source for source in candidates if source.cursor >= required]
    open_sources = [source for source in sufficient
                    if open_state(conn, source, run['ref']) == 'open']
    available = min(open_sources, key=_ranking, default=None)
    closure = conn.execute('SELECT notice,reason FROM local_patrol_closures WHERE trail=? ORDER BY notice LIMIT 1',
                           (run['ref'],)).fetchone()
    desk = current_desk(conn, bulletin_key)
    route_result = {'trail': run['trail'], 'sector_revision': region['revision'], 'lease_revision': lease['revision'],
                    'gaps': {item.source: item.gap for item in candidates if item.gap is not None},
                    'desk': None if desk is None else {
                        'feed': desk['feed'], 'feed_version': desk['feed_version'],
                        'desk_label': desk['desk_label'], 'assigned_at': desk['assigned_at']}}
    if closure:
        return {**route_result, 'status': 'closed', 'notice': closure['notice'], 'reason': closure['reason'], 'source': 'patrol'}
    if available is None or bulletin['publication_mode'] != 'verified':
        return {**route_result, 'status': 'inspection', 'reason': 'insufficient_source_watermark', 'source': None}
    return {**route_result, 'status': 'routed', 'trail_state': open_state(conn, available, run['ref']),
            'source': available.source, 'cursor': available.cursor, 'feed_revision': available.revision}


def assign_desk(conn, body, role):
    """Sign the single inquiry desk for a bulletin once both posts report open."""
    bulletin_key = require_text(body, 'bulletin', limit=80)
    bulletin = bulletins.read_live(conn, bulletin_key)
    if bulletin is None:
        raise BusinessError('Bulletin is not live for desk assignment', code='bulletin_inactive')
    if bulletin['publication_mode'] != 'verified':
        raise BusinessError('Bulletin still requires operator review', code='not_verified')
    run = runs.read_live(conn, bulletin['runs_ref'])
    lease = leases.read_live(conn, bulletin['leases_ref'])
    region = zones.read_live(conn, run['zones_ref'])
    required = lease['minimum']

    previous = current_desk(conn, bulletin_key)
    if previous is not None:
        # Retrying the same assignment never re-posts the single radio.
        return {'status': 'already_assigned', 'bulletin': bulletin_key, 'feed': previous['feed'],
                'feed_version': previous['feed_version'], 'desk_label': previous['desk_label'],
                'rationale': previous['rationale'], 'assigned_at': previous['assigned_at']}

    candidates = list(watermarks(conn, region['ref']))
    sufficient = [source for source in candidates if source.cursor >= required]
    # 签答询岗是班末动作：所有达到本班水位的岗都必须回报齐号（无缺口），
    # 且对本道的最新回报为开放；任一岗仍在待巡或缺号都不得签认。
    ready = [source for source in sufficient
             if source.gap is None and open_state(conn, source, run['ref']) == 'open']
    if not sufficient or len(ready) != len(sufficient):
        raise BusinessError('Both posts must report a complete open sequence', code='desk_not_ready')
    selected = min(ready, key=_ranking)
    feed = feeds.read_live(conn, selected.source)
    label = feed['source_name']
    rationale = ('highest-priority post with a gap-free open report; it keeps the '
                 'snow-school call context and can answer grooming progress directly')
    conn.execute(
        'INSERT INTO patrol_inquiry_desk(bulletin, feed, feed_version, trail, trail_version, desk_label, rationale) '
        'VALUES(?,?,?,?,?,?,?)',
        (bulletin_key, selected.source, selected.revision, run['ref'], run['revision'], label, rationale),
    )
    desk = current_desk(conn, bulletin_key)
    return {'status': 'assigned', 'bulletin': bulletin_key, 'feed': selected.source,
            'feed_version': selected.revision, 'desk_label': desk['desk_label'],
            'rationale': desk['rationale'], 'assigned_at': desk['assigned_at']}
