from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# ---------- 输入 ----------


class AnalysisCreate(BaseModel):
    job: str = Field(min_length=1, max_length=8000)
    contract: str = Field(default="", max_length=8000)
    company_hint: str = Field(default="", max_length=500)
    constraints: str = Field(default="", max_length=2000)
    enable_debate: Optional[bool] = None


class RulingCreate(BaseModel):
    conclusion: Literal["accept", "hold", "decline"]
    comment: str = ""


class ChoiceCreate(BaseModel):
    choice_key: str
    choice_name: str = ""


class AnswersCreate(BaseModel):
    answers: List[str] = []


# ---------- 输出 ----------


class VetoFlag(BaseModel):
    agent_key: str
    level: str  # redline / high / notice
    issue: str
    basis: str


class RiskLevels(BaseModel):
    redline: List[str] = []
    high: List[str] = []
    notice: List[str] = []
    unknown: List[str] = []


class Question(BaseModel):
    order: int
    ask_to: str  # HR / 老板 / 法务 / 用工主体
    question: str
    why: str
    bad_answer_signal: str


class OpinionOut(BaseModel):
    agent_key: str
    agent_name: str
    angle: str
    content: str
    confidence: str = "medium"
    veto: bool = False


class DebateTurn(BaseModel):
    round: int
    agent_key: str
    agent_name: str
    against: str = ""
    issue: str = ""
    content: str
    revised: bool = False


class ConflictOut(BaseModel):
    issue: str
    positions: str


class PlanOut(BaseModel):
    key: str  # accept / conditional / decline
    name: str
    condition: str = ""
    summary: str
    recommendation: str
    action_plan: List[str] = []
    risks: List[str] = []
    consensus: List[str] = []
    conflicts: List[ConflictOut] = []


class AdviceOut(BaseModel):
    summary: str
    consensus: List[str] = []
    conflicts: List[ConflictOut] = []
    conditional_advice: str = ""
    action_plan: List[str] = []
    risks: List[str] = []
    plans: List[PlanOut] = []


class EvidenceItem(BaseModel):
    conclusion: str
    agent_key: str
    evidence: str
    evidence_type: Literal["fact", "inference", "missing"] = "fact"
    rule_ref: Optional[str] = None
    confidence: str = "medium"


class DataGap(BaseModel):
    item: str
    reason: str


class ExternalFacts(BaseModel):
    source: str = "offline"  # cache / offline / unverified
    fetched_at: str = ""
    facts: Dict[str, Any] = {}


class ContextCase(BaseModel):
    id: str
    question: str
    conclusion: str
    comment: str = ""


class RulingOut(BaseModel):
    conclusion: str
    comment: str = ""
    ruled_at: str


class AnalysisOut(BaseModel):
    id: str
    job: str
    contract: str = ""
    company_hint: str = ""
    constraints: str = ""
    status: str  # pending | ruled
    verdict: str  # recommend / conditional / not_recommend
    veto_flags: List[VetoFlag] = []
    risk_levels: RiskLevels = RiskLevels()
    questions: List[Question] = []
    opinions: List[OpinionOut] = []
    debate: List[DebateTurn] = []
    advice: Optional[AdviceOut] = None
    evidence_chain: List[EvidenceItem] = []
    data_gaps: List[DataGap] = []
    external_facts: ExternalFacts = ExternalFacts()
    context_cases: List[ContextCase] = []
    ruling: Optional[RulingOut] = None
    choice_key: Optional[str] = None
    choice_name: Optional[str] = None
    created_at: str


# ---------- 认证（兼容 auth 接口） ----------


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    username: str


# 兼容旧字段别名，供前端/历史接口复用
def alias_map(d: dict) -> dict:
    return {
        "question": d.get("job", ""),
        "background": d.get("contract", ""),
        "chosen_plan": d.get("choice_key"),
        "chosen_plan_name": d.get("choice_name"),
    }

