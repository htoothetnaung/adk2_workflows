"""Durable single-flight reservation ledger, shared by every paid stage."""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING
from pathlib import Path
import sqlite3
from uuid import uuid4

OPERATIONAL = 2_700_000  # microdollars; never configurable above the user's limit
ABSOLUTE = 3_000_000
MAX_CONTEXT = 1_050_000
MAX_OUTPUT = 2048
# Maximum published long-context input/cache-write and output rates. Reserving
# the whole model context avoids treating a local tokenizer estimate as proof.
MAX_RESERVATION = 264_036  # 1.05M * $0.25/M + 2048 * $0.75/M


class BudgetStop(RuntimeError):
    pass


def micros(value: Decimal) -> int:
    return int((value * 1_000_000).to_integral_value(rounding=ROUND_CEILING))


def usage_cost(usage: dict) -> tuple[int, int]:
    """Return a conservative debit and a standard-price estimate (not an invoice)."""
    i, o = usage.get('input_tokens'), usage.get('output_tokens')
    if type(i) is not int or type(o) is not int or not 0 <= i <= MAX_CONTEXT or not 0 <= o <= MAX_OUTPUT:
        raise BudgetStop('Missing or out-of-bound usage; reservation remains held')
    long = i > 272_000
    # Debit all input at the cache-write rate: discounts cannot cause overspend.
    debit = Decimal(i) * Decimal('.25' if long else '.125') / 1_000_000
    debit += Decimal(o) * Decimal('.75' if long else '.50') / 1_000_000
    estimate = Decimal(i) * Decimal('.20' if long else '.10') / 1_000_000
    estimate += Decimal(o) * Decimal('.75' if long else '.50') / 1_000_000
    return micros(debit), micros(estimate)


class Ledger:
    def __init__(self, path: Path):
        self.path = path.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, scope TEXT NOT NULL, '
                       'status TEXT NOT NULL, held INTEGER NOT NULL, estimate INTEGER NOT NULL DEFAULT 0, '
                       'usage TEXT, response_id TEXT)')

    def connect(self):
        return sqlite3.connect(self.path, timeout=15, isolation_level='IMMEDIATE')

    def reserve(self, scope: str) -> str:
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT count(*) FROM calls WHERE status='pending'").fetchone()[0]:
                raise BudgetStop('Unresolved/in-flight request: no further paid calls')
            total = db.execute('SELECT coalesce(sum(held),0) FROM calls').fetchone()[0]
            scoped = db.execute('SELECT coalesce(sum(held),0) FROM calls WHERE scope=?', (scope,)).fetchone()[0]
            if total + MAX_RESERVATION > OPERATIONAL or scoped + MAX_RESERVATION > 500_000:
                raise BudgetStop('Shared budget or $0.50 per-case ceiling cannot fund the next reservation')
            rid = uuid4().hex
            db.execute('INSERT INTO calls(id,scope,status,held) VALUES(?,?,?,?)',
                       (rid, scope, 'pending', MAX_RESERVATION))
            return rid

    def settle(self, rid: str, usage: dict, response_id: str):
        import json
        debit, estimate = usage_cost(usage)
        if debit > MAX_RESERVATION:
            raise BudgetStop('Usage exceeded reserved maximum; stop and reconcile billing')
        with self.connect() as db:
            changed = db.execute("UPDATE calls SET status='settled', held=?, estimate=?, usage=?, response_id=? "
                                 "WHERE id=? AND status='pending'",
                                 (debit, estimate, json.dumps(usage), response_id, rid)).rowcount
            if changed != 1:
                raise BudgetStop('Reservation already settled or unknown')

    def summary(self) -> dict:
        with self.connect() as db:
            rows = db.execute('SELECT id,scope,status,held,estimate FROM calls ORDER BY rowid').fetchall()
        return {'absolute_limit_usd': 3, 'operational_limit_usd': 2.7,
                'accounted_upper_usd': sum(r[3] for r in rows) / 1_000_000,
                'standard_estimate_usd': sum(r[4] for r in rows) / 1_000_000,
                'pending': sum(r[2] == 'pending' for r in rows), 'calls': len(rows),
                'reservations': [dict(zip(('id','scope','status','held_microusd','estimated_microusd'),r)) for r in rows]}
