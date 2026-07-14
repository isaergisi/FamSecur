from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Iterator

from config import DATA_DIR

DB_PATH = DATA_DIR / "famsecur.db"


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        yield db
        db.commit()
    finally:
        db.close()


def initialize() -> None:
    with connection() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS whitelist (
              domain TEXT PRIMARY KEY COLLATE NOCASE,
              note TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS block_events (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              domain TEXT NOT NULL,
              category TEXT NOT NULL,
              score INTEGER NOT NULL,
              reason TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_created ON block_events(created_at DESC);
            """
        )


def normalize_domain(domain: str) -> str:
    return domain.strip().lower().rstrip(".")


def is_whitelisted(domain: str) -> bool:
    domain = normalize_domain(domain)
    with connection() as db:
        rows = db.execute("SELECT domain FROM whitelist").fetchall()
    return any(domain == row["domain"] or domain.endswith("." + row["domain"]) for row in rows)


def whitelist() -> list[dict[str, str]]:
    with connection() as db:
        rows = db.execute("SELECT domain, note, created_at FROM whitelist ORDER BY domain").fetchall()
    return [dict(row) for row in rows]


def add_whitelist(domain: str, note: str = "") -> dict[str, str]:
    domain = normalize_domain(domain)
    if not domain or "." not in domain or " " in domain:
        raise ValueError("Geçerli bir alan adı girin")
    record = {"domain": domain, "note": note.strip()[:160], "created_at": datetime.now(UTC).isoformat()}
    with connection() as db:
        db.execute(
            "INSERT OR REPLACE INTO whitelist(domain, note, created_at) VALUES (:domain, :note, :created_at)",
            record,
        )
    return record


def remove_whitelist(domain: str) -> None:
    with connection() as db:
        db.execute("DELETE FROM whitelist WHERE domain = ?", (normalize_domain(domain),))


def log_block(domain: str, category: str, score: int, reason: str) -> None:
    with connection() as db:
        db.execute(
            """INSERT INTO block_events(domain, category, score, reason, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (normalize_domain(domain), category, score, reason[:500], datetime.now(UTC).isoformat()),
        )


def events(limit: int = 100) -> list[dict[str, object]]:
    try:
        limit = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        limit = 100
    with connection() as db:
        rows = db.execute(
            """SELECT id, domain, category, score, reason, created_at
               FROM block_events ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def event_stats() -> dict[str, object]:
    with connection() as db:
        total = db.execute("SELECT COUNT(*) FROM block_events").fetchone()[0]
        by_category = db.execute(
            "SELECT category, COUNT(*) AS count FROM block_events GROUP BY category ORDER BY count DESC"
        ).fetchall()
    return {"total": total, "by_category": [dict(row) for row in by_category]}


def prune_events(retention_days: int = 30) -> int:
    retention_days = max(1, min(int(retention_days), 365))
    cutoff = (datetime.now(UTC) - timedelta(days=retention_days)).isoformat()
    with connection() as db:
        cursor = db.execute("DELETE FROM block_events WHERE created_at < ?", (cutoff,))
    return cursor.rowcount
