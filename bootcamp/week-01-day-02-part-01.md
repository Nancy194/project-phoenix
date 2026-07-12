# Week 1 Day 2 Part 1: Anthropic Provider + Provider Registry

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 加第二个 LLM Provider（Anthropic Claude），理解不同 API 的归一化差异，实现 Provider Registry 工厂模式 |
| **预计耗时** | ~2h（阅读 30min + 实操 90min） |
| **最终产出** | 一行代码切换 Provider：`llm = create_provider("anthropic")` |

---

## Architecture

### 为什么 Anthropic 比 OpenAI 复杂

加 OpenAI 的时候你只写了一件事：**转换**。加 Anthropic 的时候，你会真正理解为什么 BaseProvider 要有 `_build_request` 和 `_build_response`——因为 Anthropic 的 API 结构跟 OpenAI **完全不同**。

**6 个需要处理的结构差异：**

| # | 差异点 | OpenAI | Anthropic | 处理位置 |
|---|--------|--------|-----------|---------|
| 1 | System Prompt | messages 里一条 `role="system"` | 顶层 `system` 参数 | `_extract_system()` |
| 2 | Tool 定义 | `{"type":"function","function":{name,desc,parameters}}` | `{name,description,input_schema}` | `_convert_tools()` |
| 3 | Tool 调用 | 独立的 `tool_calls` 数组 | content 里的 `tool_use` block | `_build_assistant_message()` |
| 4 | Tool 结果 | `role="tool"` + `tool_call_id` | `role="user"` + `tool_result` block | `_convert_single_message()` |
| 5 | Response | `choices[0].message.content` | `content` 是一个 block 列表 | `_build_response()` |
| 6 | Token 字段 | `prompt_tokens` / `completion_tokens` | `input_tokens` / `output_tokens` | `_build_response()` |

**但调用方完全不用关心这些。** `AnthropicProvider.chat(request)` 返回的仍然是 `LLMResponse`——和 `OpenAIProvider.chat(request)` 返回的一模一样。

这就是归一化的价值——把 6 个差异关在 Provider 内部，外部 0 差异。

### Provider Registry 的位置

```
                  create_provider("openai")
                  create_provider("anthropic")
                         │
                    registry.py           ← 新增
                         │
              ┌──────────┼──────────┐
              │                     │
        OpenAIProvider        AnthropicProvider
              │                     │
          BaseProvider          BaseProvider
```

Registry 不是 Provider 层的一部分——它是 Provider 层**之上的工厂层**。它不实现 `chat()`，它只负责**根据名字找到正确的 Provider 类并实例化**。

### 依赖关系

```
registry.py → settings.py (读配置)
registry.py → base.py     (返回类型)
registry.py → openai.py   (具体类)
registry.py → anthropic.py (具体类)
```

**注册表的规则就是"无法调用方主动查配置"——调用方不需要知道哪个 Provider 需要哪个 API Key。**

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/llm/providers/anthropic.py` | 新增 | 第二个 Provider——证明归一化设计正确 |
| `phoenix/llm/registry.py` | 新增 | Provider 工厂——一行代码切换 |
| `phoenix/llm/__init__.py` | 修改 | 暴露 AnthropicProvider + factory 函数 |

### Step 1: 理解 Anthropic 的底层差异

Anthropic SDK 请求结构：

```python
anthropic.Anthropic().messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    system="You are a helpful assistant.",   # ← 不在 messages 里
    messages=[
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi!"},
    ],
)
```

OpenAI SDK 请求结构：

```python
openai.OpenAI().chat.completions.create(
    model="gpt-4o",
    messages=[
        {"role": "system", "content": "You are a helpful assistant."}, # ← 在 messages 里
        {"role": "user", "content": "Hello"},
    ],
)
```

**这就是 `_extract_system()` 存在的意义——** 把 System Message 从 messages 列表里抽出来，塞到 Anthropic 的顶层 `system` 参数里。

### Step 2: 核心转换逻辑（必须掌握）

**最关键的差异——Tool Call 的表示方式：**

OpenAI 把文本和工具调用分开：
```json
{
  "role": "assistant",
  "content": "Let me check the weather.",
  "tool_calls": [{"id": "abc", "function": {"name": "get_weather", "arguments": "..."}}]
}
```

Anthropic 把文本和工具调用混在 content 数组里：
```json
{
  "role": "assistant",
  "content": [
    {"type": "text", "text": "Let me check the weather."},
    {"type": "tool_use", "id": "abc", "name": "get_weather", "input": {"city": "Beijing"}}
  ]
}
```

所以 `_build_assistant_message()` 的工作是把 Phoenix 的**分离式结构**拼成 Anthropic 的**混合式结构**：

```python
if msg.tool_calls:
    blocks = []
    if msg.content:
        blocks.append({"type": "text", "text": msg.content})  # 文本在前
    for tc in msg.tool_calls:
        blocks.append({"type": "tool_use", "id": tc.id, ...})   # 工具调用在后
    return {"role": "assistant", "content": blocks}
