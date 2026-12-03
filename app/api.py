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
from .datasvc import lookup
from .graph import run_analysis
from .memory import store
from .schemas import (
    AnalysisCreate,
    AnalysisOut,
    AnswersCreate,
    ChoiceCreate,
    LoginRequest,
    RegisterRequest,
    RulingCreate,
    UserOut,
)


router = APIRouter(prefix="/api")

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_\u4e00-\u9fa5]{3,32}$")


@router.get("/health")
def health():
    agents = {}
    for key in ("job", "comp", "compliance", "stability", "chief"):
        cfg = settings.agent_config(key)
        agents[key] = {"configured": cfg.configured, "model": cfg.model if cfg.configured else None}
    return {
        "mode": "mock" if settings.use_mock else "live",
        "debate_rounds": settings.debate_rounds,
        "stability_web_enabled": settings.stability_web_enabled,
        "web_timeout_sec": settings.web_timeout_sec,
        "web_max_queries": settings.web_max_queries,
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


# ---------- 分析（按用户隔离） ----------
@router.post("/analyses", response_model=AnalysisOut)
async def create_analysis(body: AnalysisCreate, username: str = Depends(current_user)):
    try:
        state = await run_analysis(
            job=body.job,
            contract=body.contract,
            company_hint=body.company_hint,
            constraints=body.constraints,
            enable_debate=body.enable_debate,
            user_id=username,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"分析生成失败：{exc}")
    return AnalysisOut(
        id=state["analysis_id"],
        job=state["job"],
        contract=state.get("contract", ""),
        company_hint=state.get("company_hint", ""),
        constraints=state.get("constraints", ""),
        status="pending",
        verdict=state["verdict"],
        veto_flags=state.get("veto_flags", []),
        risk_levels=state.get("risk_levels", {}),
        questions=state.get("questions", []),
        opinions=state["opinions"],
        debate=state["debate"],
        advice=state["advice"],
        evidence_chain=state.get("evidence_chain", []),
        data_gaps=state.get("data_gaps", []),
        external_facts=state.get("external_facts", {}),
        context_cases=state.get("context_cases", []),
        ruling=None,
        choice_key=None,
        choice_name=None,
        created_at=state["created_at"],
    )


@router.get("/analyses", response_model=list[AnalysisOut])
def list_analyses(username: str = Depends(current_user)):
    rows = store.list_analyses(username)
    return [_row_to_out(store.get_analysis(row["id"])) for row in rows]


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, username: str = Depends(current_user)):
    row = store.get_analysis(analysis_id)
    if not row or row.get("user_id") != username:
        raise HTTPException(status_code=404, detail="分析记录不存在")
    return _row_to_out(row)


@router.post("/analyses/{analysis_id}/ruling", response_model=AnalysisOut)
def rule_analysis(analysis_id: str, body: RulingCreate, username: str = Depends(current_user)):
    row = store.get_analysis(analysis_id)
    if not row or row.get("user_id") != username:
        raise HTTPException(status_code=404, detail="分析记录不存在")
    if row["status"] == "ruled":
        raise HTTPException(status_code=409, detail="此记录已有批红，无需重复提交")
    store.update_ruling(analysis_id, body.conclusion, body.comment)
    return _row_to_out(store.get_analysis(analysis_id))


@router.post("/analyses/{analysis_id}/choice", response_model=AnalysisOut)
def choose_plan(analysis_id: str, body: ChoiceCreate, username: str = Depends(current_user)):
    row = store.get_analysis(analysis_id)
    if not row or row.get("user_id") != username:
        raise HTTPException(status_code=404, detail="分析记录不存在")
    store.save_choice(username, analysis_id, body.choice_key, body.choice_name)
    return _row_to_out(store.get_analysis(analysis_id))


@router.post("/analyses/{analysis_id}/answers", response_model=AnalysisOut)
def save_answers(analysis_id: str, body: AnswersCreate, username: str = Depends(current_user)):
    row = store.get_analysis(analysis_id)
    if not row or row.get("user_id") != username:
        raise HTTPException(status_code=404, detail="分析记录不存在")
    store.save_answers(analysis_id, body.answers)
    return _row_to_out(store.get_analysis(analysis_id))


@router.get("/companies/lookup")
def companies_lookup(company: str = "", username: str = Depends(current_user)):
    return lookup(company)


def _row_to_out(row: dict) -> AnalysisOut:
    transcript = json_loads(row["transcript"])
    ruling = None
    if row["status"] == "ruled":
        ruling = {
            "conclusion": row["ruling_conclusion"],
            "comment": row["ruling_comment"] or "",
            "ruled_at": row["ruled_at"],
        }
    return AnalysisOut(
        id=row["id"],
        job=row.get("job") or row.get("question", ""),
        contract=row.get("contract") or row.get("background", ""),
        company_hint=row.get("company_hint", ""),
        constraints=row.get("constraints", ""),
        status=row["status"],
        verdict=transcript.get("verdict", row.get("verdict") or ""),
        veto_flags=transcript.get("veto_flags", []),
        risk_levels=transcript.get("risk_levels", {}),
        questions=transcript.get("questions", []),
        opinions=transcript.get("opinions", []),
        debate=transcript.get("debate", []),
        advice=transcript.get("advice"),
        evidence_chain=transcript.get("evidence_chain", []),
        data_gaps=transcript.get("data_gaps", []),
        external_facts=transcript.get("external_facts", {}),
        context_cases=transcript.get("context_cases", []),
        ruling=ruling,
        choice_key=row.get("choice_key"),
        choice_name=row.get("choice_name"),
        created_at=row["created_at"],
    )


def json_loads(text: str):
    import json

    return json.loads(text)
