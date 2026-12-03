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
    # 合规：对照经营红线与法规，防止违规违法
    Persona(
        key="compliance",
        name="林分析师",
        angle="合规与法务视角",
        focus="工商登记、税务发票、行业准入与许可、合同与劳动用工合规、监管政策与经营红线，防止违规违法经营",
    ),
    # 可行：落地需要什么资源，步骤能否走通
    Persona(
        key="feasibility",
        name="沈分析师",
        angle="经营与可行视角",
        focus="资金、人力、时间与市场资源，落地步骤与可操作性，投入产出比，防止空中楼阁",
    ),
    # 风险：最坏打算与次生问题
    Persona(
        key="risk",
        name="赵分析师",
        angle="经营风险视角",
        focus="市场风险、资金链与现金流断裂、债务与违约、合规处罚、竞争对手与舆情影响，防止一失足成千古恨",
    ),
    # 影响：对企业财务状况的实际影响（原“群众影响”，现改为“公司财政影响”）
    Persona(
        key="impact",
        name="顾分析师",
        angle="公司财政影响视角",
        focus="对企业财务状况的实际影响：成本与收益、现金流、税负、融资与投资回报、盈利可持续性，辨析谁获益、谁负担",
    ),
]

PERSONA_MAP = {p.key: p for p in DEFAULT_PERSONAS}

# 后续可在此替换为您自定义的四个角度；每个 angle 对应一份独立的系统提示词（System Prompt）。
# 若希望某位分析师调用专属 API（如本地部署模型），可在此处扩展 persona 字段并在 graph.py 中按 key 分发。
