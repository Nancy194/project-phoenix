# 09: Async 异步改造

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 为所有 Provider 和 LLM Facade 加入完整的 async 支持 |
| **预计耗时** | ~1.5h |
| **最终产出** | `await llm.achat("hello")` + `async for chunk in llm.achat_stream("hello")` |

---

## Architecture

### 为什么需要 async

```python
# 同步：FastAPI endpoint 里 = 灾难
@app.post("/chat")
def chat():
    response = llm.chat("hello")  # 阻塞整个线程 3 秒
    # 这 3 秒里，其他用户的请求全部排队等着
    return response.content

# 异步：FastAPI endpoint 里 = 正常
@app.post("/chat")
async def chat():
    response = await llm.achat("hello")  # 不阻塞，线程去处理其他请求
    return response.content
```

同步调用在 Web 服务器里阻塞整个线程。一个 LLM 调用 3 秒，10 个并发用户就是 30 秒排队时间。async 让线程在等 API 响应时去干别的事。

### 四个方法的完整矩阵

```
                Sync            Async
Chat          chat()          achat()
Stream     chat_stream()   achat_stream()
```

每个 Provider 现在实现全部 4 个方法。

### 异步 Retry

Sync retry 用 `time.sleep`，Async retry 用 `asyncio.sleep`：

```python
# 同步版
def _call_with_retry(self, fn):
    ...
    time.sleep(2 ** attempt)    # 阻塞线程

# 异步版
async def _acall_with_retry(self, afn):
    ...
    await asyncio.sleep(2 ** attempt)  # 不阻塞
```

**`time.sleep` 阻塞整个线程，`asyncio.sleep` 只暂停当前协程。** 这是 sync 和 async 最本质的区别。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/llm/base.py` | 修改 | 新增 `achat_stream()` 抽象方法 + `_acall_with_retry()` |
| `phoenix/llm/providers/openai.py` | 修改 | `achat()` 走 retry + `achat_stream()` 实现 |
| `phoenix/llm/providers/anthropic.py` | 修改 | 同上 |
| `phoenix/llm/facade.py` | 修改 | 暴露 `achat()` + `achat_stream()` |

### Step 1: BaseProvider 新增两个方法

```python
# 新的抽象方法
@abstractmethod
async def achat_stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
    ...

# 新的共享方法 — retry 的异步版本
async def _acall_with_retry(self, afn: Callable[[], Awaitable[LLMResponse]]) -> LLMResponse:
    for attempt in range(self.max_retries):
        try:
            return await afn()
        except Exception as exc:
            if self._classify_error(exc) == self.FATAL or attempt == self.max_retries - 1:
                raise
            await asyncio.sleep(2 ** attempt)
```

**注意到类型签名的变化：** `afn` 返回 `Awaitable[LLMResponse]` 而不是 `LLMResponse`。async 函数的返回值被包装在一个 `Awaitable` 里——调用 `await afn()` 才能拿到 `LLMResponse`。

### Step 2: Provider 适配（改动量极小）

OpenAI：
```python
# achat() 走 retry —— 从直接调 API 变成走 retry 包装
async def achat(self, request):
    return await self._acall_with_retry(lambda: self._do_achat(request))

# achat_stream() —— 和 chat_stream() 一模一样，只是加了 await/async
async def achat_stream(self, request):
    kwargs = self._build_request(request)
    kwargs["stream"] = True
    stream = await self._async_client.chat.completions.create(**kwargs)
    model = ""
    async for event in stream:    # ← async for
        ...
        yield StreamChunk(...)
```

**三个差异：** `await` 调 API、`async for` 遍历流、`async def` 声明协程。其余逻辑一字不改。

### Step 3: LLM Facade

```python
async def achat(self, prompt):
    request = self._to_request(prompt)
    response = await self._provider.achat(request)
    if response.usage:
        self._tracker.record(response.model, response.usage)
    return response

async def achat_stream(self, prompt):
    request = self._to_request(prompt)
    async for chunk in self._provider.achat_stream(request):
        yield chunk
```

**`async for` = 异步生成器的消费方式。** 等价于 `for chunk in generator`，但每个迭代点都是 await point——协程可以在这些点暂停去干别的。

### 关键设计决策：Stream 不走 Retry

`chat_stream()` 和 `achat_stream()` 都**不通过** `_call_with_retry` / `_acall_with_retry`。原因 08 讲过——流式调用已经输出了一半文字后失败，重试意味着把前面的文字重发一遍，用户体验很差。如需重试，在上层（应用层）处理。

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/llm/base.py` | 最高 | `_acall_with_retry` — 异步 retry 的唯一实现点 |
| `phoenix/llm/facade.py` | 高 | 4 个方法完整矩阵 — 调用方终于有完整选择 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | `time.sleep` 和 `asyncio.sleep` 的区别是什么？ | 不理解 async 跟 sync 的本质 |
| 2 | 为什么 `achat_stream()` 不走 `_acall_with_retry`？ | 不理解流式重试的成本 |
| 3 | `async for` 和普通 `for` 的区别是什么？ | 不理解异步生成器 |

---

## Tech Lead Review

### 优点

- **Retry 同步和异步对称设计。** `_call_with_retry` 和 `_acall_with_retry` 结构完全一致——只有 `time.sleep` → `asyncio.sleep` 一个词不同。维护者不需要读两套逻辑。
- **Provider 的重复代码被最小化。** `achat_stream` 和 `chat_stream` 几乎一样——只有 `await` 和 `async for` 的区别。剩下的逻辑（解析 delta、处理空事件、构建 StreamChunk）完全复用，但没有抽成共享方法——因为 OpenAI 和 Anthropic 的流式结构不同，硬抽反而会耦合。

### 容易踩的坑

1. **协程定义 ≠ 异步生成器。** `async def achat()` 是协程（用 `return`），`async def achat_stream()` 是异步生成器（用 `yield`）。两者都是 async 函数，但前者调一次返回一个值，后者可以迭代多个值。在 BaseProvider 的类型标注里不能混用。
2. **不要在同步代码里调 `await`。** `await llm.achat("hello")` 只能在 `async def` 函数里用。如果从普通同步脚本调用，需要用 `asyncio.run(llm.achat("hello"))`。

---

## Git Commit

```bash
git add -A
git commit -m "feat: add full async support across all providers

- Add achat_stream() abstract method to BaseProvider
- Add _acall_with_retry() with asyncio.sleep for async retry
- Implement achat_stream() on OpenAI and Anthropic providers
- Wire achat() through async retry
- Expose achat() and achat_stream() on LLM facade
- 63 tests passing, all sync+async methods verified"
```

---

*09 结束。10 是 Week 2 收尾——SDK 异常统一转 PhoenixError + 配置化 Retry。*
