import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AgentLLMConfig:
    """Agent 的独立大模型配置。"""
    api_key: str
    base_url: str
    model: str

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip())


@dataclass(frozen=True)
class Settings:
    # 全局默认（兜底）：若某个 Agent 未单独配置，则回退到此处
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-chat")

    # 四个分析师 + 决策汇总独立配置（可选；留空则回退到全局默认）
    agent_compliance: AgentLLMConfig = field(init=False)
    agent_feasibility: AgentLLMConfig = field(init=False)
    agent_risk: AgentLLMConfig = field(init=False)
    agent_impact: AgentLLMConfig = field(init=False)
    agent_chief: AgentLLMConfig = field(init=False)

    debate_rounds: int = int(os.getenv("DEBATE_ROUNDS", "1"))
    max_tokens: int = int(os.getenv("LLM_MAX_TOKENS", "1500"))
    db_path: str = os.getenv("DB_PATH", "data/cabinet.db")
    knowledge_dir: str = os.getenv("KNOWLEDGE_DIR", "knowledge")

    def __post_init__(self) -> None:
        # 使用 object.__setattr__ 因为 dataclass 是 frozen 的
        defaults = {
            "compliance": self._fallback(),
            "feasibility": self._fallback(),
            "risk": self._fallback(),
            "impact": self._fallback(),
            "chief": self._fallback(),
        }
        for key in defaults:
            cfg = defaults[key]
            env_key = key.upper()
            api_key = os.getenv(f"AGENT_{env_key}_API_KEY", cfg.api_key)
            base_url = os.getenv(f"AGENT_{env_key}_BASE_URL", cfg.base_url)
            model = os.getenv(f"AGENT_{env_key}_MODEL", cfg.model)
            defaults[key] = AgentLLMConfig(api_key=api_key, base_url=base_url, model=model)

        object.__setattr__(self, "agent_compliance", defaults["compliance"])
        object.__setattr__(self, "agent_feasibility", defaults["feasibility"])
        object.__setattr__(self, "agent_risk", defaults["risk"])
        object.__setattr__(self, "agent_impact", defaults["impact"])
        object.__setattr__(self, "agent_chief", defaults["chief"])

    def _fallback(self) -> AgentLLMConfig:
        return AgentLLMConfig(
            api_key=self.llm_api_key,
            base_url=self.llm_base_url,
            model=self.llm_model,
        )

    def agent_config(self, agent_key: str) -> AgentLLMConfig:
        """按 agent key 返回对应的 LLM 配置。"""
        return {
            "compliance": self.agent_compliance,
            "feasibility": self.agent_feasibility,
            "risk": self.agent_risk,
            "impact": self.agent_impact,
            "chief": self.agent_chief,
        }[agent_key]

    @property
    def use_mock(self) -> bool:
        """所有 Agent 均未配置 API Key 时进入演示模式（Mock）。"""
        return all(
            not cfg.configured
            for cfg in (
                self.agent_compliance,
                self.agent_feasibility,
                self.agent_risk,
                self.agent_impact,
                self.agent_chief,
            )
        )


settings = Settings()
