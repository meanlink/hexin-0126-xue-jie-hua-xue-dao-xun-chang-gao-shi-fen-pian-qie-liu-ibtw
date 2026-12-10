"""Business and revision contract for 巡场告示签发."""
from domain import bulletins
from runtime.errors import BusinessError
from tests.support import BusinessCase


class BulletinsTests(BusinessCase):
    kind = 'bulletins'

    def test_seeded_record_applies_domain_rules(self):
        row = bulletins.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(row["status"], "current")
        self.assertEqual(row["revision"], 1)
        for field, expected in {'publication_mode': 'verified', 'operator_check': 0}.items():
            self.assertEqual(row[field], expected, field)

    def test_dirty_input_domain_branch(self):
        value = bulletins.apply(self.conn, {**self.payload, **{'scheduled': False}, "ref": "dirty"}, "operator")
        for field, expected in {'publication_mode': 'closures_only'}.items():
            self.assertEqual(value[field], expected)

    def test_rejects_field_of_wrong_type(self):
        payload = {**self.payload, "ref": "wrong-type", 'scheduled': None}
        with self.assertRaises(BusinessError) as failure:
            bulletins.apply(self.conn, payload, "operator")
        self.assertEqual(failure.exception.status, 400)
        self.assertIsNone(bulletins.current(self.conn, "wrong-type"))

    def test_stale_editor_does_not_replace_current_revision(self):
        with self.assertRaises(BusinessError) as failure:
            bulletins.apply(self.conn, self.payload, "operator")
        self.assertEqual(failure.exception.code, "stale_revision")
        self.assertEqual(bulletins.current(self.conn, self.payload["ref"])["revision"], 1)

    def test_revision_chain_retains_source_and_paginates(self):
        ref = self.payload["ref"]
        row = bulletins.apply(self.conn, {**self.payload, "expected_revision": 1, "source": "proof review"}, "operator")
        self.assertEqual((row["revision"], row["prior"], row["source"]), (2, 1, "proof review"))
        history = bulletins.history(self.conn, {"ref": ref, "before_revision": 2, "limit": 1}, "operator")
        self.assertEqual([previous["revision"] for previous in history["revisions"]], [1])
        entries = bulletins.available(self.conn, {"limit": 1}, "viewer")
        self.assertEqual(entries["after"], ref)
        self.assertFalse(bulletins.available(self.conn, {"after": ref}, "viewer")["entries"])

    def test_withdrawal_closes_reference_and_erases_public_fields(self):
        ref = self.payload["ref"]
        result = bulletins.withdraw(self.conn, {"ref": ref, "expected_revision": 1, "reason": "source withdrawn"}, "admin")
        self.assertEqual(result["revision"], 2)
        self.assertEqual(bulletins.inspect(self.conn, {"ref": ref}, "viewer")["status"], "unavailable")
        self.assertEqual(bulletins.available(self.conn, {}, "viewer")["entries"], [])
        with self.assertRaises(BusinessError) as failure:
            bulletins.apply(self.conn, {**self.payload, "expected_revision": 2}, "operator")
        self.assertEqual(failure.exception.code, "withdrawn")

    def test_stale_parent_hides_derived_record(self):
        from domain import runs
        reference = self.payload['runs']
        runs.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "field correction"}, "admin")
        inspected = bulletins.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(inspected, {"ref": self.payload["ref"], "revision": 1, "status": "unavailable"})
        self.assertEqual(bulletins.available(self.conn, {}, "viewer")["entries"], [])

    def test_live_domain_outcome(self):
        from domain import patrol_routing

        result = patrol_routing.route(self.conn, {'bulletin': 'north-notice', 'minimum_cursor': 52}, "viewer")
        for field, expected in {'status': 'routed', 'source': 'valley-wire', 'cursor': 52, 'trail_state': 'open', 'gaps': {'north-wire': 52}}.items():
            self.assertEqual(result[field], expected, field)

    def test_live_dirty_request(self):
        from domain import patrol_routing

        result = patrol_routing.route(self.conn, {'bulletin': 'north-notice', 'minimum_cursor': 54}, "viewer")
        for field, expected in {'status': 'inspection', 'source': None}.items():
            self.assertEqual(result[field], expected, field)

    def test_source_change_for_live_command(self):
        from domain import patrol_routing
        from domain.seed import MODULES, samples

        first_name = next(iter(MODULES))
        source = MODULES[first_name]
        reference = samples()[first_name]["ref"]
        source.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "retracted"}, "admin")
        result = patrol_routing.route(self.conn, {'bulletin': 'north-notice', 'minimum_cursor': 52}, "viewer")
        self.assertNotEqual(result, {'status': 'routed', 'source': 'valley-wire', 'cursor': 52, 'trail_state': 'open', 'gaps': {'north-wire': 52}})
        self.assertNotEqual(result['status'], 'routed')

    def test_local_closure_survives_a_stream_gap(self):
        from domain import patrol_routing
        request = {'bulletin':'north-notice','minimum_cursor':54}
        self.assertEqual(patrol_routing.route(self.conn, request, 'viewer')['status'], 'inspection')
        notice = {'trail':'run-pine','notice':'netting-down','reason':'北网倒落，已封道'}
        patrol_routing.local_alert(self.conn, notice, 'operator')
        result = patrol_routing.route(self.conn, request, 'viewer')
        self.assertEqual((result['status'], result['source']), ('closed','patrol'))
        self.assertEqual(result['gaps'], {'north-wire':52})

    def test_backfill_gap_promotes_authoritative_feed_without_reordering(self):
        from domain import patrol_routing
        event = {'source':'north-wire','trail':'run-pine','sequence':52,'state':'closed'}
        self.assertEqual(patrol_routing.deliver(self.conn, event, 'operator')['status'], 'recorded')
        self.assertEqual(patrol_routing.deliver(self.conn, event, 'operator')['status'], 'duplicate')
        ready = patrol_routing.route(self.conn, {'bulletin':'north-notice'}, 'viewer')
        self.assertEqual((ready['source'], ready['cursor']), ('north-wire',53))
        with self.assertRaises(BusinessError) as failure:
            patrol_routing.deliver(self.conn, {**event, 'state':'open'}, 'operator')
        self.assertEqual(failure.exception.code, 'sequence_conflict')