```

而 `_build_response()` 做的是**反向操作**——把 Anthropic 的混合 blocks 拆回 Phoenix 的分离式结构：

```python
for block in raw.content:
    if block.type == "text":
        text_parts.append(block.text)
    elif block.type == "tool_use":
        tool_calls.append(ToolCall(id=block.id, name=block.name, arguments=block.input))
```

**这就是归一化——两次方向相反的转换，保证输入和输出永远是同一个类型。**

### Step 3: Provider Registry

```python
def create_provider(name: str | None = None) -> BaseProvider:
    name = name or settings.default_provider        # ← 从配置读默认值
    prefix = _SETTINGS_PREFIX[name]                 # ← "openai" / "anthropic"
    cls = _providers[name]                          # ← 找到对应的类

    return cls(
        api_key=getattr(settings, f"{prefix}_api_key"),       # settings.openai_api_key
        base_url=getattr(settings, f"{prefix}_base_url"),     # settings.openai_base_url
        default_model=getattr(settings, f"{prefix}_default_model"),
    )
```

**设计决策：**

1. **`getattr` 动态读配置，而不是写死 if/elif。** 加第三个 Provider 时，只需要在 `_providers` 和 `_SETTINGS_PREFIX` 里加一行，不需要改 `create_provider` 的逻辑。开闭原则。

2. **Registry 和 Provider 分离。** 每个 Provider 不知道自己叫什么名字（AnthropicProvider 不需要知道自己是 "anthropic"）。名字是 Registry 关心的事——Provider 只关心自己的转换逻辑。

3. **`register_provider()` 开放注册入口。** 第三方可以 `register_provider("deepseek", DeepSeekProvider, "deepseek")`，运行时扩展，不需要改框架代码。

### Step 4: 手动验证

```python
source .venv/bin/activate
python -c "
from phoenix.llm import create_provider, list_providers
from phoenix.llm.types import Message, LLMRequest

# 列出所有已注册的 Provider
print('Available:', list_providers())

# 验证 Anthropic 的转换逻辑（不需要真实 API Key）
from phoenix.llm import AnthropicProvider
from phoenix.llm.types import Role

provider = AnthropicProvider(api_key='fake')

# 1. System message 提取
messages = [
    Message(role=Role.SYSTEM, content='You are helpful.'),
    Message(role=Role.USER, content='Hello'),
]
system, conv = provider._extract_system(messages)
print('System:', repr(system))
print('Conversation:', len(conv), 'message(s)')

# 2. Tool 定义转换 (parameters → input_schema)
from phoenix.llm.types import ToolDefinition
tool = ToolDefinition(name='search', description='Search the web', parameters={'type': 'object'})
converted = provider._convert_tools([tool])
print('Tool input_schema:', 'input_schema' in converted[0])

# 3. 验证空 message 列表不会崩溃
kwargs = provider._build_request(LLMRequest(messages=[]))
print('Empty messages OK:', type(kwargs['messages']) == list)

print('=== 验证通过 ===')
"
```

---

## 今日核心文件

**必须掌握的 2 个文件：**

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/llm/providers/anthropic.py` | 最高 | 理解"归一化"的唯一方式就是看一个完全不同的 Provider 怎么转换 |
| `phoenix/llm/registry.py` | 最高 | 工厂模式——以后 90% 的代码都用 `create_provider()` 而不是 new 一个具体类 |

**必须能回答的 4 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 Anthropic 的 `_convert_messages` 比 OpenAI 多出 `_extract_system`、`_build_assistant_message` 等方法？ | 不理解两个 API 的结构差异 |
| 2 | `_convert_tools` 里 `parameters` → `input_schema` 的改名，为什么不在 `ToolDefinition` 层统一？ | 不理解"通用类型不迁就个别 Provider" |
| 3 | Registry 的 `getattr(settings, f"{prefix}_api_key")` 这种写法在什么时候会炸？ | 不理解 convention over configuration 的风险 |
| 4 | 如果要加 DeepSeek（API 和 OpenAI 完全兼容），代码要改几个文件？ | 不理解 Provider 的复用粒度 |

---

## Tech Lead Review

### 优点

- **Anthropic 的结构复杂度证明了归一化设计的正确性。** 如果当时 BaseProvider 只定义了 `chat()` 一个方法（没有 `_build_request` / `_build_response`），现在 Anthropic 的 6 个差异点会散在 `chat()` 方法里，没法测、没法复用。
- **Registry 的 convention-over-configuration 是务实的。** `{prefix}_api_key` 的命名约定避免了 50 行 if/elif。对规模 3-5 个 Provider 的项目，这是最优解。
- **Service 端 Tool Call 的合并/分解逻辑放在正确的地方。** `_build_assistant_message` 负责合并（文本 + tool_use blocks），`_build_response` 负责分解（blocks → text + tool_calls）。双向对称，容易理解。

