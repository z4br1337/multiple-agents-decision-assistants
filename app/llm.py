import asyncio
import os
from typing import Optional

from .config import settings


# 单次大模型请求的硬超时（秒）。避免某家模型服务端 stall 不返回，
# 拖垮整个多 Agent 生成流程。
LLM_REQUEST_TIMEOUT = float(os.getenv("LLM_REQUEST_TIMEOUT", "30"))


class _LLMClient:
    """单个大模型客户端实例（OpenAI 兼容协议）。"""

    def __init__(self, api_key: str, base_url: str, model: str):
        self.model = model
        self.timeout = LLM_REQUEST_TIMEOUT
        self._client = None
        if api_key.strip():
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    @property
    def available(self) -> bool:
        return self._client is not None

    async def chat(self, system: str, user: str, temperature: float = 0.7) -> str:
        if self._client is None:
            return ""  # 未配置则由各 Agent 自行生成 Mock 内容

        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                response = await asyncio.wait_for(
                    self._client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        temperature=temperature,
                        max_tokens=settings.max_tokens,
                    ),
                    timeout=self.timeout,
                )
                return response.choices[0].message.content or ""
            except Exception as error:
                last_error = error
                await asyncio.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"大模型调用失败: {last_error}")


class LLMManager:
    """按 Agent key 管理多个大模型客户端实例。"""

    def __init__(self):
        self._clients: dict[str, _LLMClient] = {}

    def _get_or_create(self, agent_key: str) -> _LLMClient:
        if agent_key not in self._clients:
            cfg = settings.agent_config(agent_key)
            self._clients[agent_key] = _LLMClient(
                api_key=cfg.api_key,
                base_url=cfg.base_url,
                model=cfg.model,
            )
        return self._clients[agent_key]

    async def chat(
        self,
        agent_key: str,
        system: str,
        user: str,
        temperature: float = 0.7,
    ) -> str:
        client = self._get_or_create(agent_key)
        if not client.available:
            return ""
        return await client.chat(system, user, temperature=temperature)

    def is_configured(self, agent_key: str) -> bool:
        return self._get_or_create(agent_key).available


llm = LLMManager()
