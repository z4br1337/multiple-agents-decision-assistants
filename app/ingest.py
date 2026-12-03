"""输入结构化抽取：把 JD / 合同条款 / 企业线索抽成统一字段，分发各智能体，降低重复长文本开销。

只做轻量的模式抽取，不臆造；抽不到的字段留空，由各智能体按“信息缺失”处理。
"""

import re
from typing import Any


def _first(pattern: str, text: str) -> str:
    m = re.search(pattern, text)
    return m.group(0).strip() if m else ""


def extract(job: str, contract: str, company_hint: str, constraints: str) -> dict[str, Any]:
    joined = "\n".join(x for x in (job, contract) if x)

    job_title = _first(r"(岗位|职位|招聘)[:：]?\s*([^\s，。；\n]{2,20})", job)
    if not job_title:
        job_title = _first(r"(管培生|运营|销售|客服|产品经理|开发|工程师|会计|行政|人事|助理|实习)", job)

    salary = _first(r"(\d+(?:\.\d+)?\s*[kK千]?\s*[-~至]\s*\d+(?:\.\d+)?\s*[kK千]?元?(?:/月|每月|·月)?|\d+\s*元?(?:/月|每月))", joined)
    probation = _first(r"试用期\s*\d*\s*个?月?\d*", contract)
    term = _first(r"(合同期|合同期限|劳动期限)[:：]?\s*([0-9一二三四五六七八九十]+\s*年|无固定期限)", contract)
    location = _first(r"(工作地点|办公地点|base)[:：]?\s*([^\s，。；\n]{2,20})", joined)

    company = company_hint.strip()
    if not company:
        company = _first(r"([\u4e00-\u9fa5]{2,20}(?:有限公司|有限责任公司|集团|科技|网络|信息|电子商务))", job)

    # 关键条款命中（供各智能体与规则层参考，不做结论）
    flags = []
    for kw, label in [
        ("外包", "外包"), ("派遣", "派遣"), ("实习", "实习"), ("管培", "管培生"),
        ("竞业", "竞业"), ("违约金", "违约金"), ("押金", "押金"), ("绩效", "绩效"),
        ("加班", "加班"), ("包住", "包住"), ("五险一金", "五险一金"),
    ]:
        if kw in joined:
            flags.append(label)

    return {
        "job_title": job_title,
        "company": company,
        "salary": salary,
        "probation": probation,
        "term": term,
        "location": location,
        "constraints": constraints.strip(),
        "keyword_flags": flags,
        "jd_chars": len(job),
        "contract_chars": len(contract),
    }
