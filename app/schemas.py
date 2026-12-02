from typing import Literal, Optional

from pydantic import BaseModel, Field


class OpinionOut(BaseModel):
    """一个分析师的初议。"""
    agent_key: str
    agent_name: str
    angle: str
    content: str


class DebateTurn(BaseModel):
    """讨论一轮中的一份回应。"""
    round: int
    agent_key: str
    agent_name: str
    content: str


class ConflictOut(BaseModel):
    issue: str
    positions: str


class PlanOut(BaseModel):
    """一套备选方案，偏向不同，内含该方案下的建议、共识与分歧。"""
    key: str
    name: str
    bias: str = ""
    summary: str = ""
    recommendation: str = ""
    action_plan: list[str] = []
    risks: list[str] = []
    consensus: list[str] = []
    conflicts: list[ConflictOut] = []


class AdviceOut(BaseModel):
    """决策汇总的综合建议。"""
    summary: str = ""
    consensus: list[str] = []
    conflicts: list[ConflictOut] = []
    recommendation: str = ""
    action_plan: list[str] = []
    risks: list[str] = []
    plans: list[PlanOut] = []


class RulingOut(BaseModel):
    conclusion: str
    comment: str = ""
    ruled_at: str


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    username: str


class DecisionCreate(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    background: str = Field(default="", max_length=8000)
    enable_debate: Optional[bool] = None


class RulingCreate(BaseModel):
    conclusion: Literal["通过", "驳回", "修改"]
    comment: str = ""


class PreferenceCreate(BaseModel):
    plan_key: str
    plan_name: str = ""


class DecisionOut(BaseModel):
    id: str
    question: str
    background: str = ""
    status: str  # "pending" | "ruled"
    opinions: list[OpinionOut] = []
    debate: list[DebateTurn] = []
    advice: Optional[AdviceOut] = None
    context_cases: list[dict] = []
    ruling: Optional[RulingOut] = None
    chosen_plan: Optional[str] = None
    chosen_plan_name: Optional[str] = None
    created_at: str
