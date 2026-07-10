# Week 1 Day 1 Part 1: Project Phoenix 启动 & 核心架构

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | Project Phoenix 项目骨架搭建、核心配置模块、LLM 抽象层类型定义 |
| **预计耗时** | ~2h（阅读架构 30min + 实操 90min） |
| **最终产出** | 可运行的 Python 项目骨架，Settings 配置系统，LLM 标准化类型定义 |

---

## Architecture

### 项目定位

Project Phoenix 不是"一个调用 OpenAI API 的脚本"。

它是**企业级 AI 工程平台**。

这两者的区别：

| | Script | Platform |
|---|---|---|
| Provider | 硬编码 OpenAI | 可插拔 Multi-Provider |
| 配置 | os.getenv() 散落各处 | 集中式 Settings 对象 |
| 类型 | dict 传来传去 | Pydantic Model 强类型 |
| 测试 | 手动 curl | pytest + CI |
| 部署 | python main.py | Docker + GitHub Actions |

国际化企业的 AI Engineer 面试中，面试官寻找的是**平台思维**，不是**脚本思维**。

### 为什么选择分层架构

```
┌─────────────────────────┐
│       apps/             │  ← 应用层（code review, test gen）
├─────────────────────────┤
│   agent/    eval/       │  ← 能力层
├─────────────────────────┤
│        rag/             │  ← 数据层
├─────────────────────────┤
│        llm/             │  ← Provider 抽象层（今天开始）
├─────────────────────────┤
│       config/           │  ← 基础设施层
└─────────────────────────┘
```

**为什么这样拆：**

