import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AgentLLMConfig:
    api_key: str
    base_url: str
    model: str

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip())


@dataclass(frozen=True)
class Settings:
    # 全局兜底（各 Agent 未单独配置时回退）
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-chat")

    # 各智能体独立配置（KEY: JOB / COMP / COMPLIANCE / STABILITY / CHIEF）
    agent_job: AgentLLMConfig = field(init=False)
    agent_comp: AgentLLMConfig = field(init=False)
    agent_compliance: AgentLLMConfig = field(init=False)
    agent_stability: AgentLLMConfig = field(init=False)
    agent_chief: AgentLLMConfig = field(init=False)

    # 质询轮数；0 表示跳过交叉质询，直接汇总
    debate_rounds: int = int(os.getenv("DEBATE_ROUNDS", "1"))
    # 单模型调用硬超时（秒），超时即降级 Mock 或标注缺失
    llm_timeout_sec: float = float(os.getenv("LLM_TIMEOUT_SEC", "15"))
    max_tokens: int = int(os.getenv("LLM_MAX_TOKENS", "1500"))
    agent_parallel: bool = os.getenv("AGENT_PARALLEL", "true").lower() not in ("0", "false", "no")

    # 组织稳定智能体外部检索（唯一具备联网能力的角色）
    stability_web_enabled: bool = os.getenv("STABILITY_WEB_ENABLED", "true").lower() not in ("0", "false", "no")
    web_timeout_sec: int = int(os.getenv("WEB_TIMEOUT_SEC", "8"))
    web_max_queries: int = int(os.getenv("WEB_MAX_QUERIES", "3"))
    cache_ttl_days: int = int(os.getenv("CACHE_TTL_DAYS", "30"))

    db_path: str = os.getenv("DB_PATH", "data/cabinet.db")
    knowledge_dir: str = os.getenv("KNOWLEDGE_DIR", "knowledge")
    company_cache_dir: str = os.getenv("COMPANY_CACHE_DIR", "data/company_cache")

    def __post_init__(self) -> None:
        defaults = {
            "job": self._fallback(),
            "comp": self._fallback(),
            "compliance": self._fallback(),
            "stability": self._fallback(),
            "chief": self._fallback(),
        }
        mapping = {
            "job": "JOB",
            "comp": "COMP",
            "compliance": "COMPLIANCE",
            "stability": "STABILITY",
            "chief": "CHIEF",
        }
        for key, env_key in mapping.items():
            cfg = defaults[key]
            defaults[key] = AgentLLMConfig(
                api_key=os.getenv(f"AGENT_{env_key}_API_KEY", cfg.api_key),
                base_url=os.getenv(f"AGENT_{env_key}_BASE_URL", cfg.base_url),
                model=os.getenv(f"AGENT_{env_key}_MODEL", cfg.model),
            )

        object.__setattr__(self, "agent_job", defaults["job"])
        object.__setattr__(self, "agent_comp", defaults["comp"])
        object.__setattr__(self, "agent_compliance", defaults["compliance"])
        object.__setattr__(self, "agent_stability", defaults["stability"])
        object.__setattr__(self, "agent_chief", defaults["chief"])

        # 将相对路径绝对化到项目根，避免不同启动目录写入不同数据库文件
        #（导致“注册后下次提示账号不存在”）
        _project_root = Path(__file__).resolve().parents[1]
        for _attr in ("db_path", "knowledge_dir", "company_cache_dir"):
            _val = getattr(self, _attr)
            _p = Path(_val)
            if not _p.is_absolute():
                object.__setattr__(self, _attr, str((_project_root / _p).resolve()))

    def _fallback(self) -> AgentLLMConfig:
        return AgentLLMConfig(
            api_key=self.llm_api_key,
            base_url=self.llm_base_url,
            model=self.llm_model,
        )

    def agent_config(self, agent_key: str) -> AgentLLMConfig:
        return {
            "job": self.agent_job,
            "comp": self.agent_comp,
            "compliance": self.agent_compliance,
            "stability": self.agent_stability,
            "chief": self.agent_chief,
        }[agent_key]

    @property
    def use_mock(self) -> bool:
        return all(
            not cfg.configured
            for cfg in (
                self.agent_job,
                self.agent_comp,
                self.agent_compliance,
                self.agent_stability,
                self.agent_chief,
            )
        )

    @property
    def agent_keys(self) -> list[str]:
        return ["job", "comp", "compliance", "stability"]


settings = Settings()
