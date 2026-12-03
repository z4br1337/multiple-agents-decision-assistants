"""预抓取目标企业公开信息，生成 data/company_cache/<公司>.json。

本实现不进行真实外部抓取，仅为演示与答辩预置缓存结构；
真实上线时请从政府公开渠道抓取并写入本文件格式。
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings


def _slug(company: str) -> str:
    import re
    return re.sub(r"[\\/:*?\"<>|\s]+", "_", company.strip()) or "unknown"


def main(companies: list[str]):
    root = Path(settings.company_cache_dir)
    root.mkdir(parents=True, exist_ok=True)
    for c in companies:
        p = root / f"{_slug(c)}.json"
        if p.exists():
            print(f"已存在，跳过：{p}")
            continue
        doc = {
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "facts": {
                "established": "2020",
                "registered_capital": "5000万人民币",
                "social_insurance_count": None,
                "main_business": "跨境电商",
                "note": "演示用缓存，请替换为真实公开信息",
            },
        }
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入：{p}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["某跨境电商有限公司"])
