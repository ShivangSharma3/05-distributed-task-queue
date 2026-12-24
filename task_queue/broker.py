"""Durable queue with a single SQLite writer and expiring worker leases."""
import json
import sqlite3
import time
from contextlib import contextmanager
from uuid import uuid4

LEASE_SECONDS = 15


class Conflict(Exception):
    pass


class Broker:
    def __init__(self, path, clock=time.time):
        self.path = path
        self.clock = clock
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, request_key TEXT UNIQUE, payload TEXT NOT NULL,
                    state TEXT NOT NULL, created REAL, due REAL, attempt INTEGER DEFAULT 0,
                    worker TEXT, lease TEXT, deadline REAL, result TEXT, error TEXT
                );
                CREATE INDEX IF NOT EXISTS ready ON jobs(state, due);
                CREATE INDEX IF NOT EXISTS running ON jobs(state, deadline);
                CREATE INDEX IF NOT EXISTS recent ON jobs(created DESC);
                CREATE TABLE IF NOT EXISTS workers (name TEXT PRIMARY KEY, seen REAL);
            """)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    @staticmethod
    def public(row):
        item = dict(row)
        item.pop("lease")
        item.pop("request_key")
        item.update(json.loads(item.pop("payload")))
        return item

    def submit(self, job, key):
        payload = job.model_dump_json()
        with self.transaction() as db:
            if key:
                old = db.execute("SELECT * FROM jobs WHERE request_key=?", (key,)).fetchone()
                if old:
                    if old["payload"] != payload:
                        raise Conflict("This key already identifies a different job")
                    return self.public(old)
            now = self.clock()
            job_id = uuid4().hex
            db.execute("INSERT INTO jobs(id,request_key,payload,state,created,due) VALUES(?,?,?,?,?,?)",
                       (job_id, key, payload, "scheduled" if job.delay else "queued", now, now + job.delay))
            return self.public(db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def fail(self, db, row, now, error):
        exhausted = row["attempt"] >= json.loads(row["payload"])["max_attempts"]
        state = "dead" if exhausted else "retry"
        due = now + 2 ** row["attempt"]
        db.execute("""UPDATE jobs SET state=?, due=?, error=?, lease=NULL, deadline=NULL
                      WHERE id=?""", (state, due, error, row["id"]))

    def recover(self, db, now):
        expired = db.execute("SELECT * FROM jobs WHERE state='running' AND deadline<=?", (now,))
        for row in expired.fetchall():
            self.fail(db, row, now, "Worker lease expired")

    def claim(self, name):
        with self.transaction() as db:
            now = self.clock()
            self.recover(db, now)
            db.execute("INSERT OR REPLACE INTO workers(name,seen) VALUES(?,?)", (name, now))
            row = db.execute("""SELECT * FROM jobs WHERE state IN ('queued','retry','scheduled')
                                AND due<=? ORDER BY due, rowid LIMIT 1""", (now,)).fetchone()
            if row is None:
                return None
            lease = uuid4().hex
            db.execute("""UPDATE jobs SET state='running', worker=?, lease=?, deadline=?,
                          attempt=attempt+1 WHERE id=?""", (name, lease, now+LEASE_SECONDS, row["id"]))
            return {"id": row["id"], "lease": lease, "attempt": row["attempt"] + 1,
                    **json.loads(row["payload"])}

    def finish(self, job_id, report):
        with self.transaction() as db:
            now = self.clock()
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row or row["lease"] != report.lease or row["deadline"] <= now:
                raise Conflict("Lease is no longer active")
            if report.error is not None:
                self.fail(db, row, now, report.error)
            else:
                db.execute("""UPDATE jobs SET state='done', result=?, error=NULL, deadline=NULL,
                              lease=NULL WHERE id=?""", (report.result, job_id))

    def get(self, job_id):
        with self.transaction() as db:
            self.recover(db, self.clock())
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            return self.public(row) if row else None

    def snapshot(self):
        with self.transaction() as db:
            now = self.clock()
            self.recover(db, now)
            counts = dict(db.execute("SELECT state, count(*) FROM jobs GROUP BY state"))
            rows = db.execute("SELECT * FROM jobs ORDER BY created DESC, rowid DESC LIMIT 50")
            jobs = [self.public(row) for row in rows]
            workers = [r[0] for r in db.execute("SELECT name FROM workers WHERE seen>? ORDER BY name",
                                                 (now-LEASE_SECONDS,))]
            active = dict(db.execute("SELECT worker,id FROM jobs WHERE state='running'"))
            return {"counts": counts, "jobs": jobs, "workers": workers, "active": active}