### 容易踩的坑

1. **Anthropic 要求 messages 以 user 开头、user/assistant 交替。** 如果你的 messages 列表以 assistant 开头（比如新对话从 assistant 的问候开始），Anthropic API 会报 400。**当前 Phoenix 没有做这个校验——调用方要自己保证消息顺序合法。** 这是故意留的 gap，Week 5 Agent 层会处理。

2. **`getattr` 动态读配置的脆弱性。** 如果 Settings 里字段叫 `anthropic_default_model`，但 Registry 里 prefix 写成了 `"claude"`，`getattr(settings, "claude_default_model")` 会抛 `AttributeError`。**解决办法是 Registry 里用显式的 Settings field 引用而不是 prefix 字符串——但当前规模下 convention 更清爽。** 这是一个设计取舍。

3. **Anthropic 的 `stop_reason` vs OpenAI 的 `finish_reason`。** Anthropic 的值是 `"end_turn"` / `"tool_use"` / `"max_tokens"` / `"stop_sequence"`，和 OpenAI 的 `"stop"` / `"tool_calls"` / `"length"` 不一样。当前方案不做翻译（保留原始值），因为归一化层应该保持信息不丢失。上层如果需要统一，可以在应用层做。

### 企业的更佳实践

- **Provider 测试不应该真调 API。** 这就是为什么 Day 2 Part 2 专门做 Mock 测试——用 mock 让 `_build_request` 和 `_build_response` 的逻辑 100% 可测，不需要真实的 API Key。
- **Registry 支持 lazy loading。** 当前方案 import Registry 时会自动 import 所有 Provider 类（包括你没有 API Key 的）。大型项目中，Registry 用字符串映射 + lazy import，只有真正调用时才加载对应的 Provider 模块。

---

## AI QA

### 单元测试（Part 2 实现，今天知道测什么）

| 测试对象 | 测试什么 | 为什么 |
|----------|---------|--------|
| `_extract_system` | 多条 system message 合并为一行，非 system message 不丢失 | Anthropic 特有逻辑，OpenAI 没有 |
| `_convert_tools` | `parameters` 正确映射到 `input_schema` | 字段名不同，容易漏 |
| `_build_assistant_message` | 纯文本 message → `{"role":"assistant","content":"text"}` | 基础路径 |
| `_build_assistant_message` | 纯 tool_calls message（content 为空）→ content 数组不含 text block | Tool Call 路径 |
| `_build_assistant_message` | 文本 + tool_calls → content 数组含 text block + tool_use block | 混合路径 |
| `_convert_single_message` | `Role.TOOL` → `role="user"` + `tool_result` block | Anthropic 独特的 tool result 格式 |
| `_build_response` | TextBlock → content 正确拼接 | 基础响应 |
| `_build_response` | ToolUseBlock → ToolCall 正确映射（`input` → `arguments`） | Tool 响应 |
| `_build_response` | 混合 blocks（text + tool_use）→ 正确分离 | 复杂响应 |
| `create_provider` | `"openai"` → 返回 OpenAIProvider 实例 | 工厂正确性 |
| `create_provider` | `"unknown"` → ValueError | 非法输入 |
| `create_provider` | `name=None` → 使用 settings.default_provider | 默认值行为 |

---

## Interview

> You're building an internal AI platform at a company that uses 5 different LLM providers. A new team wants to add a 6th provider, but their API uses a fundamentally different paradigm — instead of chat messages, it uses a "task + context" model where you submit a task description and a set of context documents, and get back a result.
>
> Your current `BaseProvider` has `chat(request: LLMRequest) -> LLMResponse`. How would you extend the system to support this new paradigm without breaking the existing 5 providers?
>
> Would you:
> A) Add a new method to BaseProvider
> B) Create a new abstract class for the new paradigm
> C) Map the new paradigm into the existing LLMRequest/LLMResponse model
>
> What are the trade-offs of each approach?

---

## Git Commit

```bash
git add -A
git commit -m "feat: add Anthropic provider and Provider Registry

- Implement AnthropicProvider with full Messages API normalization
- Handle 6 structural differences between OpenAI and Anthropic APIs
- Add ProviderRegistry with create_provider() factory function
- Support runtime provider registration via register_provider()
- Convention-based settings resolution ({prefix}_api_key, etc.)

Now providers can be switched in one line:
  llm = create_provider('anthropic')"
```

---

*Part 1 结束。Part 2 是单元测试专题——Mock OpenAI/Anthropic，覆盖所有转换逻辑。*
