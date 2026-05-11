"""
Cache layer — SQLite-backed, TTL per data type, versioned keys.
cache_key format: "{ticker}:{data_type}:{period}:v1"
"""
import sqlite3
import json
import time
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parent / "alphalens.db"

TTL = {
    "10K":        7   * 24 * 3600,   # 7 days
    "8K":         7   * 24 * 3600,
    "transcript": 90  * 24 * 3600,   # 90 days
    "financials": 1   * 24 * 3600,   # 1 day
    "news":       6   * 3600,         # 6 hours
}

SCHEMA_VERSION = "v1"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cache (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            expires_at REAL NOT NULL,
            created_at REAL NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS debate_sessions (
            session_id  TEXT PRIMARY KEY,
            ticker      TEXT NOT NULL,
            thesis      TEXT NOT NULL,
            rounds_json TEXT NOT NULL,
            judge_json  TEXT,
            tokens_used INTEGER DEFAULT 0,
            created_at  REAL NOT NULL
        )
    """)
    conn.commit()
    return conn


def make_key(ticker: str, data_type: str, period: str = "latest") -> str:
    return f"{ticker.upper()}:{data_type}:{period}:{SCHEMA_VERSION}"


def get(key: str) -> Any | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT value, expires_at FROM cache WHERE key = ?", (key,)
        ).fetchone()
    if not row:
        return None
    value, expires_at = row
    if time.time() > expires_at:
        return None          # expired — treat as miss
    return json.loads(value)


def set(key: str, value: Any, data_type: str) -> None:
    ttl_seconds = TTL.get(data_type, 24 * 3600)
    now = time.time()
    with _conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO cache (key, value, expires_at, created_at)
               VALUES (?, ?, ?, ?)""",
            (key, json.dumps(value), now + ttl_seconds, now),
        )


def invalidate(ticker: str, data_type: str | None = None) -> int:
    """Remove cache entries for a ticker. Optionally filter by data_type."""
    pattern = f"{ticker.upper()}:{data_type or '%'}:%:{SCHEMA_VERSION}"
    with _conn() as conn:
        cur = conn.execute("DELETE FROM cache WHERE key LIKE ?", (pattern,))
        return cur.rowcount


def save_session(session: dict) -> None:
    now = time.time()
    with _conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO debate_sessions
               (session_id, ticker, thesis, rounds_json, judge_json, tokens_used, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                session["session_id"],
                session["ticker"],
                session["thesis"],
                json.dumps(session.get("rounds", [])),
                json.dumps(session.get("judge")) if session.get("judge") else None,
                session.get("tokens_used", 0),
                now,
            ),
        )


def load_session(session_id: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM debate_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
    if not row:
        return None
    cols = ["session_id", "ticker", "thesis", "rounds_json", "judge_json",
            "tokens_used", "created_at"]
    d = dict(zip(cols, row))
    d["rounds"] = json.loads(d.pop("rounds_json"))
    d["judge"]  = json.loads(d.pop("judge_json")) if d["judge_json"] else None
    return d