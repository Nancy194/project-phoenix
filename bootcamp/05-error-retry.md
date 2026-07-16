# 05: 错误处理与自动重试

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 为 Provider 层加入错误分类 + 指数退避重试，让 API 调用从"坏了就抛异常"升级到"坏了自动重试" |
| **预计耗时** | ~2h（阅读 25min + 实操 95min） |
| **最终产出** | Rate Limit / Timeout 自动重试，Auth 错误立即失败，46 个测试全过 |

---

## Architecture

### 为什么重试逻辑在 BaseProvider 而不是子类

**子类处理的是"翻译问题"——怎么把 Phoenix 格式转成 Provider 格式。**
**基类处理的是"网络问题"——API 调用失败后怎么办。**

```
OpenAIProvider._classify_error()   →  告诉我这个异常能不能重试
        ↓
BaseProvider._call_with_retry()   →  重试逻辑：几次、等多久
```

每个 Provider 只需要告诉基类"哪些异常可以重试"（`_classify_error`），重试循环本身是通用的（等多久、最多几次），放基类。

### 异常分类

```
Exception
    │
    ├── RETRYABLE           ← 自动重试
    │   ├── RateLimitError   "请求太频繁，稍后再试"
    │   ├── APITimeoutError  "服务端响应超时"
    │   └── APIConnectionError "网络断开"
    │
    └── FATAL               ← 立即抛给调用方
        ├── AuthenticationError "API Key 错误"
        └── 其他未知异常
```

**为什么 Auth 错误不重试——** 重试 3 次也不会让错误的 API Key 变对。重试只会浪费时间，并且让你在日志里看到 3 条 "auth failed" 而不是 1 条，干扰排错。

### 指数退避

```
第 1 次尝试 → 失败 → 等 2^0 = 1 秒
第 2 次尝试 → 失败 → 等 2^1 = 2 秒
第 3 次尝试 → 失败 → 抛出异常
```

为什么不等固定时间（每次 1 秒）？**因为 Rate Limit 是累计的。** 如果你以固定间隔猛撞 API，服务器看到的是一个稳定的高压流量。指数退避让压力自然衰减，服务器有时间恢复。

### 依赖关系

```
phoenix/llm/errors.py        ← 新增（统一异常类型）
phoenix/llm/base.py           ← 修改（加 retry 循环）
phoenix/llm/providers/openai.py    ← 修改（分类异常 + 用 _call_with_retry）
phoenix/llm/providers/anthropic.py ← 修改（同上）
```

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/llm/errors.py` | 新增 | 统一异常类型，调用方不用 import 特定 SDK 的异常类 |
| `phoenix/llm/base.py` | 修改 | 加 `_call_with_retry` + `_classify_error` |
| `phoenix/llm/providers/openai.py` | 修改 | chat() 包装 retry，override `_classify_error` |
| `phoenix/llm/providers/anthropic.py` | 修改 | 同上 |
| `tests/test_retry.py` | 新增 | 10 个测试覆盖全部分类逻辑和重试行为 |

### Step 1: 统一错误类型

```python
# phoenix/llm/errors.py
class PhoenixError(Exception):
    """Phoenix 统一异常基类"""

class ProviderError(PhoenixError):
    """通用 Provider 错误"""
    def __init__(self, message, provider="", status_code=0):
        ...

class ProviderRateLimitError(ProviderError):  ...
class ProviderAuthError(ProviderError):       ...
class ProviderTimeoutError(ProviderError):    ...
```

**设计意图：** 调用方写 `except ProviderRateLimitError`，不写 `except openai.RateLimitError`。换 Provider 时不需要改异常处理代码。

### Step 2: BaseProvider 加 retry 循环

```python
def _call_with_retry(self, fn: Callable) -> LLMResponse:
    for attempt in range(self.max_retries):
        try:
            return fn()
        except Exception as exc:
            if self._classify_error(exc) == self.FATAL:
                raise                             # 立即抛，不重试
            if attempt == self.max_retries - 1:
                raise                             # 重试用完
            time.sleep(2 ** attempt)              # 1s, 2s, 4s
```

核心设计：**`fn` 是一个 lambda，把具体 API 调用包起来传给基类。** 基类不知道 fn 里是什么（OpenAI？Anthropic？），它只管"失败 → 判断 → 重试或抛"。

### Step 3: Provider 适配

OpenAI：
```python
def chat(self, request: LLMRequest) -> LLMResponse:
    return self._call_with_retry(lambda: self._do_chat(request))

def _classify_error(self, error):
    if isinstance(error, (openai.RateLimitError, openai.APITimeoutError, ...)):
        return self.RETRYABLE
    return self.FATAL
