"""权益风险与红线判定规则（确定性层，与 LLM 联合生成最终结论）。

红线优先：存在 redline/封驳时，verdict 不得为 recommend；汇总层不得以加权平均或共识抵消。
此模块不编造事实，仅对用户已提供材料做关键词/模式识别，其余标注 unknown。
"""

import re
from typing import Optional


def _find(text: str, pattern: str) -> Optional[re.Match]:
    return re.search(pattern, text, re.IGNORECASE)


def _probation_months(text: str) -> Optional[int]:
    m = re.search(r"试用期\s*(\d+)\s*个月?", text)
    if m:
        return int(m.group(1))
    m = re.search(r"试用期\s*半年", text)
    if m:
        return 6
    return None


def classify(job: str, contract: str) -> dict:
    """从 JD/合同条款中识别 redline / high / notice 风险与封驳标志。

    返回：{ redline, high, notice, unknown, veto_flags }
    """
    text = (job + "\n" + contract).strip()
    redline: list[str] = []
    high: list[str] = []
    notice: list[str] = []
    veto_flags: list[dict] = []

    def add(level: str, issue: str, basis: str, agent_key: str = "compliance") -> None:
        if level == "redline":
            redline.append(issue)
            veto_flags.append(
                {
                    "agent_key": agent_key,
                    "level": "redline",
                    "issue": issue,
                    "basis": basis,
                }
            )
        elif level == "high":
            high.append(issue)
            veto_flags.append(
                {
                    "agent_key": agent_key,
                    "level": "high",
                    "issue": issue,
                    "basis": basis,
                }
            )
        else:
            notice.append(issue)

    # ---- 用工形式：外包/派遣伪装 ----
    if "劳务派遣" in text or "劳务外包" in text or "派遣" in text:
        add("high", "用工形式可能为劳务派遣或外包而非直接雇佣", "材料中出现劳务派遣/外包/派遣表述，需确认签约主体", "compliance")
    if re.search(r"实习", text) and re.search(r"转正|月薪|绩效", text):
        add("high", "名为实习实为用工的嫌疑", "材料同时出现实习与薪酬/绩效表述", "compliance")

    # ---- 高危条款 ----
    if re.search(r"空白合同|补签合同", text):
        add("redline", "空白合同或要求补签合同", "材料中出现空白合同/补签表述", "compliance")
    if re.search(r"押金|证件扣押|扣留身份", text):
        add("redline", "要求交纳押金或扣留证件", "材料中出现押金/证件扣押表述", "compliance")
    if re.search(r"竞业限制|竞业禁止", text):
        add("notice", "存在竞业限制条款，须确认范围、期限与补偿", "材料中出现竞业限制表述", "compliance")
    if re.search(r"培训服务期|培训违约金", text):
        add("notice", "存在培训服务期与违约金约定", "材料中出现培训服务期/违约金表述", "compliance")
    if re.search(r"阴阳合同|两份合同", text):
        add("redline", "阴阳合同或存在两份版本不一的合同", "材料中出现阴阳合同/两份合同表述", "compliance")

    # ---- 试用期 ----
    months = _probation_months(contract)
    if months is not None:
        if months > 6:
            add("redline", "试用期超过法定最长六个月", f"材料约定试用期 {months} 个月", "compliance")
        elif months == 6:
            add("high", "试用期为六个月，处于法定上限", f"材料约定试用期 {months} 个月，建议书面缩短", "compliance")

    # ---- 社保基数 ----
    if re.search(r"最低基数|最低缴费基数", contract):
        add("high", "社保可能以最低基数缴纳，造成隐性损失", "材料中出现社保最低基数表述", "compliance")
    if re.search(r"五险一金", contract) and not re.search(r"实际工资|全额", contract):
        notice.append("社保缴纳基数材料未载明，无法确认是否按实际工资缴纳")

    # ---- 歧视性条款 ----
    if re.search(r"性别|已婚|已生育|女性|男性|本科|985|211|海归", text):
        if re.search(r"只|仅|限|不接受|拒绝", text):
            add("high", "可能存在歧视性用工条件（性别/婚育/学历/地域）", "材料出现限制性表述", "compliance")

    # ---- 绩效/奖金模糊 ----
    if re.search(r"公司经营情况|绩效.*酌情|奖金.*酌情", contract):
        add("notice", "绩效与奖金发放条件表述模糊，存在单方兜底", "材料出现经营情况/酌情表述", "compliance")

    # 薪资结构提示
    if "base" in contract.lower() or "基本薪资" in contract or "底薪" in contract:
        notice.append("材料包含 base/底薪表述，建议核对绩效占比与发放条件")

    unknown: list[str] = []
    if not re.search(r"社保|五险一金", contract):
        unknown.append("企业是否按实际工资为基数缴纳社保：材料未载明")
    if not re.search(r"绩效|奖金", contract):
        unknown.append("绩效与奖金的发放条件：材料未载明")

    return {
        "redline": redline,
        "high": high,
        "notice": notice,
        "unknown": unknown,
        "veto_flags": veto_flags,
    }


def compute_verdict(risk_levels: dict, veto_flags: list) -> str:
    """红线优先：有封驳或 redline 时必为 not_recommend；有 high 时 conditional；否则 recommend。"""
    if veto_flags or risk_levels.get("redline"):
        return "not_recommend"
    if risk_levels.get("high"):
        return "conditional"
    return "recommend"


def risk_conditions(risk_levels: dict, veto_flags: list) -> list[str]:
    """为 conditional/not_recommend 生成前置条件（追问后可转为 accept）。"""
    conditions: list[str] = []
    if veto_flags or risk_levels.get("redline"):
        conditions.append("全部红线条目须书面消除或企业给出合理说明，方可重新评估")
    if risk_levels.get("high"):
        conditions.append("高风险条款须书面澄清并修改为合规表述")
    if risk_levels.get("unknown"):
        conditions.append("未能核实的信息项须补充材料后再做最终判断")
    if not conditions:
        conditions.append("各项风险已在可接受范围，可直接入职")
    return conditions
