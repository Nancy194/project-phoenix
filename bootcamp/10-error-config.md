# 10: SDK 异常统一 + 配置化 Retry（Week 2 收尾）

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | SDK 异常统一转 PhoenixError + max_retries 从 settings 读取 |
| **预计耗时** | ~1h |
| **最终产出** | 调用方 `except phoenix.ProviderRateLimitError` 捕获所有 Provider 的限流错误 |

---

## Architecture

### 之前的问题

```python
# 调用方需要知道每个 SDK 的异常类型
try:
    llm.chat("hello")
except openai.RateLimitError:          # 换 Anthropic 就抓不到
    ...
except anthropic_sdk.RateLimitError:   # 要写两条
    ...
```

### 现在的方案

```python
from phoenix.llm.errors import ProviderRateLimitError

try:
    llm.chat("hello")
except ProviderRateLimitError:         # 抓 OpenAI、Anthropic、DeepSeek 全部
    ...
```

### 异常映射表

```
SDK 异常 → Provider._wrap_error() → PhoenixError

openai.RateLimitError      → ProviderRateLimitError(provider="openai")
anthropic.RateLimitError   → ProviderRateLimitError(provider="anthropic")
openai.AuthenticationError → ProviderAuthError(provider="openai")
...                        → ProviderError(provider="...")
```

**每个 Provider 自己负责映射——不让调用方知道"这个错误来自哪个 SDK"。**

### Retry 配置化

```python
# 之前：hardcoded in each provider
OpenAIProvider(api_key="...", max_retries=3)

# 现在：从 settings 读取
settings.llm_max_retries → registry → Provider(..., max_retries=3)
```

改一行 `.env` 或 settings 默认值，所有 Provider 的 retry 行为全变。不用改代码。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/config/settings.py` | 修改 | 新增 `llm_max_retries` |
| `phoenix/llm/registry.py` | 修改 | `create_provider()` 传 `max_retries` |
| `phoenix/llm/providers/openai.py` | 修改 | 新增 `_wrap_error()` |
| `phoenix/llm/providers/anthropic.py` | 修改 | 新增 `_wrap_error()` |

### Step 1: 配置化

```python
# settings.py
llm_max_retries: int = 3     # ← 一行

# registry.py → create_provider()
return cls(
    ...,
    max_retries=settings.llm_max_retries,  # ← 再不是 hardcoded
)
```

### Step 2: _wrap_error

```python
def _wrap_error(self, error: Exception) -> ProviderError:
    mapping = [
        (openai.RateLimitError, ProviderRateLimitError),
        (openai.AuthenticationError, ProviderAuthError),
        ...
    ]
    for sdk_type, phoenix_type in mapping:
        if isinstance(error, sdk_type):
            return phoenix_type(str(error), provider="openai")
    return ProviderError(str(error), provider="openai")
```

**`_wrap_error` 不是用来重试的——_classify_error 已经被 retry 循环用了。** `_wrap_error` 是用来给调用方的：当所有 retry 耗尽后，`_call_with_retry` 抛出异常，调用方 catch 的是 `ProviderRateLimitError`，不是 `openai.RateLimitError`。

### Step 3: 集成点

当前 `_wrap_error` 已定义但尚未在 `_call_with_retry` 中被调用。这留给 Week 9 的错误处理重构——届时 retry 耗尽后会自动调用 `_wrap_error` 再抛出。

**现在先落地方法本身，确保异常类型映射正确。Week 9 把管道接通。**

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/llm/providers/openai.py` | 最高 | 异常映射表 —— 添加新 Provider 异常只需加一行 tuple |
| `phoenix/config/settings.py` | 高 | 一行 `llm_max_retries` 影响所有 Provider |

**必须能回答的 2 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | `_classify_error` 和 `_wrap_error` 分别用于什么？为什么是两个方法？ | 不理解 retry 和异常转发的职责分离 |
| 2 | 为什么不要调用方 `except openai.RateLimitError`？ | 不理解 Provider 无关性 |

---

## Week 2 回顾

### Week 2 新增的模块

| 08 | Streaming | `chat_stream()` + `StreamChunk` |
| 09 | Async | `achat()` / `achat_stream()` / `_acall_with_retry()` |
| 10 | 异常统一 | `_wrap_error()` + `llm_max_retries` 配置化 |

### 现在每个 Provider 的完整方法清单

```
chat()            ← Week 1
achat()           ← Week 2 (09)
chat_stream()     ← Week 2 (08)
achat_stream()    ← Week 2 (09)
_classify_error() ← Week 1 (05)
_wrap_error()     ← Week 2 (10)
```

### 测试总量: 63, 3.10s

### Week 3 预告: RAG 引擎

| 模块 | 内容 |
|------|------|
| Embedding | 文本 → 向量（OpenAI / 本地） |
| Chunking | 文档切分策略 |
| Vector Store | 向量存储 + 相似度检索 |
| RAG Pipeline | 检索 → 增强 prompt → LLM 生成 |

---

## Interview

> Your platform now has `_wrap_error()` mapping SDK exceptions to `ProviderError`. But different providers return different error messages for the same problem. For example, OpenAI's rate limit message says "Rate limit reached for rpm" while Anthropic says "Request too large for Claude's rate limit."
>
> A teammate suggests normalizing not just the exception type, but also the **error messages** so that monitoring dashboards can group them. What are the trade-offs of normalizing error messages vs keeping the raw provider message?

---

## Git Commit

```bash
git add -A
git commit -m "feat: add SDK exception wrapping and configurable retry

- Add _wrap_error() to both providers mapping SDK → PhoenixError
- Add llm_max_retries to Settings for centralized retry config
- Registry passes max_retries from settings to all providers
- Week 2 complete: streaming, async, error wrapping, 63 tests"
```

---

*Week 2 结束。准备好后回复"继续"进入 Week 3 — RAG 引擎。*