1. **llm/ 独立于 apps/** — Provider 可以单独升级、单独测试、单独发布。换 Provider 不影响业务代码。
2. **config/ 在最底层** — 所有上层模块依赖配置，配置不依赖任何模块。依赖方向单向向下。
3. **types.py 在 llm/ 内部** — 类型定义与接口绑定，不单独抽成 `common/` 包。避免过度抽象——只有真正跨层共享的类型才值得抽出来。

**企业更常见的做法：**
- 初期把所有类型放一个 `types.py` 里 → 后期拆不动
- 初期过度拆分（每个 Model 一个文件）→ 文件海
- **我们的选择：types 和接口放在一起，共享类型放在使用方最近的 `__init__.py`**

### 今天涉及的依赖关系

```
config/settings.py  ← pydantic-settings (唯一外部依赖)
       ↑
llm/types.py        ← pydantic (唯一外部依赖)
       ↑
llm/base.py         ← Part 2 实现
```

`config/settings.py` 是唯一读取环境变量的入口。项目任何地方都不直接调 `os.getenv()`。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `pyproject.toml` | 新增 | 项目元数据、依赖声明、工具配置 |
| `.gitignore` | 新增 | 防止 .env / .venv 等进入版本控制 |
| `.env.example` | 新增 | 团队协作时告知需要哪些环境变量 |
| `phoenix/__init__.py` | 新增 | Python package 标识 |
| `phoenix/config/__init__.py` | 新增 | 暴露 Settings 作为公开 API |
| `phoenix/config/settings.py` | 新增 | 核心配置——整个平台的唯一配置入口 |
| `phoenix/llm/__init__.py` | 新增 | LLM 模块入口 |
| `phoenix/llm/types.py` | 新增 | LLM 标准化类型——Provider 层的契约 |
| `phoenix/llm/providers/__init__.py` | 新增 | Provider 实现目录 |

### Step 1: 虚拟环境 & 安装依赖

```bash
cd /Users/nancy/Documents/project/project-phoenix
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Step 2: pyproject.toml

```toml
[build-system]
requires = ["setuptools>=75", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "phoenix"
version = "0.1.0"
description = "Enterprise AI Engineering Platform"
requires-python = ">=3.12"
dependencies = [
    "pydantic>=2.0",
    "pydantic-settings>=2.0",
    "httpx>=0.27",
    "openai>=1.0",
    "anthropic>=0.30",
    "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.24",
    "pytest-cov>=5.0",
    "ruff>=0.5",
    "mypy>=1.10",
]
```

**选型解释：**

| 库 | 为什么选它 | 替代方案 |
|---|---|---|
| `pydantic>=2.0` | 业界标准数据类型验证，FastAPI 同款。v2 用 Rust 重写核心，快 5-50x | dataclasses（太弱）、attrs（没有 JSON Schema） |
| `pydantic-settings` | 自动从 .env / 环境变量 / AWS Secrets Manager 加载配置 | 手写 os.getenv()（散落各处，无法统一校验） |
| `httpx` | 支持 async/await，OpenAI SDK 底层依赖它 | requests（不支持 async）、aiohttp（API 不如 httpx） |
| `ruff` | Rust 写的 linter+formatter，比 flake8 快 10-100x | flake8+isort+black（三个工具的配置合并成一个） |
| `mypy` | Python 静态类型检查的事实标准 | pyright（微软出品，也不错，但 mypy 生态更大） |

### Step 3: config/settings.py

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",            # 忽略未定义的环境变量，而不是报错
    )

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_default_model: str = "gpt-4o"

    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_default_model: str = "claude-sonnet-4-6"

    log_level: str = "INFO"
    default_provider: str = "openai"


settings = Settings()  # 全局单例
```

**设计决策：**

1. **字段用 `""` 作为默认值而非 `None`** — pydantic-settings 对 `str` 类型会自动从环境变量加载。如果用 `None`，你需要手动处理 `Optional[str]`，每个调用方都要 `if api_key is None`。

2. **`extra="ignore"` 而不是 `extra="forbid"`** — 生产环境中可能有 CI/CD 注入的环境变量（如 `GITHUB_SHA`、`DOCKER_HOST`），`forbid` 会导致启动失败。`ignore` 只加载已定义的字段。

3. **模块级 `settings` 单例** — 不是反模式。Settings 是无状态的纯配置数据，天然适合单例。如果在测试中需要覆盖配置，用 `Settings(openai_api_key="test")` 创建新实例即可。

4. **Base URL 可配置** — 你以后接入 Azure OpenAI、本地 Ollama、代理服务时，只需要改环境变量，不用改代码。这是 Multi-Provider 架构的前提。

### Step 4: llm/types.py

```python
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class Role(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class Message(BaseModel):
    role: Role
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list["ToolCall"] | None = None


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any]


class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMResponse(BaseModel):
    content: str
    model: str
    role: Role = Role.ASSISTANT
    finish_reason: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage | None = None


class LLMRequest(BaseModel):
    messages: list[Message]
    model: str | None = None
    temperature: float = 0.7
    max_tokens: int = 4096
    tools: list[ToolDefinition] | None = None
    stop: list[str] | None = None
```

**设计决策：**

1. **为什么以 OpenAI 格式为基准** — OpenAI 的 Chat Completions API 格式已经成为行业事实标准。Anthropic、Together、Groq、DeepSeek 的 SDK 都支持这种格式。这不是"厂商锁定"，而是**用行业共识格式降低转换成本**。

2. **`Role` 用 `str, Enum` 而不是 `Literal`** — Enum 可以迭代、序列化、用作 dict key。`Literal["system", "user"]` 在运行时没有这些能力。

3. **`ToolCall.arguments` 是 `dict[str, Any]` 不是 `str`** — OpenAI SDK 已经帮你 parse 了 JSON。保留 dict 类型，调用方不需要再手动 `json.loads()`。

4. **`field(default_factory=list)` 不用 `= []`** — Pydantic v2 的常见坑。mutable default 会导致多个实例共享同一个 list 引用。

---

## Tech Lead Review

### 优点

- **依赖方向清晰。** config 在最底层，所有人依赖它，它不依赖任何人。这是好的架构的第一步。
- **类型先行。** 在写任何 Provider 实现之前先定义 `LLMRequest` / `LLMResponse` / `Message`。这强迫你思考"Provider 的契约是什么"，而不是"OpenAI SDK 返回什么我就用什么"。
- **pydantic-settings 选型正确。** 很多项目在规模扩大到 3 个 Provider 时才开始后悔用 `os.getenv()`。你从一开始就避免了这个问题。

### 容易踩的坑

1. **`settings` 单例的测试隔离。** 不同测试用例修改 `settings` 的属性会互相影响。解决办法：每个测试创建新的 `Settings()` 实例，不要依赖模块级单例。你会在 Part 5 看到具体做法。

2. **`LLMRequest` 的 `model` 是 `str | None`。** 当 `model=None` 时，Provider 应该 fallback 到自己的默认模型。但谁来负责这个 fallback？BaseProvider 还是具体 Provider？——Part 2 会给出答案。

3. **`Message` 没有区分 `UserMessage` / `AssistantMessage` / `SystemMessage`。** 如果你现在拆成三个子类，代码复杂度会翻倍。当前用一个 `role: Role` 字段区分是最务实的方案。什么时候该拆？当不同类型 Message 有了**不同的字段**时。

### 企业的更佳实践

- **配置加密。** 生产环境的 API key 不会直接写在 .env 里。会用 AWS Secrets Manager / HashiCorp Vault / K8s Secrets。pydantic-settings 支持自定义 `source`，可以无缝切换。
- **GitHub Secret Scanning。** GitHub 会自动扫描 repo 中的 API key pattern（如 `sk-`、`sk-ant-`）。如果误提交了 .env，GitHub 会立刻通知你并自动 revoke key。但更好的是**不提交 .env**——你已经做了。

---

## AI QA

### 单元测试（Part 5 实现，今天先知道要测什么）

| 测试对象 | 测试什么 | 为什么 |
|----------|---------|--------|
| `Settings` | 从环境变量正确加载 | 验证 pydantic-settings 的加载逻辑没有被破坏 |
| `Settings` | 字段默认值 | 确保没有 API key 时不会 crash，而是返回 `""` |
| `Message` | role 枚举校验 | 非法 role（如 `"admin"`）应该抛出 ValidationError |
| `LLMRequest` | messages 为空列表 | 是否接受空消息列表？边界条件 |
| `LLMResponse` | tool_calls 默认空列表 | `response.tool_calls.append(...)` 不应该影响其他实例 |
| `ToolCall` | arguments 为复杂嵌套 dict | 深层嵌套 JSON 是否能正确序列化/反序列化 |

### 当前阶段如何手动验证

```bash
cd /Users/nancy/Documents/project/project-phoenix
source .venv/bin/activate
python -c "
from phoenix.config import settings
from phoenix.llm.types import Message, Role, LLMRequest

# 1. 验证配置加载
print('Default provider:', settings.default_provider)
print('OpenAI model:', settings.openai_default_model)

# 2. 验证类型系统
msg = Message(role=Role.USER, content='hello')
print('Message:', msg.model_dump())

# 3. 验证非法输入会报错
try:
    Message(role='invalid', content='test')
except Exception as e:
    print('Validation works:', type(e).__name__)

# 4. 验证 LLMRequest 结构
req = LLMRequest(messages=[msg], temperature=0.5)
print('Request JSON:', req.model_dump_json(indent=2))
"
```

### 边界测试清单（手动即可）

- [ ] 空 API key（默认 `""`）不导致 import 失败
- [ ] `LLMRequest(messages=[])` 是否被接受
- [ ] `LLMRequest(messages=[msg], model=None)` 的 model_dump 是否正常
- [ ] `ToolCall.arguments` 包含中文字符 → JSON 序列化是否正确

---

## Interview

> You're building a multi-provider LLM platform that needs to support OpenAI, Anthropic, and a self-hosted model via Ollama.
>
> Each provider has different:
> - Authentication methods (Bearer token vs x-api-key)
> - Message formats (OpenAI Chat API vs Anthropic Messages API)
> - Streaming protocols (SSE vs binary frames)
> - Rate limit headers (different header names and units)
>
> Design the provider abstraction layer. What does your base class/interface look like? How do you handle the streaming difference without leaking provider-specific details to the caller?

---

## Git Commit

```bash
git init
git add -A
git commit -m "feat: bootstrap Phoenix AI Platform with config and type system

- Add pyproject.toml with pydantic, httpx, openai, anthropic deps
- Add Settings with pydantic-settings for env-based configuration
- Define canonical LLM types (Message, LLMRequest, LLMResponse, etc.)
- Set up ruff, mypy, pytest tooling configuration

This is the foundation for the multi-provider LLM abstraction layer.
All subsequent provider implementations will normalize into these types."
```

---

*Part 1 结束。确认完成后，回复"继续"进入 Part 2。*
