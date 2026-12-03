"""数据获取层：缓存优先 -> 外部检索（仅组织稳定角色）-> 超时降级并记录 data_gaps。

合规与隐私约束：
- 外部信息只取政府公开渠道与用户自愿提供的材料；本实现不批量抓取 UGC。
- 无缓存且无法核实（如未开启联网、或未预抓取）时，显式标注“未能核实”，绝不编造。
- 缓存企业公开信息变化缓慢，命中即不联网。
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .config import settings


def _slug(company: str) -> str:
    s = re.sub(r"[\\/:*?\"<>|\s]+", "_", company.strip())
    return s or "unknown"


def _cache_path(company: str) -> Path:
    return Path(settings.company_cache_dir) / f"{_slug(company)}.json"


def lookup(company: str) -> dict:
    """查询企业公开信息：返回 external_facts / data_gaps / query_count。

    只读缓存，不进行真实外部抓取（规避数据来源合法性风险）。
    """
    company = (company or "").strip()
    gaps: list[dict] = []
    facts: dict = {}
    source = "unverified"
    fetched_at = ""
    query_count = 0

    if not company:
        gaps.append({"item": "企业外部信息", "reason": "未提供企业线索（公司全称/统一社会信用代码），无法外部核实"})
        return {
            "external_facts": {"source": source, "fetched_at": "", "facts": {}},
            "data_gaps": gaps,
            "query_count": 0,
        }

    path = _cache_path(company)
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            facts = data.get("facts", {}) if isinstance(data, dict) else {}
            fetched_at = data.get("fetched_at", "") if isinstance(data, dict) else ""
            source = "cache"
            query_count = 1
        except (OSError, json.JSONDecodeError):
            gaps.append({"item": "企业外部信息", "reason": "缓存读取失败"})
    else:
        # 无缓存：视联网开关决定标注口径，但不编造事实
        if settings.stability_web_enabled:
            gaps.append({"item": "企业公开信息", "reason": "外部检索未预抓取该企业，暂无法核实（超时/未命中缓存即降级）"})
            source = "unverified"
        else:
            gaps.append({"item": "企业公开信息", "reason": "外部检索已关闭（STABILITY_WEB_ENABLED=false），仅凭用户输入分析"})
            source = "offline"

    # 缓存存在但信息不全的常见缺口
    if source == "cache":
        for key, label in (
            ("established", "成立年限"),
            ("registered_capital", "注册资本"),
            ("social_insurance_count", "参保人数"),
        ):
            if not facts.get(key):
                gaps.append({"item": label, "reason": "缓存中缺失该项"})

    if not fetched_at and source == "cache":
        fetched_at = datetime.now(timezone.utc).isoformat()

    return {
        "external_facts": {"source": source, "fetched_at": fetched_at, "facts": facts},
        "data_gaps": gaps,
        "query_count": query_count,
    }
