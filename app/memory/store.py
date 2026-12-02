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
    ruled_at TEXT,
    user_id TEXT DEFAULT '',
    chosen_plan_key TEXT,
    chosen_plan_name TEXT
);
CREATE INDEX IF NOT EXISTS idx_decisions_status_created ON decisions(status, created_at DESC);

CREATE TABLE IF NOT EXISTS plan_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    decision_id TEXT,
    plan_key TEXT NOT NULL,
    plan_name TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pref_user ON plan_preferences(user_id);

CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    pw_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_username ON sessions(username);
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
            # 旧库迁移：decisions 表补 user_id 列（必须在建 user_id 索引之前）
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(decisions)").fetchall()}
            if "user_id" not in cols:
                conn.execute("ALTER TABLE decisions ADD COLUMN user_id TEXT DEFAULT ''")
            if "chosen_plan_key" not in cols:
                conn.execute("ALTER TABLE decisions ADD COLUMN chosen_plan_key TEXT")
            if "chosen_plan_name" not in cols:
                conn.execute("ALTER TABLE decisions ADD COLUMN chosen_plan_name TEXT")
            # 迁移完成后再创建依赖 user_id 的索引
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_decisions_user_created "
                "ON decisions(user_id, created_at DESC)"
            )
    finally:
        conn.close()


# ---------- 用户 ----------
def create_user(username: str, pw_hash: str, salt: str) -> None:
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO users (username, pw_hash, salt, created_at) VALUES (?, ?, ?, ?)",
                (username, pw_hash, salt, datetime.now(timezone.utc).isoformat()),
            )
    finally:
        conn.close()


def get_user(username: str) -> Optional[dict]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


# ---------- 会话 ----------
def create_session(token: str, username: str, expires_at: str) -> None:
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO sessions (token, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (token, username, datetime.now(timezone.utc).isoformat(), expires_at),
            )
    finally:
        conn.close()


def get_session(token: str) -> Optional[dict]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    data = dict(row)
    try:
        if datetime.fromisoformat(data["expires_at"]) < datetime.now(timezone.utc):
            delete_session(token)
            return None
    except ValueError:
        return None
    return data


def delete_session(token: str) -> None:
    conn = _connect()
    try:
        with conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    finally:
        conn.close()


# ---------- 决策 ----------
def save_decision(decision_id: str, question: str, background: str, transcript: dict,
                  created_at: str, user_id: str = ""):
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO decisions (id, question, background, transcript, status, created_at, user_id) "
                "VALUES (?, ?, ?, ?, 'pending', ?, ?)",
                (
                    decision_id,
                    question,
                    background,
                    json.dumps(transcript, ensure_ascii=False),
                    created_at,
                    user_id,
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


def list_decisions(user_id: str, limit: int = 100) -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, question, status, ruling_conclusion, created_at, ruled_at "
            "FROM decisions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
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


# ---------- 方案偏好 ----------
def save_preference(user_id: str, decision_id: str, plan_key: str, plan_name: str = "") -> None:
    """记录用户对某个方案的偏好，同时写回该决策单。"""
    created_at = datetime.now(timezone.utc).isoformat()
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO plan_preferences (user_id, decision_id, plan_key, plan_name, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, decision_id, plan_key, plan_name, created_at),
            )
            conn.execute(
                "UPDATE decisions SET chosen_plan_key = ?, chosen_plan_name = ? WHERE id = ?",
                (plan_key, plan_name, decision_id),
            )
    finally:
        conn.close()


def get_preference_hint(user_id: str) -> str:
    """返回该用户的方案偏好画像，供汇总 AI 参考；无记录则返回空串。"""
    if not user_id:
        return ""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT plan_name, COUNT(*) AS c FROM plan_preferences "
            "WHERE user_id = ? GROUP BY plan_name ORDER BY c DESC",
            (user_id,),
        ).fetchall()
    finally:
        conn.close()
    total = sum(r["c"] for r in rows)
    if total <= 0:
        return ""
    top = rows[0]
    pct = round(top["c"] * 100 / total)
    if not top["plan_name"]:
        return ""
    return f"用户过往在类似决策中更倾向「{top['plan_name']}」这一偏向的方案（占其已选方案的 {pct}%），可作为排序参考。"



def _tokens(text: str) -> list[str]:
    return re.findall(r"[\u4e00-\u9fa5]{2,6}|[A-Za-z0-9]{2,}", text)


def find_similar(question: str, user_id: str, limit: int = 3) -> list[dict]:
    """关键词模糊匹配当前用户已裁决的历史决策（语义检索将在知识库阶段接入）。"""
    tokens = _tokens(question)[:6]
    seen: set[str] = set()
    results: list[dict] = []

    conn = _connect()
    try:
        for tok in tokens:
            rows = conn.execute(
                "SELECT id, question, ruling_conclusion, ruling_comment FROM decisions "
                "WHERE status = 'ruled' AND user_id = ? AND question LIKE ? "
                "ORDER BY created_at DESC LIMIT ?",
                (user_id, f"%{tok}%", limit),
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
                "WHERE status = 'ruled' AND user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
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
