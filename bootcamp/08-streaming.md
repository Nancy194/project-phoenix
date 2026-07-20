# 08: Streaming 支持（Week 2 开始）

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 为两个 Provider 和 LLM Facade 加入流式输出 `chat_stream()` |
| **预计耗时** | ~1.5h |
| **最终产出** | `for chunk in llm.chat_stream("hello"): print(chunk.content)` — 逐字打印 |

---

## Architecture

### Streaming vs 普通 Chat

```
chat():
    request → [等待全部生成] → LLMResponse (一次性)

chat_stream():
    request → chunk1 → chunk2 → chunk3 → ... (逐 token 到达就返回)
```

**Streaming 不是"更快"——它从"第一个 token 出现"到"用户看到"的延迟更短。** 全长生成时间一样，但用户在第 0.2 秒就看到第一个字了，而不是等 2 秒才看到全文。

### StreamChunk 类型

```python
class StreamChunk(BaseModel):
    content: str = ""              # 增量文本（delta），不是累积
    finish_reason: str | None = None  # 最后一个 chunk 才有值
    model: str = ""
    usage: Usage | None = None     # OpenAI 不支持，保留字段
```

**为什么是 delta 不是累积：** 流式 API 返回的就是增量。把它们拼起来是调用方的事，不是 Provider 的事。

### OpenAI vs Anthropic 流式差异

```
OpenAI:
    stream = client.chat.completions.create(stream=True, ...)
    for event in stream:
        content = event.choices[0].delta.content     ← delta 字段
        finish_reason = event.choices[0].finish_reason

Anthropic:
    with client.messages.stream(**kwargs) as stream:
        for event in stream:
            if event.type == "content_block_delta":    ← 事件类型过滤
                content = event.delta.text
            elif event.type == "message_stop":         ← 结束信号
                finish_reason = stream.current_message_snapshot.stop_reason
```

**又一个 Provider 差异——但 Facade 层再次把它关在门里。**

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/llm/types.py` | 修改 | 新增 `StreamChunk` 类型 |
| `phoenix/llm/base.py` | 修改 | 新增 `chat_stream()` 抽象方法 |
| `phoenix/llm/providers/openai.py` | 修改 | OpenAI 流式实现 |
| `phoenix/llm/providers/anthropic.py` | 修改 | Anthropic 流式实现 |
| `phoenix/llm/facade.py` | 修改 | LLM 门面暴露 `chat_stream()` |
| `tests/test_streaming.py` | 新增 | 4 个流式测试 |

### Step 1: StreamChunk 类型

只有一个字段是必须理解的——**`content` 是 delta，不是累积文本：**

```python
# 正确用法 —— 逐块拼接
full = ""
for chunk in llm.chat_stream("hello"):
    full += chunk.content       # 手动累加
    print(chunk.content, end="", flush=True)
```

### Step 2: OpenAI 流式实现

最关键的 3 行：

```python
kwargs["stream"] = True                             # 打开流式开关
stream = self._client.chat.completions.create(**kwargs)  # 返回的是迭代器
for event in stream:
    yield StreamChunk(content=event.choices[0].delta.content or "", ...)
```

**`if not event.choices`** — OpenAI 流式里偶尔会有空 choices 的事件（心跳），直接跳过不报错。

### Step 3: Anthropic 流式实现

Anthropic 的流式接口是 context manager：

```python
with self._client.messages.stream(**kwargs) as stream:
    for event in stream:
        if event.type == "content_block_delta":  # 文本来了
            yield StreamChunk(content=event.delta.text, model=model)
        elif event.type == "message_stop":       # 生成结束
            yield StreamChunk(finish_reason=..., model=model)
```

**区别：Anthropic 的事件有类型标记**——`content_block_delta`（文本增量）、`message_stop`（结束）。需要根据事件类型分别处理。

### Step 4: LLM Facade 一行透传

```python
def chat_stream(self, prompt):
    request = self._to_request(prompt)
    yield from self._provider.chat_stream(request)
```

`yield from` — Python 生成器透传语法。等价于"把 provider 的每个 chunk 直接转发给调用方"。

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/llm/providers/openai.py` | 最高 | `chat_stream` 15 行，理解 delta 模式 |
| `phoenix/llm/providers/anthropic.py` | 最高 | 证明流式归一化——两个 Provider 的流式 API 完全不同，同一套输出 |
| `phoenix/llm/facade.py` | 高 | `yield from` 透传——Facade 对流式毫无感知 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | `StreamChunk.content` 是 delta 还是累积？为什么这样设计？ | 不理解流式协议 |
| 2 | OpenAI 流式里为什么要 `if not event.choices: continue`？ | 没见过流式空事件 |
| 3 | Anthropic 的 `content_block_delta` 和 `message_stop` 两个事件类型分别发生了什么？ | 不理解 Anthropic 流式事件模型 |

---

## Tech Lead Review

### 优点

- **Stream 不加重试。** `chat_stream` 没有通过 `_call_with_retry`。这是正确的——流式调用重试成本太高（重试意味着前面已输出的 chunk 作废），而且流式调用通常发生在实时交互中，用户不会愿意等 retry。
- **Provider 层直接生成 delta。** 不在 Provider 内部累积文本然后一次性返回。保持原始 API 的语义——"我是一个流，不是一个大 string"。

### 容易踩的坑

1. **Anthropic 的 model name 来晚了。** 第一个 `content_block_delta` 事件不一定有 model name。代码里用 `stream.current_message_snapshot.model` 获取，并且只在非空时更新 `model` 变量——防止后续 chunk 的 model 被覆盖成空。
2. **OpenAI 流式不支持 usage 实时返回。** 当前 `StreamChunk.usage` 永远为 None。OpenAI 支持 `stream_options={"include_usage": True}` 但需要显式开启。Week 2 后续加上。
3. **没有异步流。** `achat_stream()` 还没实现。Week 2 异步专题一起做。

---

## AI QA

### 测试覆盖

| 路径 | 测试 |
|------|------|
| 多 chunk 流式正常 | test_yields_chunks |
| 空 choices 事件跳过 | test_empty_choice_skipped |
| stream=True 传入 API | test_stream_flag_set |
| 返回值为 StreamChunk | test_returns_stream_chunk_objects |

63 tests total, 3.22s.

---

## Interview

> You have `chat()` returning `LLMResponse` and `chat_stream()` returning `Iterator[StreamChunk]`. A product manager asks: "Can we just use streaming everywhere and ignore the non-streaming API?"
>
> When would you tell them "yes" and when "no"? Consider: cost, latency, error handling, and the fact that streaming APIs never provide `usage` on the first chunk.

---

## Git Commit

```bash
git add -A
git commit -m "feat: add streaming support with chat_stream()

- Add StreamChunk type for delta-based streaming responses
- Implement chat_stream() in BaseProvider, OpenAI, and Anthropic
- Handle provider-specific stream differences (event types, delta fields)
- Expose chat_stream() through LLM facade via yield from
- 4 streaming tests covering multi-chunk, empty events, and types"
```

---

*08 结束。09 是异步改造 — achat() 全异步 + achat_stream()。*
