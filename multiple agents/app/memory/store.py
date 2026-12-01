import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    background TEXT,
    transcript TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    ruling_conclusion TEXT,
    ruling_comment TEXT,
    created_at TEXT NOT NULL,
    ruled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_decisions_status_created ON decisions(status, created_at DESC);
"""


def _connect():
    path = Path(settings.db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = _connect()
    try:
        with conn:
            conn.executescript(_SCHEMA)
    finally:
        conn.close()


def save_decision(decision_id: str, question: str, background: str, transcript: dict, created_at: str):
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO decisions (id, question, background, transcript, status, created_at) "
                "VALUES (?, ?, ?, ?, 'pending', ?)",
                (
                    decision_id,
                    question,
                    background,
                    json.dumps(transcript, ensure_ascii=False),
                    created_at,
                ),
            )
    finally:
        conn.close()


def get_decision(decision_id: str) -> Optional[dict]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def list_decisions(limit: int = 50) -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, question, status, ruling_conclusion, created_at, ruled_at "
            "FROM decisions ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def update_ruling(decision_id: str, conclusion: str, comment: str) -> None:
    ruled_at = datetime.now(timezone.utc).isoformat()
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "UPDATE decisions SET status = 'ruled', ruling_conclusion = ?, ruling_comment = ?, ruled_at = ? WHERE id = ?",
                (conclusion, comment, ruled_at, decision_id),
            )
    finally:
        conn.close()


def _tokens(text: str) -> list[str]:
    return re.findall(r"[\u4e00-\u9fa5]{2,6}|[A-Za-z0-9]{2,}", text)


def find_similar(question: str, limit: int = 3) -> list[dict]:
    """关键词模糊匹配已裁决的历史决策（语义检索将在知识库阶段接入）。"""
    tokens = _tokens(question)[:6]
    seen: set[str] = set()
    results: list[dict] = []

    conn = _connect()
    try:
        for tok in tokens:
            rows = conn.execute(
                "SELECT id, question, ruling_conclusion, ruling_comment FROM decisions "
                "WHERE status = 'ruled' AND question LIKE ? "
                "ORDER BY created_at DESC LIMIT ?",
                (f"%{tok}%", limit),
            ).fetchall()
            for row in rows:
                if row["id"] not in seen:
                    seen.add(row["id"])
                    results.append(
                        {
                            "id": row["id"],
                            "question": row["question"],
                            "conclusion": row["ruling_conclusion"],
                            "comment": row["ruling_comment"],
                        }
                    )
            if len(results) >= limit:
                break
    finally:
        conn.close()

    if not results:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT id, question, ruling_conclusion, ruling_comment FROM decisions "
                "WHERE status = 'ruled' ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            results = [
                {
                    "id": row["id"],
                    "question": row["question"],
                    "conclusion": row["ruling_conclusion"],
                    "comment": row["ruling_comment"],
                }
                for row in rows
            ]
        finally:
            conn.close()

    return results[:limit]
