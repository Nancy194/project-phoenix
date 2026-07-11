# Week 1 Day 1 Part 2: Base Provider 抽象类 + OpenAI Provider

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 定义 Provider 抽象接口，实现第一个具体 Provider（OpenAI） |
| **预计耗时** | ~2h（阅读 30min + 实操 90min） |
| **最终产出** | 可以用 `OpenAIProvider().chat()` 调用 GPT，输出统一的 `LLMResponse` |

---

## Architecture

### 为什么需要抽象类

你现在只有 OpenAI 一个 Provider。直觉上你会这样写：

```python
# ❌ 脚本思维
def call_openai(prompt: str) -> str:
    client = OpenAI(api_key="...")
    return client.chat.completions.create(...).choices[0].message.content
```

那 Week 3 加 Anthropic 怎么办？Week 4 加 Ollama 怎么办？

```
call_openai()   ← 返回 dict
call_anthropic()  ← 返回 Anthropic 自己的对象
call_ollama()     ← 返回 httpx.Response
```

三个函数，三种返回类型。调用方要写三个分支。这不是平台，这是三坨代码。

**抽象类的价值：**

```
                 BaseProvider
                 ├── chat()    ← 统一的入口
                 ├── achat()   ← 统一的异步入口
                 └── _resolve_model()  ← 共享的逻辑（放在基类）
                     │
            ┌────────┼────────┐
            │        │        │
        OpenAI   Anthropic  Ollama
```

调用方只需要知道 `BaseProvider`：

```python
def do_something(provider: BaseProvider):
    response = provider.chat(LLMRequest(messages=[...]))
    # response 永远是 LLMResponse，不管背后是哪个 Provider
```

### 归一化发生了什么

Part 1 定义的 `LLMRequest` 和 `LLMResponse` 是**内部通用货币**。Provider 的职责就是做两次转换：

```
LLMRequest (Phoenix 格式)
    │
    ▼ _build_request()
OpenAI kwargs (dict)
    │
    ▼ _client.chat.completions.create()
OpenAI ChatCompletion (raw object)
    │
    ▼ _build_response()
LLMResponse (Phoenix 格式)
```

**为什么要拆成 `_build_request` 和 `_build_response` 两个方法：**

- 每个方法只做一件事，测试时能独立验证
- 换 Anthropic 时，只改这两个方法，`chat()` 不用动
- 将来想做 A/B 测试（同一个 Request 发到两个 Provider 对比），直接复用

### 依赖关系

```
phoenix/config/settings.py     ← Part 1
phoenix/llm/types.py           ← Part 1
phoenix/llm/base.py           ← Part 2 (新增，依赖 types)
phoenix/llm/providers/openai.py  ← Part 2 (新增，依赖 base + types)
```

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/llm/base.py` | 新增 | Provider 抽象接口——所有 Provider 的契约 |
| `phoenix/llm/providers/openai.py` | 新增 | 第一个具体实现——证明抽象是对的 |
| `phoenix/llm/__init__.py` | 修改 | 暴露 `BaseProvider` 和 `OpenAIProvider` 为公开 API |
 
### Step 1: 理解 BaseProvider（核心文件）

```python
class BaseProvider(ABC):
    def __init__(self, api_key: str, base_url: str, default_model: str):
        self.api_key = api_key
        self.base_url = base_url
        self.default_model = default_model

    @abstractmethod
    def chat(self, request: LLMRequest) -> LLMResponse:
        """同步调用"""

    @abstractmethod
    async def achat(self, request: LLMRequest) -> LLMResponse:
        """异步调用"""

    def _resolve_model(self, request: LLMRequest) -> str:
        return request.model or self.default_model
```

**设计决策：**

1. **`@abstractmethod` 强制子类必须实现 `chat` 和 `achat`。** 如果有人写了个 Provider 忘记写 `chat`，IDE 会标红，Python 运行时会直接报 `TypeError: Can't instantiate abstract class`。主动防呆。

2. **`_resolve_model` 放在基类而不是子类。** 因为它的逻辑对所有 Provider 一样："请求里指定了就优先用，没指定用默认值"。属于共享逻辑，不该在 3 个 Provider 里各写一遍。

3. **为什么同时要 `chat` 和 `achat`。** 同步适合脚本和测试；异步适合 Web 服务（FastAPI endpoint 里不能阻塞事件循环）。`httpx` 底层两套都支持，成本很低，但对调用方价值很大。

### Step 2: 理解 OpenAIProvider（核心文件）

整个类只有 4 个方法：

```
chat()             → 对外：同步调用
achat()            → 对外：异步调用
_build_request()   → 对内：Phoenix → OpenAI 格式
_build_response()  → 对内：OpenAI 格式 → Phoenix
```

