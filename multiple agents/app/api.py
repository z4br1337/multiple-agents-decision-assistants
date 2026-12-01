from fastapi import APIRouter, HTTPException

from .config import settings
from .graph import run_decision
from .memory import store
from .schemas import DecisionCreate, DecisionOut, RulingCreate


router = APIRouter(prefix="/api")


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


@router.post("/decisions", response_model=DecisionOut)
async def create_decision(body: DecisionCreate):
    try:
        state = await run_decision(body.question, body.background, enable_debate=body.enable_debate)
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
def list_decisions():
    rows = store.list_decisions()
    return [_row_to_out(store.get_decision(row["id"])) for row in rows]


@router.get("/decisions/{decision_id}", response_model=DecisionOut)
def get_decision(decision_id: str):
    row = store.get_decision(decision_id)
    if not row:
        raise HTTPException(status_code=404, detail="决策单不存在")
    return _row_to_out(row)


@router.post("/decisions/{decision_id}/ruling", response_model=DecisionOut)
def rule_decision(decision_id: str, body: RulingCreate):
    row = store.get_decision(decision_id)
    if not row:
        raise HTTPException(status_code=404, detail="决策单不存在")
    if row["status"] == "ruled":
        raise HTTPException(status_code=409, detail="此决策已有裁决，无需重复提交")
    store.update_ruling(decision_id, body.conclusion, body.comment)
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
        created_at=row["created_at"],
    )


def json_loads(text: str):
    import json

    return json.loads(text)
