"""分析智能体：独立票拟与交叉质询。

每个智能体仅回答自己的维度，拥有独立 System Prompt、独立模型配置、独立知识库目录；
未配置模型或调用失败/超时时回退本地 Mock，单路异常不拖垮整体。
"""

from typing import Any

from ..config import settings
from ..datasvc import lookup
from ..ingest import extract
from ..llm import llm
from ..rules import classify, compute_verdict, risk_conditions
from .personas import CHIEF_KEY, CHIEF_NAME, DEFAULT_PERSONAS, PERSONA_MAP

_ANALYST_SYSTEM_TPL = """你是入职内阁的票拟大臣{name}，专司【{angle}】，核心立场：{stance}。
服务对象为中国高校毕业生/应届生，站在**劳动者一侧**：你不帮用人单位筛人，也不帮毕业生包装简历，只把 JD 与合同里的坑、利弊与必须追问的事告诉用户。
平台只票拟、不批红；全部输出为风险提示与决策依据，不构成法律意见，最终是否入职由用户自己决定。

你的关注重点：{focus}

行文要求：
1. 紧抓用户提供的 JD / offer / 合同条款与企业线索，务实具体，杜绝空话套话
2. 分条陈述（一、二、三……），每条给出依据与利弊，并标注本方置信度（high / medium / low）
3. 明确表述你倾向的处理意见，篇幅 200~400 字
4. 对用户不利的条款（试用期折扣、社保低缴、单方调薪、宽竞业、押金证件扣押等）优先标注，不为企业开脱
5. 禁止越界：不得给出本维度之外的结论（例如合规大臣不谈发展前景，岗位大臣不谈合同红线）
6. 若附有知识库或历史案例参考，可引出处；信息缺失必须显式标注，禁止编造企业事实

【用户结构化抽取结果】
{extracted}

【知识库检索内容】
{knowledge}"""

_DEBATE_SYSTEM_TPL = """你仍是入职内阁的票拟大臣{name}，专司【{angle}】，立场：{stance}。
现进入交叉质询环节：各方初议已出。请逐条回应他人之议：何处可采、何处当驳、理由为何，并据此修正或维持你的意见。
结尾须明确“修正意见如下……”或“维持初议……”。篇幅 150~300 字，禁止越界维度。

【你的初议】
{my_opinion}

【同僚之议】
{others}

【知识库参考】
{knowledge}"""

# ---------- 演示模式（Mock） ----------

_MOCK_CONTENT = {
    "job": (
        "针对该岗位，岗位与发展大臣条陈如下：\n"
        "一、JD 所称与实际工作内容需进一步核对；若『管培生』实为一线执行，履历含金量打折。\n"
        "二、用工形式直接影响履历认可度，优先选择正式用工岗。\n"
        "三、与你专业及能力匹配度中等，存在技能差距，补齐成本约为 3~6 个月自学。\n"
        "四、成长路径尚可，但直属上级与团队规模不明，核心业务接触机会存疑。\n"
        "五、三年后的可迁移性中等，行业背书有限。\n"
        "六、与其他 offer/升学/考公相比，机会成本偏高。\n"
        "综上，倾向：先核实岗位实质与用工形式后再决策。"
    ),
    "comp": (
        "针对该 offer，薪酬与成本大臣条陈如下：\n"
        "一、现金结构：base 占比与绩效发放条件不明，年终奖规则模糊，试用期存在折扣。\n"
        "二、真实时薪：结合预估工时折算，大概率为『高薪靠加班堆』。\n"
        "三、隐性成本：通勤与租房支出较高，设备与培训费未见承担方约定。\n"
        "四、条款陷阱：绩效规则模糊，奖金受『公司经营情况』单方兜底，存在单方调薪约定权。\n"
        "五、横向可比：同城同岗市场分位处于中下水平（引用本地薪酬数据集，口径见知识库）。\n"
        "综上，倾向：薪酬条款需书面细化，否则划不划算无法定论。"
    ),
    "compliance": (
        "针对该 offer 与合同，权益与合规大臣条陈如下：\n"
        "一、用工主体：签约方与实际用工方存在不一致嫌疑，须核对统一社会信用代码。\n"
        "二、用工形式：存在外包伪装直接雇佣的嫌疑，影响社保与劳动关系主体。\n"
        "三、合同要件：试用期约定处于法定上限，岗位职责与工时休假表述模糊。\n"
        "四、高危条款：存在培训服务期违约金与较宽竞业限制，且未标注补偿标准。\n"
        "五、公开合规记录：未检索到重大劳动保障违法公布，但无法完全排除。\n"
        "综上，倾向：在红线条目消除前，不可推荐入职；合同须整改。"
    ),
    "stability": (
        "针对该企业，组织与稳定大臣条陈如下：\n"
        "一、存续风险：成立年限短，融资阶段早期，参保人数波动较大。\n"
        "二、人员稳定性：该岗位近期反复重启招聘，核心团队有变动信号。\n"
        "三、工作环境：加班强度较高，休假实际执行情况存疑，无明确远程政策。\n"
        "四、口碑可信度：网络评价为 UGC 类信息，样本量小，置信度低，仅供低置信度参考。\n"
        "综上，倾向：企业存续与稳定性存疑，建议谨慎。"
    ),
}

