import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import HTTPException


def connect():
    # FastAPI can resume a request on another worker thread. Keep each connection local
    # to one request and let write() begin transactions explicitly.
    db = sqlite3.connect(
        os.getenv("LEDGER_DB", "ledger.sqlite3"),
        timeout=5,
        check_same_thread=False,
        isolation_level=None,
    )
    # Expose named columns to avoid relying on SELECT column positions.
    db.row_factory = sqlite3.Row
    # SQLite requires foreign key enforcement on every new connection.
    db.execute("PRAGMA foreign_keys=ON")
    # Ensure implicit deletes from REPLACE also fire the history protection triggers.
    db.execute("PRAGMA recursive_triggers=ON")
    return db


def initialize():
    with closing(connect()) as db:
        # WAL lets other connections read committed data while a writer prepares
        # changes.
        db.execute("PRAGMA journal_mode=WAL")
        # The schema uses IF NOT EXISTS so startup can safely repeat on an existing
        # file.
        db.executescript(Path(__file__).with_name("schema.sql").read_text())
        # Protect both types of history against direct edits. Only fixed internal names
        # are interpolated into the trigger definitions.
        for table in ("transactions", "audit_logs"):
            for action in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS block_{table}_{action}
                 BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'immutable history'); END""")


def database():
    # FastAPI reuses this dependency within the request. Close it even on failure.
    with closing(connect()) as db:
        try:
            yield db
        except sqlite3.OperationalError as exc:
            # After the five-second lock timeout, signal that a retry may succeed.
            # Propagate unrelated database errors.
            if "locked" in str(exc):
                raise HTTPException(503, "Database busy, retry") from exc
            raise


@contextmanager
def write(db):
    # The connection context commits on success and rolls back on exceptions.
    with db:
        # Reserve the writer slot before any reads to avoid upgrading a read lock
        # while another connection is already writing.
        db.execute("BEGIN IMMEDIATE")
        yield


@contextmanager
def row_savepoint(db):
    # Keep the outcome row outside the savepoint so it survives validation failures.
    db.execute("SAVEPOINT movement")
    try:
        yield
    except Exception:
        db.execute("ROLLBACK TO movement")
        raise
    finally:
        # ROLLBACK TO leaves the savepoint active until it is explicitly released.
        db.execute("RELEASE movement")
