import re

from fastapi import APIRouter, Depends, HTTPException, Response

from .auth import (
    clear_session_cookie,
    current_user,
    hash_password,
    set_session_cookie,
    start_session,
    verify_password,
)
from .config import settings
from .graph import run_decision
from .memory import store
from .schemas import (
    DecisionCreate,
    DecisionOut,
    LoginRequest,
    PreferenceCreate,
    RegisterRequest,
    RulingCreate,
    UserOut,
)


router = APIRouter(prefix="/api")

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_\u4e00-\u9fa5]{3,32}$")


@router.get("/health")
def health():
    agents = {}
    for key in ("compliance", "feasibility", "risk", "impact", "chief"):
        cfg = settings.agent_config(key)
        agents[key] = {
            "configured": cfg.configured,
            "model": cfg.model if cfg.configured else None,
        }
    return {
        "mode": "mock" if settings.use_mock else "live",
        "debate_rounds": settings.debate_rounds,
        "agents": agents,
    }


# ---------- 认证 ----------
@router.post("/auth/register", response_model=UserOut)
def register(body: RegisterRequest, response: Response):
    username = body.username.strip()
    if not _USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="账号需为 3-32 位中英文、数字或下划线")
    if store.get_user(username):
        raise HTTPException(status_code=409, detail="该账号已被注册")
    pw_hash, salt = hash_password(body.password)
    store.create_user(username, pw_hash, salt)
    token = start_session(username)
    set_session_cookie(response, token)
    return UserOut(username=username)


@router.post("/auth/login", response_model=UserOut)
def login(body: LoginRequest, response: Response):
    username = body.username.strip()
    user = store.get_user(username)
    if not user or not verify_password(body.password, user["pw_hash"], user["salt"]):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = start_session(username)
    set_session_cookie(response, token)
    return UserOut(username=username)


@router.post("/auth/logout")
def logout(response: Response):
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/auth/me", response_model=UserOut)
def me(username: str = Depends(current_user)):
    return UserOut(username=username)


# ---------- 决策（按用户隔离） ----------
@router.post("/decisions", response_model=DecisionOut)
async def create_decision(body: DecisionCreate, username: str = Depends(current_user)):
    try:
        state = await run_decision(
            body.question, body.background, enable_debate=body.enable_debate, user_id=username
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"决策辅助失败：{exc}")
    return DecisionOut(
        id=state["decision_id"],
        question=state["question"],
        background=state.get("background", ""),
        status="pending",
        opinions=state["opinions"],
        debate=state["debate"],
        advice=state["advice"],
        context_cases=state.get("context_cases", []),
        ruling=None,
        created_at=state["created_at"],
    )


@router.get("/decisions", response_model=list[DecisionOut])
def list_decisions(username: str = Depends(current_user)):
    rows = store.list_decisions(username)
    return [_row_to_out(store.get_decision(row["id"])) for row in rows]


@router.get("/decisions/{decision_id}", response_model=DecisionOut)
def get_decision(decision_id: str, username: str = Depends(current_user)):
    row = store.get_decision(decision_id)
    if not row or row.get("user_id") != username:
        raise HTTPException(status_code=404, detail="决策单不存在")
    return _row_to_out(row)


@router.post("/decisions/{decision_id}/ruling", response_model=DecisionOut)
def rule_decision(decision_id: str, body: RulingCreate, username: str = Depends(current_user)):
    row = store.get_decision(decision_id)
    if not row or row.get("user_id") != username:
        raise HTTPException(status_code=404, detail="决策单不存在")
    if row["status"] == "ruled":
        raise HTTPException(status_code=409, detail="此决策已有裁决，无需重复提交")
    store.update_ruling(decision_id, body.conclusion, body.comment)
    return _row_to_out(store.get_decision(decision_id))


@router.post("/decisions/{decision_id}/preference", response_model=DecisionOut)
def choose_preference(decision_id: str, body: PreferenceCreate, username: str = Depends(current_user)):
    row = store.get_decision(decision_id)
    if not row or row.get("user_id") != username:
        raise HTTPException(status_code=404, detail="决策单不存在")
    store.save_preference(username, decision_id, body.plan_key, body.plan_name)
    return _row_to_out(store.get_decision(decision_id))


def _row_to_out(row: dict) -> DecisionOut:
    transcript = json_loads(row["transcript"])
    ruling = None
    if row["status"] == "ruled":
        ruling = {
            "conclusion": row["ruling_conclusion"],
            "comment": row["ruling_comment"] or "",
            "ruled_at": row["ruled_at"],
        }
    return DecisionOut(
        id=row["id"],
        question=row["question"],
        background=row["background"] or "",
        status=row["status"],
        opinions=transcript.get("opinions", []),
        debate=transcript.get("debate", []),
        advice=transcript.get("advice"),
        context_cases=transcript.get("context_cases", []),
        ruling=ruling,
        chosen_plan=row.get("chosen_plan_key"),
        chosen_plan_name=row.get("chosen_plan_name"),
        created_at=row["created_at"],
    )


def json_loads(text: str):
    import json

    return json.loads(text)
