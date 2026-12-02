"""轻量账号与会话：PBKDF2 密码哈希 + 服务端会话 + Cookie 鉴权依赖。"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from .memory import store

SESSION_COOKIE = "zxh_sid"
SESSION_TTL_DAYS = 30
_PBKDF2_ROUNDS = 120_000
COOKIE_SECURE = False  # 站内自托管，http/https 均可下发；如需强制 https 可设 True


def hash_password(password: str) -> tuple[str, str]:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ROUNDS)
    return digest.hex(), salt


def verify_password(password: str, pw_hash: str, salt: str) -> bool:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ROUNDS)
    return hmac.compare_digest(digest.hex(), pw_hash)


def start_session(username: str) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).isoformat()
    store.create_session(token, username, expires_at)
    return token


def set_session_cookie(response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(key=SESSION_COOKIE, path="/")


def current_user(request: Request) -> str:
    """FastAPI 依赖：从 Cookie 解析当前登录用户名，未登录抛 401。"""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    session = store.get_session(token)
    if not session:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return session["username"]


def optional_user(request: Request) -> str | None:
    """可选依赖：已登录返回用户名，否则 None（不抛错）。"""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    session = store.get_session(token)
    return session["username"] if session else None
