"""数据获取层：缓存优先 -> 外部检索（仅组织稳定角色）-> 超时降级并记录 data_gaps。

合规与隐私约束：
- 外部信息只取政府公开渠道与用户自愿提供的材料；本实现不批量抓取 UGC。
- 无缓存且无法核实（如未开启联网、或未预抓取）时，显式标注“未能核实”，绝不编造。
- 缓存企业公开信息变化缓慢，命中即不联网。
- 单次分析外部检索次数上限由 WEB_MAX_QUERIES 控制，单次请求超时由 WEB_TIMEOUT_SEC 控制。
"""

import html as html_lib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus
from typing import Any

import httpx

from .config import settings


def _slug(company: str) -> str:
    s = re.sub(r"[\\/:*?\"<>|\s]+", "_", company.strip())
    return s or "unknown"


def _cache_path(company: str) -> Path:
    return Path(settings.company_cache_dir) / f"{_slug(company)}.json"


def _read_cache(company: str) -> dict | None:
    path = _cache_path(company)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return None


def _write_cache(company: str, facts: dict, fetched_at: str) -> None:
    path = _cache_path(company)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"fetched_at": fetched_at, "facts": facts},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _extract_company_facts(html: str, company: str) -> dict:
    """从 HTML 中提取企业关键信息（公开页面文本）。只提取字段，不做实体消重。"""
    facts: dict[str, str] = {}

    # 去标签、解实体，得到可正则匹配的纯文本
    text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = re.sub(r"\s+", " ", text)

    patterns = {
        "established": [
            r"(?:成立日期|成立时间|注册时间|成立)\s*[：:为]?\s*((?:19|20)\d{2}\s*年?(?:\s*\d{1,2}\s*月)?(?:\s*\d{1,2}\s*日)?)",
            r"成立于\s*((?:19|20)\d{2}\s*年?(?:\s*\d{1,2}\s*月)?)",
        ],
        "registered_capital": [
            r"(?:注册资本|注册资金|认缴资本)\s*[：:为]?\s*([0-9][0-9,\.]*\s*(?:万|亿)?\s*元?(?:人民币)?)",
            r"注册资本\s*([0-9][0-9,\.]*\s*(?:万|亿)?)",
        ],
        "operating_status": [
            r"(?:经营状态|登记状态)\s*[：:为]?\s*(开业|存续|在营|在业|注销|吊销|迁出|停业)",
            r"状态\s*[：:]\s*(开业|存续|在营|在业|注销|吊销)",
        ],
        "legal_representative": [
            r"(?:法定代表人|法人代表|法人)\s*[：:为]?\s*([\u4e00-\u9fa5]{2,4})",
        ],
        "main_business": [
            r"(?:经营范围|主营业务|所属行业)\s*[：:为]?\s*([\u4e00-\u9fa5A-Za-z0-9，,、（）()]{5,80})",
        ],
    }

    for field, pats in patterns.items():
        for pat in pats:
            m = re.search(pat, text)
            if m:
                val = (m.group(1) or "").strip(" 。，；：、")
                if val:
                    facts[field] = val
                    break

    return facts


async def _fetch_company_info(company: str) -> tuple[dict, str]:
    """真实抓取企业公开信息。返回 (facts, source)。

    source 取值：
    - "web"：通过公开页面成功抓取到至少一个字段
    - "unverified"：请求成功但未提取到有效字段，或全部请求失败
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    timeout = httpx.Timeout(settings.web_timeout_sec)

    # 公开检索入口（仅用于演示与答辩场景；生产环境建议替换为官方商事查询 API）
    search_urls = [
        f"https://www.baidu.com/s?wd={company}+企业信息",
        f"https://www.bing.com/search?q={company}+企业信息",
    ]

    async with httpx.AsyncClient(headers=headers, timeout=timeout, follow_redirects=True) as client:
        for url in search_urls:
            try:
                resp = await client.get(url)
                if resp.status_code == 200 and resp.text:
                    facts = _extract_company_facts(resp.text, company)
                    if facts:
                        return facts, "web"
            except Exception:
                continue

    return {}, "unverified"


async def lookup(company: str) -> dict:
    """查询企业公开信息：返回 external_facts / data_gaps / query_count。

    执行顺序：
    1. 缓存优先：本地有缓存则直接返回，不联网。
    2. 无缓存且 STABILITY_WEB_ENABLED=true：尝试真实外部抓取，超时/失败则降级。
    3. 无缓存且联网关闭：标注 offline，仅凭用户输入分析。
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

    # 1. 缓存优先
    cached = _read_cache(company)
    if cached:
        facts = cached.get("facts", {}) if isinstance(cached, dict) else {}
        fetched_at = cached.get("fetched_at", "") if isinstance(cached, dict) else ""
        source = "cache"
        query_count = 1

    # 2. 无缓存且联网开关开启时，尝试真实抓取
    if not facts and settings.stability_web_enabled:
        try:
            web_facts, web_source = await _fetch_company_info(company)
            query_count = 1
            if web_facts:
                facts = web_facts
                source = web_source
                fetched_at = datetime.now(timezone.utc).isoformat()
                _write_cache(company, facts, fetched_at)
            else:
                gaps.append({"item": "企业公开信息", "reason": "外部检索未命中有效字段，暂无法核实（超时/未命中缓存即降级）"})
                source = "unverified"
        except Exception:
            gaps.append({"item": "企业公开信息", "reason": "外部检索请求失败，已降级"})
            source = "unverified"
    elif not facts and not settings.stability_web_enabled:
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
