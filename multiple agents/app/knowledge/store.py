"""文件型知识库：从 knowledge/<agent_key>/ 目录读取 .md 文件，支持关键词检索。"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

from ..config import settings


class KnowledgeStore:
    """按 Agent key 组织的本地知识库。

    目录布局：
      knowledge/
        compliance/   *.md - 合规与政策依据
        feasibility/  *.md - 执行可行性依据
        risk/         *.md - 风险评估依据
        impact/       *.md - 群众影响依据
        chief/        *.md - 决策汇总与建议依据
    """

    def __init__(self, knowledge_dir: Optional[str] = None):
        self.root = Path(knowledge_dir or settings.knowledge_dir)
        self._cache: dict[str, list[tuple[str, str]]] = {}  # agent_key -> [(filename, content)]

    def _load_agent(self, agent_key: str) -> list[tuple[str, str]]:
        if agent_key in self._cache:
            return self._cache[agent_key]
        entries: list[tuple[str, str]] = []
        agent_dir = self.root / agent_key
        if agent_dir.is_dir():
            for md_file in sorted(agent_dir.glob("*.md")):
                try:
                    content = md_file.read_text(encoding="utf-8").strip()
                except OSError:
                    continue
                if content:
                    entries.append((md_file.name, content))
        self._cache[agent_key] = entries
        return entries

    def search(self, agent_key: str, query: str, top_k: int = 3) -> str:
        """按关键词检索该 Agent 知识库，返回拼接后的上下文片段。"""
        entries = self._load_agent(agent_key)
        if not entries:
            return ""

        # 简单分词：中文字符单字 + 英文单词
        query_terms = set(re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9]+", query.lower()))
        if not query_terms:
            return ""

        scored = []
        for fname, content in entries:
            content_low = content.lower()
            score = sum(1 for term in query_terms if term in content_low)
            if score > 0:
                scored.append((score, fname, content))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:top_k]

        if not top:
            return ""

        parts = []
        for score, fname, content in top:
            # 取前 800 字作为片段，避免过长
            snippet = content[:800]
            parts.append(f"【{fname}】{snippet}")
        return "\n\n".join(parts)


knowledge = KnowledgeStore()
