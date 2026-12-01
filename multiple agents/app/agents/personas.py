from dataclasses import dataclass

from typing import Optional


@dataclass(frozen=True)
class Persona:
    """决策平台一位分析师的人设：其职掌角度与重点关切。"""
    key: str
    name: str
    angle: str
    focus: str


DEFAULT_PERSONAS = [
    # 合规：对照制度红线，防止越界
    Persona(
        key="compliance",
        name="林分析师",
        angle="合规与政策视角",
        focus="政策法规红线、程序合规性、上级要求与制度依据，防止越界越规",
    ),
    # 可行：落地需要什么资源，步骤能否走通
    Persona(
        key="feasibility",
        name="沈分析师",
        angle="执行与可行视角",
        focus="人力、财力、时间资源，落地步骤与可操作性，防止空中楼阁",
    ),
    # 风险：最坏打算与次生问题
    Persona(
        key="risk",
        name="赵分析师",
        angle="风险与稳定视角",
        focus="潜在风险、次生问题、安全稳定与舆情影响，防止一失足成千古恨",
    ),
    # 影响：对基层群众或企业员工的实际影响
    Persona(
        key="impact",
        name="顾分析师",
        angle="群众影响视角",
        focus="对基层群众 / 小微企业从业者的实际影响、公平性与获得感",
    ),
]

PERSONA_MAP = {p.key: p for p in DEFAULT_PERSONAS}

# 后续可在此替换为您自定义的四个角度；每个 angle 对应一份独立的系统提示词（System Prompt）。
# 若希望某位分析师调用专属 API（如本地部署模型），可在此处扩展 persona 字段并在 graph.py 中按 key 分发。