**`_build_request` — 向下归一化：**

把 `LLMRequest` 转成 OpenAI SDK 能接受的 `**kwargs`：

```python
def _build_request(self, request: LLMRequest) -> dict[str, Any]:
    kwargs = {
        "model": self._resolve_model(request),       # None → 默认 model
        "messages": self._convert_messages(request.messages),
        "temperature": request.temperature,
        "max_tokens": request.max_tokens,
    }
    if request.tools:                                # 只在有 tools 时才传
        kwargs["tools"] = [...]
    if request.stop:
        kwargs["stop"] = request.stop
    return kwargs
```

**`_convert_messages` 里有一个关键细节：**

```python
"arguments": json.dumps(tc.arguments, ensure_ascii=False)
```

`ToolCall.arguments` 是 `dict`（Python dict），OpenAI API 要求它是 JSON 字符串。`ensure_ascii=False` 保证中文字符不会被转成 `\uXXXX`。

**`_build_response` — 向上归一化：**

```python
content=msg.content or "",    # Tool call 时 content 可能是 None
finish_reason=choice.finish_reason,  # "stop" / "tool_calls" / "length"
```

**两个客户端：**

```python
self._client = OpenAI(...)              # 同步
self._async_client = AsyncOpenAI(...)   # 异步
```

因为 OpenAI SDK 的同步和异步是两个不同的 client 类。初始化时两个都创建，chat/achat 各用各的。不需要每次调用都 new 一个新 client。

### Step 3: 手动验证

先配一个真实的 API Key：

```bash
cp .env.example .env
# 编辑 .env，把 OPENAI_API_KEY=sk-xxx 改成你的真实 key
```

然后运行：

```python
source .venv/bin/activate
python -c "
from phoenix.llm import OpenAIProvider
from phoenix.llm.types import Message, LLMRequest

provider = OpenAIProvider(api_key='your-key-here')

request = LLMRequest(
    messages=[Message(role='user', content='用一句话介绍深圳')],
    temperature=0.3,
)

response = provider.chat(request)
print('Model:', response.model)
print('Content:', response.content)
print('Tokens:', response.usage.total_tokens if response.usage else 'N/A')
print('Finish:', response.finish_reason)
"
```

如果没有 API Key，可以先验证类型系统（不需要网络）：

```python
# 不调 API，只验证转换逻辑
from phoenix.llm import OpenAIProvider
from phoenix.llm.types import Message, LLMRequest

provider = OpenAIProvider(api_key='fake', default_model='gpt-4o')

# 验证 model 解析
req = LLMRequest(messages=[Message(role='user', content='hi')])
print('Resolved model:', provider._resolve_model(req))  # gpt-4o

# 验证 model 覆盖
req2 = LLMRequest(messages=[Message(role='user', content='hi')], model='gpt-3.5-turbo')
print('Resolved model:', provider._resolve_model(req2))  # gpt-3.5-turbo

# 验证 request 构建
kwargs = provider._build_request(req)
print('API kwargs:', {k: v for k, v in kwargs.items() if k != 'messages'})

print('=== 验证通过 ===')
```

---

## 今日核心文件

**必须掌握的 2 个文件：**

| 文件 | 权重 |
|------|------|
| `phoenix/llm/base.py` | 最高 — 这是整个平台的开发合同 |
| `phoenix/llm/providers/openai.py` | 最高 — 第一个实现模板，Week 2 加 Anthropic 就是照着它写 |

**必须能回答的 4 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | `BaseProvider` 为什么用 `@abstractmethod` 而不是在基类里写个 `raise NotImplementedError`？ | 不理解 ABC 的防呆机制 |
| 2 | `_resolve_model` 为什么放基类而不是 OpenAIProvider 里？ | 不理解 DRY 在接口层的意义 |
| 3 | `_build_response` 里 `content=msg.content or ""` 为什么加 `or ""`？ | 不理解 Tool Call 场景 |
| 4 | 如果要加 Azure OpenAI（base_url 不同但 API 兼容），需不需要新建一个 Provider 类？ | 不理解 Provider 粒度的设计 |

---

## Tech Lead Review

### 优点

- **抽象粒度正确。** `BaseProvider` 只有 2 个抽象方法 + 1 个共享方法。没有过度抽象。见过太多人把 Provider 基类写成 15 个方法的 Interface——一半子类用不上。
- **归一化方向明确。** `_build_request`（向下）和 `_build_response`（向上）职责分明。每加一个新 Provider，只改这两个方向。
- **`or ""` 处理了 Tool Call 的 null content。** 小细节，但没处理的话会导致 `LLMResponse(content=None)` —— pydantic 直接报 ValidationError。