```

Anthropic 同理，只是 SDK 异常类型换成 `anthropic_sdk.RateLimitError` 等。

**改动量：** 每个 Provider ~10 行，chat() 拆成 chat() + _do_chat()，加一个 `_classify_error`。复杂度为零，但价值巨大——之后所有 `provider.chat()` 调用自动享受重试。

### Step 4: 测试覆盖

```
10 个测试：
├── 5 个验证异常分类正确（RateLimit→RETRYABLE, Auth→FATAL...）
└── 5 个验证重试行为
    ├── 一次成功不重试（call_count == 1）
    ├── 失败后重试成功（call_count == 2, sleep 1 次）
    ├── 重试耗尽抛异常（call_count == 3, 不做无谓重试）
    ├── Fatal 错误不重试（call_count == 1, sleep 0 次）
    └── 指数退避时间正确（1s, 2s）
```

**关键技巧：** `@patch("time.sleep", return_value=None)` 让测试不需要真等 3 秒。把所有 retry 测试的 sleep 替换成 no-op。

### Step 5: 运行验证

```bash
source .venv/bin/activate
pytest tests/ -v
# 46 passed in 2.86s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/llm/base.py` | 最高 | `_call_with_retry` 是重试体系的全部逻辑 |
| `tests/test_retry.py` | 最高 | 10 个测试把重试行为锁定，以后改这个模块有安全网 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 `_classify_error` 在子类 override 而不是在基类写死？ | 不理解每个 SDK 有自己的异常类型 |
| 2 | 为什么 Auth 错误是 FATAL 而不是 RETRYABLE？ | 不理解重试的前提——"重试可能改变结果" |
| 3 | 指数退避为什么是 `2^attempt` 而不是每次等固定时间？ | 不理解 Rate Limit 的累积效应 |

---

## Tech Lead Review

### 优点

- **Retry 在基类，分类在子类。** 把"怎么重试"和"什么需要重试"分开，是模板方法模式的标准应用。加第 10 个 Provider 时只需要 5 行 `_classify_error`。
- **lambda 解耦。** `_call_with_retry(lambda: self._do_chat(request))` 让基类完全不依赖 Provider 的 SDK 类型。基类不知道 OpenAI SDK 长什么样，只知道"我有个会抛异常的函数，我得安全地运行它"。

### 容易踩的坑

1. **重复创建 client。** 现在每次重试都复用同一个 `self._client`。这在连接断开时是正确的（client 会自动重连）。但如果将来要用不同的 API Key 重试（multi-key 轮换），需要重新创建 client。
2. **没有区分同步和异步的 retry。** 当前 `_call_with_retry` 只支持同步。`achat()` 还没加 retry。Week 4 做 async 全面改造时补上。
3. **`time.sleep` 在 FastAPI 里是阻塞的。** 如果 `chat()` 跑在 async event loop 里，`time.sleep` 会阻塞整个线程。Async 版本需要用 `asyncio.sleep`。

### 企业的更佳实践

- **Jitter（抖动）。** 生产环境中，如果 100 个请求同时被 Rate Limited，它们应该在不同时间重试，而不是全部在 `2^0=1s` 时同时来。给 sleep 加一个随机 offset：`sleep(2**attempt + random())`。
- **Retry-After header。** OpenAI 的 Rate Limit 响应里带了 `Retry-After` header。最正确的做法是读这个 header 的值来 sleep，而不是固定用 `2^attempt`。Week 9 生产化时加上。

---

## AI QA

### 测试统计

```
46 passed in 2.86s
├── 9   OpenAI 转换逻辑（Day 2）
├── 16  Anthropic 转换逻辑（Day 2）
├── 7   Registry（Day 2）
└── 10  Retry（今天新增）
```

### 今天新增的覆盖

| 路径 | 覆盖的测试 |
|------|-----------|
| RateLimitError → 分类为 RETRYABLE | test_rate_limit_is_retryable |
| APITimeoutError → 分类为 RETRYABLE | test_timeout_is_retryable |
| APIConnectionError → 分类为 RETRYABLE | test_connection_is_retryable |
| AuthenticationError → 分类为 FATAL | test_auth_is_fatal |
| 未知异常 → 分类为 FATAL | test_generic_error_is_fatal |
| 正常调用不重试 | test_succeeds_on_first_attempt |
| 一次失败后重试成功 | test_retries_on_rate_limit_then_succeeds |
| 重试 3 次全失败 → 抛异常 | test_retries_exhausted_raises_last_error |
| Fatal 错误不重试 | test_fatal_error_skips_retry |
| 退避时间正确 | test_exponential_backoff_timing |

---

## Interview

> Your team is building a multi-tenant SaaS product that calls 3 different LLM providers. Each tenant has its own API key and rate limit quota. One tenant's heavy usage is triggering rate limits for ALL tenants because your retry logic is provider-level, not tenant-level.
>
> How would you redesign the retry mechanism to isolate tenants? And what monitoring metrics would you add to catch this problem before customers notice?

---

## Git Commit

```bash
git add -A
git commit -m "feat: add error classification and retry with exponential backoff

- Add PhoenixError hierarchy for provider-agnostic error handling
- Implement _call_with_retry in BaseProvider with exponential backoff
- Providers override _classify_error to mark SDK exceptions as retryable/fatal
- Retry on RateLimit, Timeout, Connection errors; fail fast on Auth
- 10 retry tests with mocked SDK calls and patched time.sleep"
```

---

*05 结束。06 是 Token 计数 + 成本追踪。*
