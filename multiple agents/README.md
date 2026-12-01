# Agent决策辅助平台 · 多Agent决策辅助系统

面向基层公务员与乡镇小微企业的决策辅助平台，用于对抗决策中的经验主义。用户提出问题 → 四个分析师从不同角度独立分析 → 讨论辩论 → 决策汇总为综合建议 → 用户裁决。

## 快速开始

```powershell
# 1. 克隆/进入项目目录
cd "d:\AI biancheng\multiple agents"

# 2. 创建并激活虚拟环境
py -m venv .venv
.venv\Scripts\Activate.ps1

# 3. 安装依赖
pip install --upgrade pip
pip install -r requirements.txt

# 4. 配置环境变量（不配置则进入演示 Mock 模式）
copy .env.example .env
# 编辑 .env，填入 DeepSeek / 通义千问等的 API Key

# 5. 启动服务
python -m uvicorn app.main:app --reload

# 6. 浏览器打开
# http://127.0.0.1:8000
```

## 分 Agent 大模型配置

系统支持四个分析师与决策汇总**各自独立**配置 API Key、Base URL、模型。未单独配置的 Agent 回退到全局默认配置；全部未配置时进入演示模式。

在 `.env` 中按以下形式配置（示例：合规与风险用 DeepSeek，可行与影响用通义千问）：

```env
# 全局兜底
LLM_API_KEY=
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat

# 合规分析师 —— DeepSeek
AGENT_COMPLIANCE_API_KEY=sk-your-deepseek-key
AGENT_COMPLIANCE_BASE_URL=https://api.deepseek.com/v1
AGENT_COMPLIANCE_MODEL=deepseek-chat

# 可行分析师 —— 通义千问
AGENT_FEASIBILITY_API_KEY=sk-your-qwen-key
AGENT_FEASIBILITY_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
AGENT_FEASIBILITY_MODEL=qwen-plus

# 风险分析师 —— DeepSeek
AGENT_RISK_API_KEY=sk-your-deepseek-key
AGENT_RISK_BASE_URL=https://api.deepseek.com/v1
AGENT_RISK_MODEL=deepseek-chat

# 影响分析师 —— 通义千问
AGENT_IMPACT_API_KEY=sk-your-qwen-key
AGENT_IMPACT_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
AGENT_IMPACT_MODEL=qwen-plus

# 决策汇总 —— DeepSeek（汇总与建议）
AGENT_CHIEF_API_KEY=sk-your-deepseek-key
AGENT_CHIEF_BASE_URL=https://api.deepseek.com/v1
AGENT_CHIEF_MODEL=deepseek-chat
```

## 知识库与提示词注入

专业度与回答偏向通过两层机制区分：

### 1. 人设提示词（System Prompt）

在 `app/agents/personas.py` 中，四个分析师分别拥有不同的 `angle` 与 `focus`：

| Agent | 职掌角度 | 专业偏向 |
|---|---|---|
| 林分析师（compliance） | 合规与政策视角 | 政策法规红线、程序合规性、制度依据 |
| 沈分析师（feasibility） | 执行与可行视角 | 人力财力时间资源、落地步骤可操作性 |
| 赵分析师（risk） | 风险与稳定视角 | 潜在风险、次生问题、舆情影响 |
| 顾分析师（impact） | 群众影响视角 | 基层群众/小微企业实际影响、公平性 |

决策汇总（chief）负责汇总共识与分歧，形成综合建议，不替用户决断。

### 2. 知识库文件（知识注入）

在 `knowledge/<agent_key>/` 目录下放置 `.md` 文件，系统会按决策问题关键词检索并注入到该 Agent 的 System Prompt 中：

```
knowledge/
  compliance/    合规与政策依据
  feasibility/   执行可行性依据
  risk/          风险评估依据
  impact/        群众影响依据
  chief/         决策汇总与建议参考
```

示例文件已预置，你可按实际业务领域替换或扩充。每个 Agent 只会检索**自身目录**下的知识，从而保持专业回答的独立性与偏向性。

## 运行模式

- **演示模式（Mock）**：未配置任何 API Key 时自动进入，所有内容由本地模拟生成，不调用外部网络，可直接看效果。
- **实模型模式**：配置 `.env` 中的 API Key 后，四个分析师与决策汇总将分别调用配置的大模型 API，知识库内容会作为上下文注入。

## 接口

| 接口 | 说明 |
|---|---|
| `GET /api/health` | 健康检查，返回各 Agent 模型配置状态 |
| `POST /api/decisions` | 提交决策（问题+背景），返回讨论与综合建议 |
| `GET /api/decisions` | 历史决策列表 |
| `GET /api/decisions/{id}` | 单条决策详情 |
| `POST /api/decisions/{id}/ruling` | 裁决（通过/驳回/修改） |

## 项目结构

```
app/
  config.py          全局与 per-Agent 大模型配置
  llm.py             多客户端 LLM 管理器（按 Agent key 分发）
  graph.py           LangGraph 编排：检索→四Agent并行分析→讨论→汇总→入库
  agents/
    personas.py      四个分析师人设定义
    analyst.py       分析Agent：草拟意见、讨论回应（支持知识库注入）
    chief.py         决策汇总：汇总共识/分歧、生成综合建议 JSON
  knowledge/store.py 文件型知识库（关键词检索 .md）
  memory/store.py    SQLite 决策持久化
  api.py             FastAPI 接口
  main.py            应用入口
frontend/            Web 前端（左侧导航 + 三分页）
knowledge/           各 Agent 知识库 .md 文件
```
