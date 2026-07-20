# 07: LLM Facade + 第一个 Demo（Week 1 收尾）

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 封装 `LLM` 门面类，让调用方从 10 行代码变成 2 行，写 5 个可运行 Demo |
| **预计耗时** | ~1.5h |
| **最终产出** | `from phoenix import LLM` → `llm.chat("hello")` → Week 1 毕业 |

---

## Architecture

### 之前的调用链 vs 现在的

```python
# 之前 — 调用方需要知道 4 个概念
from phoenix.llm import create_provider
from phoenix.llm.types import LLMRequest, Message, Role

provider = create_provider("openai")
request = LLMRequest(messages=[Message(role=Role.USER, content="hello")])
response = provider.chat(request)
```

```python
# 现在 — 调用方只需要知道 1 个概念
from phoenix import LLM

llm = LLM("openai")
response = llm.chat("hello")
```

**这就是 Facade 模式的价值——把 4 个模块的复杂度关在门里，给外面一个把手。**

### LLM 类做了什么

```
llm.chat("hello")
    │
    ├── 1. 字符串 → LLMRequest（帮你拼 Message）
    ├── 2. → provider.chat(request)（Retry 自动生效）
    ├── 3. → CostTracker.record()（自动累计成本）
    └── 4. → 返回 LLMResponse
```

调用方不用管 Message 怎么构造、Retry 怎么配置、成本怎么记录。这些 Week 1 辛辛苦苦建的每一层，都藏在 `LLM` 这两个字后面。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/llm/facade.py` | 新增 | LLM 门面类——平台的唯一入口 |
| `phoenix/__init__.py` | 修改 | `from phoenix import LLM` 顶级入口 |
| `phoenix/llm/__init__.py` | 修改 | LLM 加入 llm 子包导出 |
| `examples/demo.py` | 新增 | 5 个可运行 Demo |

### Step 1: LLM Facade

```python
class LLM:
    def __init__(self, provider: str | None = None):
        self._provider = create_provider(provider)  # ← 工厂
        self._tracker = CostTracker()                # ← 成本

    def chat(self, prompt: str | LLMRequest) -> LLMResponse:
        if isinstance(prompt, str):
            request = LLMRequest(messages=[Message(role=Role.USER, content=prompt)])
        else:
            request = prompt
        response = self._provider.chat(request)      # ← Retry 自动生效
        if response.usage:
            self._tracker.record(response.model, response.usage)
        return response
```

**33 行代码。** 这是整个 Week 1 的收口——Provider、Registry、Retry、Cost 全部被这个类吃掉。

### Step 2: 顶级入口

```python
# phoenix/__init__.py
from phoenix.llm.facade import LLM
```

一行，让 `from phoenix import LLM` 工作。这是 Python 包的惯用做法——把最常用的类提到顶级。

### Step 3: 运行 Demo

```bash
source .venv/bin/activate
python examples/demo.py 1    # Simple Chat
python examples/demo.py 2    # Multi-turn
python examples/demo.py 3    # Provider Switch
python examples/demo.py 4    # System Prompt
python examples/demo.py 5    # Cost Summary
python examples/demo.py all  # 全部
```

---

## Week 1 回顾

### 你建的 7 个模块

```
01  config/settings.py     ← 配置系统（pydantic-settings, 三层优先级）
02  llm/types.py           ← 类型契约（LLMRequest, LLMResponse, Message...）
03  llm/base.py            ← Provider 抽象类 + Retry
04  llm/providers/openai.py    ← OpenAI 归一化
05  llm/providers/anthropic.py ← Anthropic 归一化（6 个 API 差异）
06  llm/registry.py        ← Provider 工厂
07  llm/cost.py            ← 成本计算 + CostTracker
    llm/facade.py           ← LLM 门面（今天）
```

### 测试总量：59 个，3.87 秒

### 你理解的核心概念

| 概念 | 一句话 |
|------|--------|
| 归一化 | 不同 Provider 的 API 差异全部关在 `_build_request` + `_build_response` 里 |
| 工厂模式 | `create_provider("openai")` 返回正确 Provider，调用方不知道是哪个类 |
| Retry | `_classify_error` 区分 RETRYABLE/FATAL，指数退避 1s→2s→4s |
| Cost | 定价表硬编码，`calculate_cost` 纯函数，CostTracker 累加 |
| Facade | 一个 LLM 类吃掉所有复杂度，外面只有 `chat()` |

### Week 2 预告

| 模块 | 内容 |
|------|------|
| Streaming | `chat_stream()` 逐 token 返回 |
| Async | `achat()` 全异步改造 |
| Error handling | 将 SDK 异常统一转为 PhoenixError |
| Configurable retry | 从 BaseProvider 移到 settings |

---

## Interview

> You are designing the public API for a new LLM platform SDK. The team is debating two approaches:
>
> **A)** `response = LLM.chat("hello")` — a simple function.
> **B)** `llm = LLM("openai"); response = llm.chat("hello")` — a class instance.
>
> A junior engineer argues that A is simpler and therefore better.
>
> What do you say? What does B enable that A cannot?

---

## Git Commit

```bash
git add -A
git commit -m "feat: add LLM facade and demo suite (Week 1 complete)

- Add LLM class: single entry point wrapping provider, retry, and cost
- Simplify usage to: from phoenix import LLM; llm.chat('hello')
- Add 5 demos: simple, multi-turn, provider switch, system prompt, cost
- Week 1 delivers: multi-provider, retry, cost tracking, 59 tests"
```

---

*Week 1 结束。确认完成后，回复"继续"进入 Week 2。*
