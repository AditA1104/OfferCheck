"""Single-host admission and dispatch accounting. No message or search text stored."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time


@dataclass(frozen=True)
class Limits:
    investigation: int = 10
    session: int = 15
    application: int = 40
    concurrency: int = 1
    per_minute: int = 4
    seconds: int = 45

    def __post_init__(self):
        for value, ceiling in ((self.investigation, 12), (self.session, 10000),
                               (self.application, 10000), (self.concurrency, 3),
                               (self.per_minute, 30), (self.seconds, 45)):
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValueError("Invalid execution limit")


class Denied(Exception):
    pass


def storage():
    folder = Path(__file__).resolve().parents[2] / ".offercheck-usage"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / "usage.sqlite"
    if folder.resolve() != folder or folder.stat().st_mode & 0o077 or path.is_symlink():
        raise OSError("Unsafe usage directory")
    return path


def ledger_error(exc):
    code = getattr(exc, "sqlite_errorcode", 0) & 255
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return "ledger_locked"
    if isinstance(exc, sqlite3.IntegrityError) or code in (sqlite3.SQLITE_SCHEMA, sqlite3.SQLITE_ERROR):
        return "ledger_accounting"
    return "ledger_persistence"


class Ledger:
    def __init__(self, limits, path, *, approve_ceiling=False):
        self.limits = limits
        self.session = secrets.token_hex(16)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, timeout=0.25, check_same_thread=False)
        self.db.executescript("""
          PRAGMA trusted_schema=OFF;
          PRAGMA synchronous=FULL;
          CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY, ceiling INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, scope TEXT NOT NULL, session TEXT NOT NULL,
            started REAL NOT NULL, held INTEGER NOT NULL, active INTEGER NOT NULL);
        """)

        # A restart with defaults (including the CLI) cannot silently widen a
        # previously configured application ceiling.
        with self.transaction() as q:
            # The original composite key rejected a second discovery on the same route.
            # Archive the original rows verbatim and migrate once under the write lock.
            columns = [r[1] for r in q("PRAGMA table_info(calls)")]
            legacy = ["run", "provider", "stage", "fingerprint", "done"]
            if columns == legacy:
                q("ALTER TABLE calls RENAME TO calls_v1")
            elif columns and columns != ["attempt", *legacy]:
                raise sqlite3.IntegrityError("Unexpected ledger schema")
            q("""CREATE TABLE IF NOT EXISTS calls (
                 attempt INTEGER PRIMARY KEY, run TEXT, provider TEXT, stage TEXT,
                 fingerprint TEXT, done INTEGER DEFAULT 0)""")
            if columns == legacy:
                q("""INSERT INTO calls(run,provider,stage,fingerprint,done)
                     SELECT run,provider,stage,fingerprint,done FROM calls_v1""")
            q("INSERT OR IGNORE INTO policy VALUES(1,?)", (limits.application,))
            if approve_ceiling:
                q("UPDATE policy SET ceiling=? WHERE id=1", (limits.application,))
            else:
                q("UPDATE policy SET ceiling=min(ceiling,?) WHERE id=1", (limits.application,))

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield self.db.execute

    def capacity(self, query):
        def used(session):
            return query("""SELECT coalesce(sum(held),0) +
                (SELECT count(*) FROM calls JOIN runs ON calls.run=runs.id
                 WHERE stage='execute' AND (? IS NULL OR session=?))
                FROM runs WHERE ? IS NULL OR session=?""", (session,)*4).fetchone()[0]
        ceiling = query("SELECT ceiling FROM policy WHERE id=1").fetchone()[0]
        session = max(0, self.limits.session-used(self.session))
        installation = max(0, ceiling-used(None))
        held = query("SELECT coalesce(sum(held),0) FROM runs").fetchone()[0]
        return dict(reserved=held, session_remaining=session, application_remaining=installation,
                    session_limit=self.limits.session, application_limit=ceiling,
                    remaining=min(session, installation))

    def available(self, query):
        return self.capacity(query)["remaining"]

    def snapshot(self, query):
        total, confirmed, session = query("""
            SELECT count(*),coalesce(sum(done),0),coalesce(sum(session=?),0)
            FROM calls JOIN runs ON runs.id=calls.run WHERE stage='execute'""",
            (self.session,)).fetchone()
        return dict(application_attempts=total, application_responses=confirmed,
                    session_attempts=session, credits=None, **self.capacity(query))

    def status(self):
        # Read-only snapshot should not contend for the writer reservation.
        with self.lock, self.db:
            self.db.execute("BEGIN")
            return self.snapshot(self.db.execute)

    def remaining(self):
        return self.status()["remaining"]

    def begin(self, request_id, fields):
        # Fingerprint only explicitly approved public terms. Review edits to the
        # private message cannot bypass a pending submission for the same scope.
        canonical = {k: " ".join(v.casefold().split()) for k,v in fields.items()}
        scope = hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()
        now = time.time()
        with self.transaction() as q:
            if q("""SELECT 1 FROM runs WHERE id=? OR (scope=? AND
                    (active=1 OR started>? OR EXISTS (SELECT 1 FROM calls
                     WHERE run=runs.id AND stage='execute' AND done=0)))""",
                 (request_id, scope, now-60)).fetchone():
                raise Denied(409)
            if (q("SELECT count(*) FROM runs WHERE active=1").fetchone()[0] >= self.limits.concurrency
                    or q("SELECT count(*) FROM runs WHERE started>?", (now-60,)).fetchone()[0]
                    >= self.limits.per_minute):
                raise Denied(429)
            held = min(self.limits.investigation, self.available(q))
            if not held:
                raise Denied(403)
            q("INSERT INTO runs VALUES (?,?,?,?,?,1)", (request_id,scope,self.session,now,held))
        return Permit(self, request_id, held)


class Permit:
    def __init__(self, ledger, key, budget):
        self.ledger, self.key, self.budget = ledger, key, budget
        self.closed = threading.Event()
        self.stopped = set()
        self.phases = {}
        self.deadline = time.monotonic()+ledger.limits.seconds

    def progress(self, provider, phase):
        self.check()
        with self.ledger.lock:
            if provider in self.stopped:
                raise Denied(409)
            self.phases[provider] = phase

    def stop(self, provider):
        with self.ledger.lock:
            self.stopped.add(provider)

    def check(self):
        if self.closed.is_set() or time.monotonic() >= self.deadline:
            raise Denied(409)

    def dispatch(self, provider, stage, fingerprint=None):
        # Commit before the network write. A crash or failed write can overcount,
        # never refund an ambiguous attempt. MCP initialization is not execution.
        self.check()
        if stage in ("initialize", "notifications/initialized"):
            self.progress(provider, "initialization")
            return
        with self.ledger.transaction() as q:
            self.check()
            if provider in self.stopped:
                raise Denied(409)
            if stage not in ("search", "execute"):
                raise Denied(409)
            if stage == "search" and q(
                    "SELECT COUNT(*) FROM calls WHERE run=? AND stage='search'",
                    (self.key,)).fetchone()[0] >= self.budget:
                raise Denied(403)
            if stage == "execute":
                if not fingerprint or q("""SELECT 1 FROM calls WHERE stage='execute' AND
                        ((fingerprint=? AND (done=0 OR run=?)) OR (run=? AND provider=? AND done=0))""",
                        (fingerprint,self.key,self.key,provider)).fetchone():
                    raise Denied(409)
                if q("UPDATE runs SET held=held-1 WHERE id=? AND active=1 AND held>0",
                     (self.key,)).rowcount != 1:
                    raise Denied(403)
            q("INSERT INTO calls(run,provider,stage,fingerprint) VALUES(?,?,?,?)",
              (self.key,provider,stage,fingerprint))
            self.phases[provider] = "discovery" if stage=="search" else "execution"

    def settlement(self):
        return self.ledger.transaction()

    def complete(self, provider):
        # Dispatch admits only one outstanding execution per provider and run.
        with self.settlement() as q:
            changed = q("""UPDATE calls SET done=1 WHERE run=? AND provider=?
                           AND stage='execute' AND done=0""", (self.key,provider))
            if changed.rowcount != 1:
                raise sqlite3.IntegrityError("Unmatched execution")

    def finish(self):
        self.closed.set()
        with self.settlement() as q:
            q("UPDATE runs SET held=0, active=0 WHERE id=?", (self.key,))
            rows = q("SELECT stage,done FROM calls WHERE run=?", (self.key,)).fetchall()
            return dict(discoveries=sum(stage=="search" for stage,_ in rows),
                        attempts=sum(stage=="execute" for stage,_ in rows),
                        confirmed=sum(done for _,done in rows),
                        **self.ledger.snapshot(q))