### 容易踩的坑

1. **`base_url` 结尾的 `/v1`。** OpenAI 的 `base_url` 是 `https://api.openai.com/v1`，但 Azure OpenAI 是 `https://xxx.openai.azure.com`（没有 /v1）。如果 Azure 也想用 `OpenAIProvider`，base_url 要带完整路径。**这是故意留的灵活性。**

2. **`json.dumps` / `json.loads` 的性能。** 每次 `_build_response` 都 `json.loads`，在高并发场景下有开销。Week 11 做性能优化时会加入缓存。当前阶段——开发环境单次调用——完全不是问题。

3. **`_async_client` 和 `_client` 共用。** 两个 client 各管各的，没问题。但如果将来要复用连接池，需要在 Provider 初始化时配置 `httpx` 的底层 client。现在阶段不需要考虑。

### 企业的更佳实践

- **Provider Registry 模式。** 现在是用具体的 `OpenAIProvider(api_key="...")`。Week 2 会加一个 `ProviderRegistry`，通过 `"openai"` 字符串获取 Provider 实例。这样配置和代码完全解耦。
- **API Key 轮换。** 生产环境通常有多个 API Key，负载均衡 + 失败切换。这属于 Provider 层之上的 Router 层，Week 10 做。

---

## AI QA

### 单元测试（不需要真实 API Key）

| 测试对象 | 测试什么 | 验证方式 |
|----------|---------|---------|
| `_resolve_model` | `request.model=None` → 返回 default | `assert provider._resolve_model(LLMRequest(messages=[...])) == "gpt-4o"` |
| `_resolve_model` | `request.model="gpt-4-turbo"` → 覆盖默认 | 同上，model 传具体值 |
| `_build_request` | messages 正确转换为 OpenAI dict 格式 | 传入单条 Message，检查 kwargs["messages"] 结构 |
| `_build_request` | tools 为 None 时不传 tools 参数 | `assert "tools" not in kwargs` |
| `_build_request` | tools 不为 None 时正确包装 function | 检查 `kwargs["tools"][0]["type"] == "function"` |
| `_build_response` | content 为 None → 返回 `""` | Mock OpenAI response 的 `message.content = None` |
| `_build_response` | usage 存在时正确映射 | Mock OpenAI response 带 usage 对象，检查字段映射 |
| `_convert_messages` | 中文 tool arguments 不转义 | `"北京"` 不出现在 JSON 里为 `北京` |

### 集成测试（需要 API Key，可跳过，Week 4 统一做）

### 边界测试

- [ ] `LLMRequest(messages=[])` — 空消息列表 → OpenAI 会返回 400，Provider 层不应该自己过滤
- [ ] `LLMRequest(model=None)` — 必须正常 fallback 到 `default_model`
- [ ] `LLMResponse(content="")` — 无文字回复（Tool Call 场景）→ 其他层使用时不能假设 content 非空
- [ ] `tool_calls` 里的 `arguments` 包含特殊字符：引号、反斜杠、Unicode emoji

---

## Interview

> You have a production service using `LLM.provider("openai")` with GPT-4o. The team decides to add Anthropic Claude as a fallback — if the OpenAI call fails, the system should automatically retry with Claude.
>
> How would you design this fallback mechanism? Where does it live — inside BaseProvider, as a wrapper/decorator, or as a separate service?
>
> Bonus: The fallback provider uses a different model name format (e.g., `gpt-4o` vs `claude-sonnet-4-6`). How does your design handle the model name mismatch?

---

## Git Commit

```bash
git add -A
git commit -m "feat: add BaseProvider abstraction and OpenAI provider

- Add BaseProvider ABC with chat/achat interface and shared model resolution
- Implement OpenAIProvider with full request/response normalization
- Normalize Message, ToolCall, Usage between Phoenix and OpenAI formats
- Export BaseProvider and OpenAIProvider from phoenix.llm

This establishes the provider contract: every new provider only needs to
implement _build_request and _build_response."
```

---

*Part 2 结束。Day 1 完成。下次从 Week 1 Day 2 Part 1 开始（Anthropic Provider + Provider Registry）。*

---

### 本期勘误

`Role(str, Enum)` 在 Python 3.12 里 `str(Role.USER)` 仍返回 `"Role.USER"` 而非 `"user"`。这是 Enum 元类 `__str__` 覆盖导致的。

**修复：** `from enum import StrEnum`（Python 3.11+ 原生支持），`Role(StrEnum)`。

**教训：** `(str, Enum)` 多继承在 `==` 比较上工作正常，但 `str()` 转换不生效——因为 Enum 的 `__str__` 优先于 `str` 的 `__str__`。这就是为什么测试要在提交前跑。
