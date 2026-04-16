"""
db/database.py — SQLite persistence layer.
"""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from typing import Dict, List, Optional

from config import settings


@contextmanager
def _conn():
    conn = sqlite3.connect(settings.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id          TEXT PRIMARY KEY,
            topic       TEXT NOT NULL,
            status      TEXT NOT NULL DEFAULT 'running',
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL,
            confidence  REAL,
            findings    INTEGER DEFAULT 0,
            sources     INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS reports (
            id          TEXT PRIMARY KEY,
            session_id  TEXT NOT NULL REFERENCES sessions(id),
            content     TEXT NOT NULL,
            critique    TEXT,
            fact_checks TEXT,
            word_count  INTEGER DEFAULT 0,
            created_at  TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS progress_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL REFERENCES sessions(id),
            agent       TEXT,
            message     TEXT,
            data        TEXT,
            created_at  TEXT NOT NULL
        );
        """)


def create_session(topic: str) -> str:
    sid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    with _conn() as c:
        c.execute(
            "INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?)",
            (sid, topic, "running", now, now, None, 0, 0),
        )
    return sid


def update_session(
    session_id: str,
    status: str,
    confidence: float = None,
    findings: int = None,
    sources: int = None,
):
    now = datetime.utcnow().isoformat()
    with _conn() as c:
        c.execute(
            "UPDATE sessions SET status=?, confidence=?, findings=?, sources=?, updated_at=? WHERE id=?",
            (status, confidence, findings, sources, now, session_id),
        )


def get_session(session_id: str) -> Optional[Dict]:
    with _conn() as c:
        row = c.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
    return dict(row) if row else None


def list_sessions(limit: int = 50) -> List[Dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def delete_session(session_id: str):
    with _conn() as c:
        for t in ("progress_log", "reports"):
            c.execute(f"DELETE FROM {t} WHERE session_id=?", (session_id,))
        c.execute("DELETE FROM sessions WHERE id=?", (session_id,))


def save_report(
    session_id: str,
    content: str,
    critique: str = None,
    fact_checks: List[Dict] = None,
) -> str:
    rid = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    with _conn() as c:
        c.execute(
            "INSERT INTO reports VALUES (?,?,?,?,?,?,?)",
            (
                rid, session_id, content, critique,
                json.dumps(fact_checks or []),
                len(content.split()),
                now,
            ),
        )
    return rid


def get_report(session_id: str) -> Optional[Dict]:
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM reports WHERE session_id=? ORDER BY created_at DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    if row:
        r = dict(row)
        r["fact_checks"] = json.loads(r.get("fact_checks") or "[]")
        return r
    return None


def log_progress(session_id: str, agent: str, message: str, data: Dict = None):
    now = datetime.utcnow().isoformat()
    with _conn() as c:
        c.execute(
            "INSERT INTO progress_log (session_id,agent,message,data,created_at) VALUES (?,?,?,?,?)",
            (session_id, agent, message, json.dumps(data or {}), now),
        )


def get_progress(session_id: str, limit: int = 50) -> List[Dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM progress_log WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    result = []
    for r in reversed(rows):
        d = dict(r)
        d["data"] = json.loads(d.get("data") or "{}")
        result.append(d)
    return result


init_db()