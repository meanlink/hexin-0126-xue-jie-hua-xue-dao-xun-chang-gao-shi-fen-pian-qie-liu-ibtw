"""白桦道告示的完整叙事：错道回报不串岗、唯一答询岗、晚到封道与幂等重试。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from domain import patrol_routing
from domain.seed import seed
from runtime import dispatch
from runtime.errors import BusinessError
from runtime.storage import transaction


def build_birch(conn):
    """搭建白桦道分区：谷口(低优先,已报开) 与 岭端(高优先,第52号晚到)。"""
    from domain import zones, runs, feeds, leases, bulletins
    zones.apply(conn, {'ref': 'east-bowl', 'resort': '东岙', 'elevation': 1600,
                       'patrol_window': 30}, 'operator')
    runs.apply(conn, {'ref': 'run-birch', 'trail': '白桦道', 'grade': 'blue',
                      'width': 14, 'zones': 'east-bowl'}, 'operator')
    # 同分区的隔壁松径：岭端第 52 号晚到时回报的正是它，而非白桦。
    runs.apply(conn, {'ref': 'run-pine-east', 'trail': '松径', 'grade': 'blue',
                      'width': 16, 'zones': 'east-bowl'}, 'operator')
    # 谷口：低优先级，先把白桦回报到 52。
    feeds.apply(conn, {'ref': 'valley-birch', 'source_name': '谷口岗', 'checkpoint': 50,
                       'priority': 5, 'zones': 'east-bowl'}, 'operator')
    # 岭端：高优先级，初始只报到 51，第 52 号缺号。
    feeds.apply(conn, {'ref': 'ridge-birch', 'source_name': '岭端岗', 'checkpoint': 50,
                       'priority': 10, 'zones': 'east-bowl'}, 'operator')
    leases.apply(conn, {'ref': 'birch-lease', 'minimum': 52, 'mutable': True,
                        'purpose': '白桦当班', 'feeds': 'ridge-birch'}, 'operator')
    bulletins.apply(conn, {'ref': 'birch-notice', 'scheduled': True, 'pass_kind': 'full',
                           'report_window': 20, 'runs': 'run-birch',
                           'leases': 'birch-lease'}, 'operator')


def event(conn, source, sequence, trail, state):
    return patrol_routing.deliver(
        conn, {'source': source, 'sequence': sequence, 'trail': trail, 'state': state},
        'operator')


class BirchBulletinStoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        self.path = Path(self.directory) / 'story.sqlite3'
        with transaction(self.path) as conn:
            seed(conn)
            build_birch(conn)
            # 谷口连续报到 52，白桦开放；岭端只有 51，且 52 号晚到时报的是隔壁松径。
            event(conn, 'valley-birch', 51, 'run-birch', 'open')
            event(conn, 'valley-birch', 52, 'run-birch', 'open')
            event(conn, 'ridge-birch', 51, 'run-birch', 'inspection')

    def read_notice(self):
        with transaction(self.path, write=False) as conn:
            return patrol_routing.route(conn, {'bulletin': 'birch-notice',
                                                'minimum_cursor': 52}, 'viewer')

    def test_neighbour_trail_report_keeps_birch_on_valley_open(self):
        with transaction(self.path) as conn:
            # 岭端缺的第 52 号晚到，但报的是隔壁松径，而非白桦。
            event(conn, 'ridge-birch', 52, 'run-pine-east', 'open')
        notice = self.read_notice()
        # 白桦告示照旧由谷口报开放，出处仍是谷口那一笔，不被岭端松径回报带偏。
        self.assertEqual(notice['status'], 'routed')
        self.assertEqual(notice['trail_state'], 'open')
        self.assertEqual(notice['source'], 'valley-birch')
        self.assertEqual(notice['cursor'], 52)
        # 岭端序号 51/52 连续（无缺号），但 52 报的是松径，对白桦仍是待巡，
        # 因此白桦告示不被它带偏，依旧走谷口。
        self.assertEqual(notice['gaps'], {})

    def test_birch_backfill_promotes_ridge_without_losing_open(self):
        with transaction(self.path) as conn:
            event(conn, 'ridge-birch', 52, 'run-pine-east', 'open')
        self.assertEqual(self.read_notice()['source'], 'valley-birch')
        with transaction(self.path) as conn:
            # 岭端随后补巡白桦，连续编号补齐，两岗都报开放。
            event(conn, 'ridge-birch', 53, 'run-birch', 'open')
        notice = self.read_notice()
        self.assertEqual(notice['status'], 'routed')
        self.assertEqual(notice['source'], 'ridge-birch')
        self.assertEqual(notice['gaps'], {})

    def test_desk_requires_complete_open_reports_from_both_posts(self):
        with transaction(self.path) as conn:
            event(conn, 'ridge-birch', 52, 'run-pine-east', 'open')
            with self.assertRaises(BusinessError) as failure:
                patrol_routing.assign_desk(conn, {'bulletin': 'birch-notice'}, 'operator')
        self.assertEqual(failure.exception.code, 'desk_not_ready')
        self.assertIsNone(self.read_notice()['desk'])

    def test_single_inquiry_desk_is_signed_once_and_exposed_on_read(self):
        with transaction(self.path) as conn:
            event(conn, 'ridge-birch', 52, 'run-pine-east', 'open')
            event(conn, 'ridge-birch', 53, 'run-birch', 'open')
            assigned = patrol_routing.assign_desk(conn, {'bulletin': 'birch-notice'}, 'operator')
            # 岭端与压雪班同频、优先级更高，唯一一部答询电台签给岭端。
            self.assertEqual(assigned['status'], 'assigned')
            self.assertEqual(assigned['feed'], 'ridge-birch')
            self.assertEqual(assigned['desk_label'], '岭端岗')
            # 再次签岗不重复派岗，返回既有答询岗。
            again = patrol_routing.assign_desk(conn, {'bulletin': 'birch-notice'}, 'operator')
        self.assertEqual(again['status'], 'already_assigned')
        self.assertEqual(again['feed'], 'ridge-birch')
        self.assertEqual(again['assigned_at'], assigned['assigned_at'])
        notice = self.read_notice()
        self.assertEqual(notice['desk']['feed'], 'ridge-birch')
        self.assertEqual(notice['desk']['desk_label'], '岭端岗')

    def test_late_field_closure_overrides_open_but_keeps_desk_lookup(self):
        with transaction(self.path) as conn:
            event(conn, 'ridge-birch', 52, 'run-pine-east', 'open')
            event(conn, 'ridge-birch', 53, 'run-birch', 'open')
            patrol_routing.assign_desk(conn, {'bulletin': 'birch-notice'}, 'operator')
            # 签岗之后才收到晚到的现场封道记录。
            patrol_routing.local_alert(
                conn, {'trail': 'run-birch', 'notice': 'birch-netting',
                       'reason': '白桦雪网倒伏，现场封闭'}, 'operator')
        notice = self.read_notice()
        # 凭原班号重读，当下道况报封闭并带现场单号，当班签给哪个岗仍查得到。
        self.assertEqual(notice['status'], 'closed')
        self.assertEqual(notice['source'], 'patrol')
        self.assertEqual(notice['notice'], 'birch-netting')
        self.assertEqual(notice['desk']['feed'], 'ridge-birch')


class DeskDispatchIdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        self.path = Path(self.directory) / 'dispatch.sqlite3'
        with transaction(self.path) as conn:
            seed(conn)
            build_birch(conn)
            event(conn, 'valley-birch', 51, 'run-birch', 'open')
            event(conn, 'valley-birch', 52, 'run-birch', 'open')
            event(conn, 'ridge-birch', 51, 'run-birch', 'open')
            event(conn, 'ridge-birch', 52, 'run-birch', 'open')

    def invoke(self, request_key, body=None):
        return dispatch.invoke('assign-patrol-desk', body or {'bulletin': 'birch-notice'},
                               'operator', self.path, request_key)

    def test_retry_with_same_key_does_not_repost_and_returns_stored_reply(self):
        first = self.invoke('radio-signoff-1')
        self.assertEqual(first['status'], 'assigned')
        # 值班员没收到签岗回音、原样重试：命中幂等记录，不重复派岗。
        retry = self.invoke('radio-signoff-1')
        self.assertEqual(retry, first)
        with transaction(self.path, write=False) as conn:
            rows = conn.execute(
                'SELECT COUNT(*) AS n FROM patrol_inquiry_desk WHERE bulletin=?',
                ('birch-notice',)).fetchone()
        self.assertEqual(rows['n'], 1)

    def test_same_key_with_different_body_is_rejected(self):
        self.invoke('radio-signoff-2')
        with self.assertRaises(BusinessError):
            self.invoke('radio-signoff-2', body={'bulletin': 'other-notice'})
        with transaction(self.path, write=False) as conn:
            rows = conn.execute(
                'SELECT COUNT(*) AS n FROM patrol_inquiry_desk WHERE bulletin=?',
                ('birch-notice',)).fetchone()
        self.assertEqual(rows['n'], 1)
