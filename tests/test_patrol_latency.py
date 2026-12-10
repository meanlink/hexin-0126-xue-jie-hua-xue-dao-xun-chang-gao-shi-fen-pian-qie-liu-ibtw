"""大流量下的告示查询性能：16384 条松径回报不拖慢白桦道读取。"""
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from domain import zones, runs, feeds, leases, bulletins, patrol_routing
from runtime.storage import transaction

PINE_EVENTS = 16384
QUERY_TIMES = 60
P95_BUDGET_MS = 3.0
REQUIRED_FAST_READS = 57


class BulletinQueryLatencyTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        self.path = Path(self.directory) / 'latency.sqlite3'
        with transaction(self.path) as conn:
            self._build(conn)

    def _build(self, conn):
        zones.apply(conn, {'ref': 'west-bowl', 'resort': '西岙', 'elevation': 1800,
                           'patrol_window': 30}, 'operator')
        runs.apply(conn, {'ref': 'run-pine-west', 'trail': '松径', 'grade': 'blue',
                          'width': 16, 'zones': 'west-bowl'}, 'operator')
        runs.apply(conn, {'ref': 'run-birch-west', 'trail': '白桦道', 'grade': 'blue',
                          'width': 14, 'zones': 'west-bowl'}, 'operator')
        # 岭端在同一分区积累 16384 条连续编号的松径回报。
        feeds.apply(conn, {'ref': 'ridge-pine', 'source_name': '岭端松径岗',
                           'checkpoint': 50, 'priority': 10, 'zones': 'west-bowl'}, 'operator')
        feeds.apply(conn, {'ref': 'valley-birch-west', 'source_name': '谷口白桦岗',
                           'checkpoint': 50, 'priority': 5, 'zones': 'west-bowl'}, 'operator')
        leases.apply(conn, {'ref': 'west-lease', 'minimum': 52, 'mutable': True,
                            'purpose': '西坡当班', 'feeds': 'ridge-pine'}, 'operator')
        bulletins.apply(conn, {'ref': 'birch-west-notice', 'scheduled': True,
                               'pass_kind': 'full', 'report_window': 20,
                               'runs': 'run-birch-west', 'leases': 'west-lease'}, 'operator')
        conn.executemany(
            'INSERT INTO patrol_stream_events(feed, version, sequence, trail, state) '
            'VALUES(?,?,?,?,?)',
            [('ridge-pine', 1, step, 'run-pine-west', 'open')
             for step in range(51, 51 + PINE_EVENTS)],
        )
        # 谷口白桦回报连续到 52，足以满足水位并报开放。
        conn.executemany(
            'INSERT INTO patrol_stream_events(feed, version, sequence, trail, state) '
            'VALUES(?,?,?,?,?)',
            [('valley-birch-west', 1, 51, 'run-birch-west', 'open'),
             ('valley-birch-west', 1, 52, 'run-birch-west', 'open')],
        )

    def test_sixty_reads_meet_latency_budget_despite_pine_backlog(self):
        request = {'bulletin': 'birch-west-notice', 'minimum_cursor': 52}
        latencies = []
        with transaction(self.path, write=False) as conn:
            # 第一次读取惰性物化水位，之后应恒定走索引。
            warm = patrol_routing.route(conn, request, 'viewer')
            self.assertEqual((warm['status'], warm['source'], warm['trail_state']),
                             ('routed', 'valley-birch-west', 'open'))
            for _ in range(QUERY_TIMES):
                start = time.perf_counter_ns()
                notice = patrol_routing.route(conn, request, 'viewer')
                latencies.append((time.perf_counter_ns() - start) / 1_000_000.0)
                self.assertEqual(notice['trail_state'], 'open')
                self.assertEqual(notice['source'], 'valley-birch-west')
        fast = sum(duration <= P95_BUDGET_MS for duration in latencies)
        self.assertGreaterEqual(
            fast, REQUIRED_FAST_READS,
            f'only {fast}/{QUERY_TIMES} reads within {P95_BUDGET_MS} ms; '
            f'max={max(latencies):.3f} ms, p95={sorted(latencies)[int(0.95 * QUERY_TIMES) - 1]:.3f} ms')

    def test_materialised_watermark_tracks_full_contiguous_pine_prefix(self):
        with transaction(self.path, write=False) as conn:
            row = conn.execute(
                'SELECT cursor, gap FROM patrol_feed_watermarks WHERE feed=? AND version=?',
                ('ridge-pine', 1)).fetchone()
            self.assertIsNone(row)  # 尚未物化
            patrol_routing.route(conn, {'bulletin': 'birch-west-notice'}, 'viewer')
            row = conn.execute(
                'SELECT cursor, gap FROM patrol_feed_watermarks WHERE feed=? AND version=?',
                ('ridge-pine', 1)).fetchone()
            self.assertEqual(row['cursor'], 50 + PINE_EVENTS)
            self.assertIsNone(row['gap'])


if __name__ == '__main__':
    unittest.main()
