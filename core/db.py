from __future__ import annotations

import os
import sqlite3
import threading
from typing import Any

_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rex.db")
_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def _connect() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
    return _conn


def init_db() -> None:
    with _lock:
        conn = _connect()
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id   INTEGER PRIMARY KEY,
                lang      TEXT DEFAULT 'id',
                default_tf TEXT DEFAULT 'H1',
                created_at INTEGER DEFAULT (strftime('%s','now'))
            );
            CREATE TABLE IF NOT EXISTS watchlist (
                user_id  INTEGER,
                pair     TEXT,
                added_at INTEGER DEFAULT (strftime('%s','now')),
                PRIMARY KEY (user_id, pair)
            );
            CREATE TABLE IF NOT EXISTS alerts (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER,
                pair       TEXT,
                direction  TEXT,
                target     REAL,
                created_at INTEGER DEFAULT (strftime('%s','now')),
                triggered  INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS signals (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol       TEXT,
                direction    TEXT,
                confidence   REAL,
                entry        REAL,
                stop         REAL,
                take         REAL,
                tf           TEXT DEFAULT 'D1',
                created_at   INTEGER DEFAULT (strftime('%s','now')),
                eval_at      INTEGER,
                outcome      TEXT,
                result_pct   REAL
            );
            """
        )
        conn.commit()


def _exec(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    with _lock:
        conn = _connect()
        cur = conn.execute(sql, params)
        rows = cur.fetchall() if sql.lstrip().upper().startswith("SELECT") else []
        conn.commit()
        return rows


def ensure_user(user_id: int, lang: str = "id") -> None:
    _exec("INSERT OR IGNORE INTO users (user_id, lang) VALUES (?, ?)", (user_id, lang))


def get_user(user_id: int) -> dict[str, Any] | None:
    rows = _exec("SELECT * FROM users WHERE user_id = ?", (user_id,))
    return dict(rows[0]) if rows else None


def set_lang(user_id: int, lang: str) -> None:
    _exec("UPDATE users SET lang = ? WHERE user_id = ?", (lang, user_id))


def set_default_tf(user_id: int, tf: str) -> None:
    _exec("UPDATE users SET default_tf = ? WHERE user_id = ?", (tf, user_id))


def watchlist_add(user_id: int, pair: str) -> None:
    _exec("INSERT OR IGNORE INTO watchlist (user_id, pair) VALUES (?, ?)", (user_id, pair))


def watchlist_remove(user_id: int, pair: str) -> None:
    _exec("DELETE FROM watchlist WHERE user_id = ? AND pair = ?", (user_id, pair))


def watchlist_get(user_id: int) -> list[str]:
    return [r["pair"] for r in _exec("SELECT pair FROM watchlist WHERE user_id = ? ORDER BY added_at DESC", (user_id,))]


def alert_add(user_id: int, pair: str, direction: str, target: float) -> int:
    with _lock:
        conn = _connect()
        cur = conn.execute(
            "INSERT INTO alerts (user_id, pair, direction, target) VALUES (?, ?, ?, ?)",
            (user_id, pair, direction, target),
        )
        conn.commit()
        return int(cur.lastrowid)


def alert_list(user_id: int) -> list[dict[str, Any]]:
    rows = _exec("SELECT * FROM alerts WHERE user_id = ? AND triggered = 0 ORDER BY created_at DESC", (user_id,))
    return [dict(r) for r in rows]


def alert_remove(alert_id: int, user_id: int) -> None:
    _exec("DELETE FROM alerts WHERE id = ? AND user_id = ?", (alert_id, user_id))


def alerts_all_active() -> list[dict[str, Any]]:
    rows = _exec("SELECT * FROM alerts WHERE triggered = 0")
    return [dict(r) for r in rows]


def alert_mark_triggered(alert_id: int) -> None:
    _exec("UPDATE alerts SET triggered = 1 WHERE id = ?", (alert_id,))


# ---------------- signal track record ----------------

def signal_record(symbol: str, direction: str, confidence: float, entry: float,
                  stop: float, take: float, tf: str = "D1", eval_hours: int = 24) -> int:
    import time

    with _lock:
        conn = _connect()
        now = int(time.time())
        cur = conn.execute(
            "INSERT INTO signals (symbol, direction, confidence, entry, stop, take, tf, created_at, eval_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (symbol, direction, confidence, entry, stop, take, tf, now, now + eval_hours * 3600),
        )
        conn.commit()
        return int(cur.lastrowid)


def signals_due(now: int | None = None) -> list[dict[str, Any]]:
    import time

    now = now or int(time.time())
    rows = _exec("SELECT * FROM signals WHERE outcome IS NULL AND eval_at <= ?", (now,))
    return [dict(r) for r in rows]


def signal_set_outcome(signal_id: int, outcome: str, result_pct: float) -> None:
    _exec("UPDATE signals SET outcome = ?, result_pct = ? WHERE id = ?", (outcome, result_pct, signal_id))


def signal_stats() -> dict[str, Any]:
    rows = _exec("SELECT outcome, result_pct FROM signals WHERE outcome IS NOT NULL")
    total = len(rows)
    wins = sum(1 for r in rows if r["outcome"] == "win")
    losses = sum(1 for r in rows if r["outcome"] == "loss")
    neutral = sum(1 for r in rows if r["outcome"] == "neutral")
    avg = sum(r["result_pct"] or 0 for r in rows) / total if total else 0.0
    return {
        "total": total,
        "wins": wins,
        "losses": losses,
        "neutral": neutral,
        "winrate": (wins / (wins + losses) * 100) if (wins + losses) else 0.0,
        "avg_pct": avg,
    }
