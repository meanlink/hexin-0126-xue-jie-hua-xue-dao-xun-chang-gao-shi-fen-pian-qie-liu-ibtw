"""巡场告示签发 · 雪界 · 滑雪道巡场告示分片切流。"""
from math import exp, isfinite, log1p
from hashlib import blake2b
import re
import unicodedata

from domain.contract import require_bool, require_text, require_int
from domain import runs as runs_module
from domain import leases as leases_module
from runtime.errors import BusinessError


def derive(conn, scheduled, pass_kind, report_window, runs, leases):
    if pass_kind not in {'full','limited'} or report_window > 60:
        raise BusinessError('Bulletin route was not reviewed in this reservation', code='domain_rejection')
    eligible = bool(scheduled and runs['routing_eligible'] and leases['write_mode']=='live')
    return {'publication_mode': 'verified' if eligible else 'closures_only', 'operator_check': int(not eligible)}


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM bulletins_current WHERE ref=?",
        (reference,),
    ).fetchone()


def read_live(conn, reference):
    row = current(conn, reference)
    if row is None or row["withdrawn"]:
        return None
    runs = runs_module.read_live(conn, row["runs_ref"])
    if runs is None or runs["revision"] != row["runs_revision"]:
        return None
    leases = leases_module.read_live(conn, row["leases_ref"])
    if leases is None or leases["revision"] != row["leases_revision"]:
        return None
    return dict(row)


def apply(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 0, 1000000000, default=0)
    source = require_text(body, "source", limit=80, default=role)
    old = current(conn, reference)
    observed = old["revision"] if old else 0
    if expect != observed:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old and old["withdrawn"]:
        raise BusinessError("Withdrawn references are closed", code="withdrawn")
    scheduled = require_bool(body, 'scheduled')
    pass_kind = require_text(body, 'pass_kind')
    report_window = require_int(body, 'report_window', 5, 180)
    runs = runs_module.read_live(conn, require_text(body, 'runs', limit=80))
    if runs is None:
        raise BusinessError("Unavailable runs reference", code="stale_reference")
    leases = leases_module.read_live(conn, require_text(body, 'leases', limit=80))
    if leases is None:
        raise BusinessError("Unavailable leases reference", code="stale_reference")
    outcome = derive(conn, scheduled, pass_kind, report_window, runs, leases)
    record = {
        'scheduled': scheduled,
        'pass_kind': pass_kind,
        'report_window': report_window,
        'runs_ref': runs["ref"],
        'runs_revision': runs["revision"],
        'leases_ref': leases["ref"],
        'leases_revision': leases["revision"],
        **outcome,
    }
    save(conn, reference, observed + 1, 0, source, observed or None, record)
    return dict(current(conn, reference))


def save(conn, reference, revision, withdrawn, source, prior, record):
    conn.execute(
        "INSERT INTO bulletins_revisions (ref, revision, withdrawn, source, prior, scheduled, pass_kind, report_window, publication_mode, operator_check, runs_ref, runs_revision, leases_ref, leases_revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, revision, withdrawn, source, prior, *(record[k] for k in (
            'scheduled',
            'pass_kind',
            'report_window',
            'publication_mode',
            'operator_check',
            'runs_ref',
            'runs_revision',
            'leases_ref',
            'leases_revision',
        ))),
    )


def inspect(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    row = current(conn, reference)
    if row is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    active = read_live(conn, reference)
    if active is None and role == "viewer":
        return {"ref": reference, "revision": row["revision"], "status": "unavailable"}
    return {**dict(row), "status": "current" if active is not None else "unavailable"}


def history(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    prior_to = require_int(body, "before_revision", 1, 1000000001, default=1000000001)
    maximum = require_int(body, "limit", 1, 100, default=25)
    rows = conn.execute(
        "SELECT * FROM bulletins_revisions WHERE ref=? AND revision<? ORDER BY revision DESC LIMIT ?",
        (reference, prior_to, maximum),
    ).fetchall()
    if not rows and current(conn, reference) is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    return {"ref": reference, "revisions": [dict(row) for row in rows]}


def withdraw(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 1, 1000000000)
    reason = require_text(body, "reason", limit=80)
    old = current(conn, reference)
    if old is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    if old["revision"] != expect:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old["withdrawn"]:
        return {"ref": reference, "revision": expect, "status": "withdrawn"}
    save(conn, reference, expect + 1, 1, reason, expect, old)
    return {"ref": reference, "revision": expect + 1, "status": "withdrawn"}


def available(conn, body, role):
    cursor = require_text(body, "after", limit=80, default="", allow_empty=True)
    maximum = require_int(body, "limit", 1, 100, default=25)
    candidates = conn.execute(
        "SELECT ref FROM bulletins_current WHERE ref>? AND withdrawn=0 ORDER BY ref",
        (cursor,),
    )
    entries = []
    for candidate in candidates:
        row = read_live(conn, candidate["ref"])
        if row is not None:
            entries.append(row)
            if len(entries) >= maximum:
                break
    return {"entries": entries, "after": entries[-1]["ref"] if len(entries) == maximum else None}
