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
    question TEXT NOT NULL DEFAULT '',   -- 兼容旧库：存岗位/问题
    background TEXT,                      -- 兼容旧库：存合同条款
    job TEXT,
    contract TEXT,
    company_hint TEXT,
    constraints TEXT,
    transcript TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    verdict TEXT,
    ruling_conclusion TEXT,
    ruling_comment TEXT,
    created_at TEXT NOT NULL,
    ruled_at TEXT,
    user_id TEXT DEFAULT '',
    choice_key TEXT,
    choice_name TEXT,
    answers TEXT
);
CREATE INDEX IF NOT EXISTS idx_decisions_status_created ON decisions(status, created_at DESC);

CREATE TABLE IF NOT EXISTS choice_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    analysis_id TEXT,
    choice_key TEXT NOT NULL,
    choice_name TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_choice_user ON choice_preferences(user_id);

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


def _ensure_columns(conn) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(decisions)").fetchall()}
    add = {
        "job": "TEXT",
        "contract": "TEXT",
        "company_hint": "TEXT",
        "constraints": "TEXT",
        "verdict": "TEXT",
        "choice_key": "TEXT",
        "choice_name": "TEXT",
        "answers": "TEXT",
        "user_id": "TEXT DEFAULT ''",
    }
    for name, typ in add.items():
        if name not in cols:
            conn.execute(f"ALTER TABLE decisions ADD COLUMN {name} {typ}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_decisions_user_created ON decisions(user_id, created_at DESC)"
    )


def init_db():
    conn = _connect()
    try:
        with conn:
            conn.executescript(_SCHEMA)
            _ensure_columns(conn)
            # 旧 plan_preferences 迁移到 choice_preferences（若存在）
            tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "plan_preferences" in tables:
                try:
                    conn.execute(
                        "INSERT INTO choice_preferences (user_id, analysis_id, choice_key, choice_name, created_at) "
                        "SELECT user_id, decision_id, plan_key, plan_name, created_at FROM plan_preferences"
                    )
                except sqlite3.Error:
                    pass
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


# ---------- 分析记录 ----------
def save_analysis(analysis_id: str, job: str, contract: str, company_hint: str,
                  constraints: str, transcript: dict, created_at: str, user_id: str = ""):
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO decisions "
                "(id, question, background, job, contract, company_hint, constraints, "
                " transcript, status, verdict, created_at, user_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
                (
                    analysis_id,
                    job,
                    contract,
                    job,
                    contract,
                    company_hint,
                    constraints,
                    json.dumps(transcript, ensure_ascii=False),
                    transcript.get("verdict", ""),
                    created_at,
                    user_id,
                ),
            )
    finally:
        conn.close()


def get_analysis(analysis_id: str) -> Optional[dict]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM decisions WHERE id = ?", (analysis_id,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def list_analyses(user_id: str, limit: int = 100) -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, job, question, company_hint, status, verdict, ruling_conclusion, "
            "created_at, ruled_at, transcript FROM decisions "
            "WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def update_ruling(analysis_id: str, conclusion: str, comment: str) -> None:
    ruled_at = datetime.now(timezone.utc).isoformat()
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "UPDATE decisions SET status = 'ruled', ruling_conclusion = ?, ruling_comment = ?, ruled_at = ? WHERE id = ?",
                (conclusion, comment, ruled_at, analysis_id),
            )
    finally:
        conn.close()


def save_answers(analysis_id: str, answers: list) -> None:
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "UPDATE decisions SET answers = ? WHERE id = ?",
                (json.dumps(answers, ensure_ascii=False), analysis_id),
            )
    finally:
        conn.close()


# ---------- 处置偏好 ----------
def save_choice(user_id: str, analysis_id: str, choice_key: str, choice_name: str = "") -> None:
    created_at = datetime.now(timezone.utc).isoformat()
    conn = _connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO choice_preferences (user_id, analysis_id, choice_key, choice_name, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, analysis_id, choice_key, choice_name, created_at),
            )
            conn.execute(
                "UPDATE decisions SET choice_key = ?, choice_name = ? WHERE id = ?",
                (choice_key, choice_name, analysis_id),
            )
    finally:
        conn.close()


def get_preference_hint(user_id: str) -> str:
    if not user_id:
        return ""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT choice_name, COUNT(*) AS c FROM choice_preferences "
            "WHERE user_id = ? GROUP BY choice_name ORDER BY c DESC",
            (user_id,),
        ).fetchall()
    finally:
        conn.close()
    total = sum(r["c"] for r in rows)
    if total <= 0 or not rows[0]["choice_name"]:
        return ""
    top = rows[0]
    pct = round(top["c"] * 100 / total)
    return f"该用户过往 60% 的选择为「{top['choice_name']}」类处置（占其已选方案的 {pct}%），仅影响排序与措辞，不影响风险等级与红线判定。"


def _tokens(text: str) -> list[str]:
    return re.findall(r"[\u4e00-\u9fa5]{2,6}|[A-Za-z0-9]{2,}", text)


def find_similar(job: str, user_id: str, limit: int = 3) -> list[dict]:
    """关键词模糊匹配当前用户已批红的历史记录。"""
    tokens = _tokens(job)[:6]
    seen: set[str] = set()
    results: list[dict] = []

    conn = _connect()
    try:
        for tok in tokens:
            rows = conn.execute(
                "SELECT id, COALESCE(job, question) AS q, ruling_conclusion, ruling_comment "
                "FROM decisions WHERE status = 'ruled' AND user_id = ? AND COALESCE(job, question) LIKE ? "
                "ORDER BY created_at DESC LIMIT ?",
                (user_id, f"%{tok}%", limit),
            ).fetchall()
            for row in rows:
                if row["id"] not in seen:
                    seen.add(row["id"])
                    results.append(
                        {"id": row["id"], "question": row["q"], "conclusion": row["ruling_conclusion"],
                         "comment": row["ruling_comment"]}
                    )
            if len(results) >= limit:
                break
    finally:
        conn.close()

    if not results:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT id, COALESCE(job, question) AS q, ruling_conclusion, ruling_comment "
                "FROM decisions WHERE status = 'ruled' AND user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            results = [
                {"id": row["id"], "question": row["q"], "conclusion": row["ruling_conclusion"],
                 "comment": row["ruling_comment"]}
                for row in rows
            ]
        finally:
            conn.close()

    return results[:limit]
