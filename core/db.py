"""
SQLite connection factory and schema initialisation.

One connection per thread (threading.local). WAL mode lets the _agent_loop
background thread and the Starlette request thread read concurrently while
serialising writes through SQLite's WAL mechanism.

Volume mount point: /app/data  (override via DB_PATH env var)
"""

import os
import sqlite3
import threading

DB_PATH = os.environ.get("DB_PATH", "/app/data/wallet.db")

_local = threading.local()


def get_conn() -> sqlite3.Connection:
    """Return the per-thread SQLite connection, creating it on first call."""
    if not getattr(_local, "conn", None):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        _local.conn = conn
    return _local.conn


def init_db() -> None:
    """Create all tables and indexes. Safe to call multiple times (IF NOT EXISTS)."""
    conn = get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS transactions (
            id          TEXT PRIMARY KEY,
            user_id     TEXT NOT NULL,
            date        TEXT NOT NULL,
            amount      REAL NOT NULL,
            merchant    TEXT NOT NULL DEFAULT '',
            category    TEXT NOT NULL DEFAULT 'Other',
            note        TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_tx_user_date
            ON transactions(user_id, date);

        CREATE TABLE IF NOT EXISTS alerts (
            id          TEXT PRIMARY KEY,
            user_id     TEXT NOT NULL,
            type        TEXT NOT NULL,
            threshold   REAL NOT NULL,
            category    TEXT NOT NULL DEFAULT '',
            set_at      TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_alerts_user
            ON alerts(user_id);

        CREATE TABLE IF NOT EXISTS groups (
            id          TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            created_by  TEXT NOT NULL,
            created_at  TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS group_members (
            group_id    TEXT NOT NULL,
            user_id     TEXT NOT NULL,
            nickname    TEXT NOT NULL,
            role        TEXT NOT NULL DEFAULT 'member',
            joined_at   TEXT NOT NULL,
            updated_at  TEXT,
            PRIMARY KEY (group_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_gm_user
            ON group_members(user_id);

        CREATE TABLE IF NOT EXISTS group_transactions (
            id          TEXT PRIMARY KEY,
            group_id    TEXT NOT NULL,
            user_id     TEXT NOT NULL,
            date        TEXT NOT NULL,
            amount      REAL NOT NULL,
            merchant    TEXT NOT NULL DEFAULT '',
            category    TEXT NOT NULL DEFAULT 'Other',
            note        TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_gtx_group_date
            ON group_transactions(group_id, date);

        CREATE TABLE IF NOT EXISTS user_settings (
            user_id     TEXT NOT NULL,
            key         TEXT NOT NULL,
            value       TEXT NOT NULL,
            updated_at  TEXT NOT NULL,
            PRIMARY KEY (user_id, key)
        );
    """)
    conn.commit()
