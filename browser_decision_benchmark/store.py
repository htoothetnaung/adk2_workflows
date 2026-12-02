"""Small durable run/event store; browser handles never enter session state."""
from __future__ import annotations

import json
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import time
import uuid


def data_root() -> Path:
    return Path(os.getenv("BROWSER_BENCHMARK_DATA_DIR", str(Path(__file__).resolve().parents[1] / ".browser_benchmark")))


class Store:
    def __init__(self, root: Path | None = None):
        self.root = root or data_root()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "runs.sqlite3"
        with self.connection() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created REAL, status TEXT, config TEXT, report TEXT);
              CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, created REAL, payload TEXT);
              CREATE INDEX IF NOT EXISTS event_run ON events(run_id, seq);
              CREATE TABLE IF NOT EXISTS trials(id TEXT PRIMARY KEY, run_id TEXT, payload TEXT);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def recover(self):
        with self.connection() as db:
            db.execute("UPDATE runs SET status='interrupted' WHERE status IN ('queued','running')")

    def create(self, config):
        rid = str(uuid.uuid4())
        with self.connection() as db:
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (rid, time.time(), "queued", json.dumps(config), None))
        self.event(rid, {"type": "run_status", "status": "queued"})
        return rid

    def status(self, rid, status, report=None):
        with self.connection() as db:
            if report is None:
                db.execute("UPDATE runs SET status=? WHERE id=?", (status, rid))
            else:
                db.execute("UPDATE runs SET status=?, report=? WHERE id=?", (status, json.dumps(report), rid))
        self.event(rid, {"type": "run_status", "status": status})

    def event(self, rid, payload):
        with self.connection() as db:
            cur = db.execute("INSERT INTO events(run_id,created,payload) VALUES(?,?,?)", (rid, time.time(), json.dumps(payload, default=str)))
            return cur.lastrowid

    def trial(self, rid, payload):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO trials VALUES(?,?,?)", (payload["id"], rid, json.dumps(payload, default=str)))
        self.event(rid, {"type": "trial_complete", "trial": payload})

    def get(self, rid):
        with self.connection() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
            if not row:
                return None
            trials = [json.loads(x[0]) for x in db.execute("SELECT payload FROM trials WHERE run_id=? ORDER BY rowid", (rid,))]
        return {"id": row["id"], "created": row["created"], "status": row["status"], "config": json.loads(row["config"]),
                "report": json.loads(row["report"]) if row["report"] else None, "trials": trials}

    def recent(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT id,created,status,json_extract(config,'$.mode') AS mode FROM runs ORDER BY created DESC LIMIT 20")]

    def events(self, rid, after=0):
        with self.connection() as db:
            return [{"seq": row["seq"], "created": row["created"], **json.loads(row["payload"])}
                    for row in db.execute("SELECT seq,created,payload FROM events WHERE run_id=? AND seq>? ORDER BY seq LIMIT 200", (rid, after))]

    def artifact_dir(self, rid, trial_id):
        # Only locally generated UUIDs are accepted, including on the read path.
        uuid.UUID(rid)
        uuid.UUID(trial_id)
        path = self.root / "artifacts" / rid / trial_id
        path.mkdir(parents=True, exist_ok=True)
        return path


_store = None


def get_store():
    global _store
    if _store is None:
        _store = Store()
    return _store