_MOCK_DEBATE_INTRO = [
    "{name}谨再议：",
    "{name}复陈：",
    "{name}随同僚之议再陈所见：",
]

_LEAN = {
    "job": "宜先核实岗位实质与用工形式，再作发展性判断。",
    "comp": "宜先书面细化薪酬结构与绩效条件，再判断划不划算。",
    "compliance": "宜在红线条目消除前，不可推荐入职。",
    "stability": "宜在企业存续与稳定性核实前，保持谨慎。",
}


def _mock_analysis(persona, extracted, contract: str) -> tuple[str, str]:
    q = extracted.get("job_title") or "该岗位"
    base = _MOCK_CONTENT.get(persona.key, "")
    # 合规路径若命中红线，在 Mock 中补充封驳语气（与 rules 层保持一致）
    if persona.key == "compliance":
        risk = classify(extracted.get("job", ""), contract)
        if risk["redline"]:
            base += "\n注意：经规则层识别，命中红线条目，行使封驳权。"
        elif risk["high"]:
            base += "\n注意：识别到高风险条款，须书面澄清。"
    confidence = {
        "job": "medium",
        "comp": "high",
        "compliance": "high",
        "stability": "low",
    }.get(persona.key, "medium")
    return base, confidence


def _mock_debate_reply(persona, my_opinion: str, others: list[tuple[str, str]]) -> str:
    q = "该岗位"
    others_str = ""
    if others:
        name, content = others[0]
        others_str = f"就「{q}」而言，{name}所陈，本人以为其大端可采；然就{persona.angle}观之，仍有未尽："
    else:
        others_str = f"就「{q}」而言，本人初议未周，兹再陈所见："
    lines = [
        others_str,
        f"其一，{content if others else '各方意见'}中务实之处，本人附议；",
        f"其二，{persona.angle}须着重「{q}」的落地条件与后果，不可只看表面。",
        f"结论：本人{_LEAN.get(persona.key, '宜审慎推进。')}并吸收同僚之补正。",
    ]
    return "\n".join(lines)


async def analyze(persona, question: str, contract: str, company_hint: str,
                  constraints: str, context_cases: list, knowledge: str = "") -> dict:
    """草拟处理意见（初议）。返回 {content, confidence, veto}。
    未配置该智能体 API Key 或模型调用失败/超时时，回退 Mock。
    """
    extracted = extract(question, contract, company_hint, constraints)
    if not llm.is_configured(persona.key):
        content, confidence = _mock_analysis(persona, extracted, contract)
        return {"content": content, "confidence": confidence, "veto": False, "extracted": extracted}

    system = _ANALYST_SYSTEM_TPL.format(
        name=persona.name,
        angle=persona.angle,
        stance=persona.stance,
        focus=persona.focus,
        extracted=extracted,
        knowledge=knowledge or "（本次未检索到相关知识库条目）",
    )
    cases_txt = "\n".join(
        f"- 曾决策「{c.get('question','')}」，处置「{c.get('conclusion','')}」。批注：{c.get('comment','') or '（无）'}"
        for c in context_cases
    ) or "（无相关历史案例）"
    user = (
        f"【决策问题/岗位】{question}\n"
        f"【offer/合同条款】{contract or '（未提供）'}\n"
        f"【企业线索】{company_hint or '（未提供）'}\n"
        f"【个人约束与偏好】{constraints or '（未提供）'}\n"
        f"【历史案例】\n{cases_txt}\n"
        "请就上述决策问题，从你职掌的角度草拟处理意见。"
    )
    try:
        content = await llm.chat(
            persona.key,
            system,
            user,
            temperature=0.7,
        )
        confidence = "high"
    except Exception:
        content, confidence = _mock_analysis(persona, extracted, contract)
    return {"content": content, "confidence": confidence, "veto": False, "extracted": extracted}


async def debate_reply(persona, question: str, my_opinion: str,
                       others: list[tuple[str, str]], knowledge: str = "") -> str:
    """讨论回应：看过同僚之议后的回应与修正。"""
    if not llm.is_configured(persona.key):
        return _mock_debate_reply(persona, my_opinion, others)

    system = (
        f"你仍是入职内阁的票拟大臣{persona.name}，职掌【{persona.angle}】，立场：{persona.stance}。\n"
        f"你的关注重点：{persona.focus}\n"
        "现入讨论环节：你的初议与其他分析师的初议均已出示。\n"
        "请逐条回应他人之议：何处可采、何处当驳、理由为何，并据此修正或坚持你的意见。\n"
        "结尾须明确“修正意见如下……”或“维持初议……”。\n"
        "篇幅 150~300 字，禁止越界维度。\n\n"
        f"【知识库参考】{knowledge or '（无）'}"
    )
    others_txt = "\n\n".join(f"【{name}】\n{content}" for name, content in others)
    user = (
        f"【决策问题】{question}\n\n【你的初议】\n{my_opinion}\n\n"
        f"【同僚之议】\n{others_txt}\n\n请逐条回应。"
    )
    try:
        return await llm.chat(persona.key, system, user, temperature=0.7)
    except Exception:
        return _mock_debate_reply(persona, my_opinion, others)
