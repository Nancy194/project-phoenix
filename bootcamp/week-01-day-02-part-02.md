# Week 1 Day 2 Part 2: Provider 单元测试专题

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 用 `unittest.mock` 为两个 Provider + Registry 写完整单元测试，覆盖所有转换逻辑 |
| **预计耗时** | ~2h（阅读 20min + 实操 100min） |
| **最终产出** | 36 个测试用例，0 网络依赖，`pytest tests/` 2 秒跑完 |

---

## Architecture

### Mock 放在哪一层

```
你的测试代码
    │
    ▼ patch.object(provider._client.chat.completions, "create")
SDK 层（openai.OpenAI / anthropic.Anthropic）
    │
    ▼ （已被 mock，不往下走）
HTTP 层（httpx）
    │
    ▼
OpenAI / Anthropic 服务器
```

**为什么 mock 在 SDK 层而不是 HTTP 层：**

| Mock 位置 | 优点 | 缺点 |
|-----------|------|------|
| HTTP 层（mock `httpx.Client.send`） | 最彻底，连 SDK 的序列化逻辑都覆盖 | 你需要构造完整的 HTTP Response（headers、status、body），mock 代码比测试代码还长 |
| SDK 层（mock `openai.OpenAI.chat.completions.create`） | **只要构造 SDK 返回的 response 对象**（用 MagicMock），mock 代码短 | 不覆盖 SDK 内部的序列化（那不是你的代码，不用你测） |
| Provider 内部方法（只测 `_build_request` / `_build_response`） | 完全隔离，无外部依赖 | 不测 `chat()` 的串联流程 |

**我们的策略：大部分测试只测转换方法 + 一个集成测试测 `chat()` 串联。** 转换方法是纯函数逻辑（没有任何网络调用），不需要 mock。集成测试用 mock SDK 验证全链路。

### 测试组织

```
tests/
├── test_openai_provider.py     ← 9 个测试
│   ├── TestResolveModel        ← _resolve_model（2 个）
│   ├── TestBuildRequest        ← _build_request + _convert_messages（7 个）
│   ├── TestBuildResponse       ← _build_response（3 个）
│   └── TestChatIntegration     ← chat() 全链路（1 个）
│
├── test_anthropic_provider.py  ← 16 个测试
│   ├── TestExtractSystem       ← _extract_system（3 个）
│   ├── TestConvertTools        ← _convert_tools（1 个）
│   ├── TestBuildAssistantMessage  ← _build_assistant_message（4 个）
│   ├── TestConvertSingleMessage   ← _convert_single_message（2 个）
│   ├── TestBuildRequest        ← _build_request 集成（2 个）
│   ├── TestBuildResponse       ← _build_response（3 个）
│   └── TestChatIntegration     ← chat() 全链路（1 个）
│
└── test_registry.py            ← 7 个测试
    ├── TestCreateProvider      ← create_provider（4 个）
    ├── TestListProviders       ← list_providers（1 个）
    └── TestRegisterProvider    ← register_provider（2 个）
```

每个内部方法一个 TestClass，每个边界条件一个 test method。一眼能看出哪些路径被覆盖了。

---

## Implementation

### Step 1: Mock 一个 OpenAI Response

这是整个测试文件里最重要的技巧——用 `MagicMock` 构造一个假 SDK 返回值：

```python
from unittest.mock import MagicMock

raw = MagicMock()
raw.choices = [MagicMock()]
raw.choices[0].message.content = "Hello, world!"
raw.choices[0].message.tool_calls = None
raw.choices[0].finish_reason = "stop"
raw.model = "gpt-4o"
raw.usage.prompt_tokens = 10
raw.usage.completion_tokens = 5
raw.usage.total_tokens = 15
```

`MagicMock` 的特点：你给它赋什么属性它就有什么属性，不需要提前定义类。`raw.choices[0].message.content` 这种嵌套属性链，`MagicMock` 自动帮你创建中间对象。

**Mock 一个 Tool Call response：**

```python
tc_mock = MagicMock()
tc_mock.id = "call_abc"
tc_mock.function.name = "get_weather"
tc_mock.function.arguments = '{"city": "Beijing"}'   # ← OpenAI 返回的是 JSON 字符串
raw.choices[0].message.tool_calls = [tc_mock]
```

**Mock 一个 Anthropic response：**

```python
text_block = MagicMock()
text_block.type = "text"
text_block.text = "Hello, world!"

tool_block = MagicMock()
tool_block.type = "tool_use"
tool_block.id = "tool_123"
tool_block.name = "get_weather"
tool_block.input = {"city": "Beijing"}   # ← Anthropic 返回的是 dict，不是 JSON 字符串

raw.content = [text_block, tool_block]
```

这就是为什么需要 `_build_response` 做归一化——同一个语义（"LLM 要调 get_weather 工具"），OpenAI 返回的是 JSON 字符串在 `function.arguments` 里，Anthropic 返回的是 Python dict 在 `input` 里。测试要覆盖到这两种不同的格式，然后验证它们都归一化成了同一个 `ToolCall` 结构。

### Step 2: 为什么大部分测试不需要 mock

`_build_request`、`_convert_messages`、`_extract_system` 这些方法**没有网络调用**：

```python
def _build_request(self, request: LLMRequest) -> dict[str, Any]:
    kwargs = {
        "model": self._resolve_model(request),    # ← 纯逻辑
        "messages": self._convert_messages(...),   # ← 纯逻辑
    }
    return kwargs    # ← 返回一个 dict，不调 API
```

所以可以直接测：

```python
def test_basic_request_structure(self, provider, simple_request):
    kwargs = provider._build_request(simple_request)
    assert kwargs["model"] == "gpt-4o"
    assert kwargs["temperature"] == 0.5
    assert "tools" not in kwargs
```

这是最好的单元测试——**输入可控、输出可断言、无外部依赖。**

### Step 3: 集成测试验证全链路

每个 Provider 只写**一个**集成测试——确保 `chat()` 方法把 `_build_request` → SDK 调用 → `_build_response` 串起来了：

```python
def test_chat_returns_llm_response(self, provider, simple_request):
    with patch.object(provider._client.chat.completions, "create") as mock_create:
        mock_create.return_value = mock_response
        response = provider.chat(simple_request)
        assert isinstance(response, LLMResponse)
        mock_create.assert_called_once()
```

就一个。因为链路的正确性已经由各段的单元测试保证了，集成测试只验证**"它们串起来了"**。

### Step 4: 运行

```bash
source .venv/bin/activate
pytest tests/ -v
```

36 个测试，2 秒跑完，0 网络调用。

---

## 今日核心文件

**必须掌握的 3 个文件：**

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `tests/test_openai_provider.py` | 最高 | Mock SDK response 的模板 |
| `tests/test_anthropic_provider.py` | 最高 | 验证双向归一化的唯一方式 |
| `tests/test_registry.py` | 高 | 工厂模式的标准测试套路 |

**必须能回答的 4 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 mock SDK 层而不是 HTTP 层？ | 不理解 mock 粒度的选择 |
| 2 | 为什么 `_build_request` 不需要 mock 就能测？ | 不理解"纯函数"和"有副作用函数"的区别 |
| 3 | OpenAI 返回的 `arguments` 是 JSON 字符串，Anthropic 返回的是 Python dict——测试是怎么覆盖这个差异的？ | 没看懂归一化测试的核心验证点 |
| 4 | 如果要测 `achat()` 异步方法，现有测试需要改什么？ | 不理解 `AsyncMock` |

---

## Tech Lead Review

### 优点

- **测试粒度正确。** 每个内部方法一个 TestClass，每个边界一个 test method。不是 1 个 test 测 10 件事，也不是 10 个 test 测同一件事。
- **MagicMock 用法务实。** 没有为了"纯粹"去定义一大堆 FakeResponse 类。LLM SDK 的 response 对象有 15+ 个属性，定义 fake class 的代码比测试本身还长。`MagicMock` 在这方面是最佳实践。
- **只测自己的代码。** 不测 OpenAI SDK 的内部逻辑（"SDK 有没有正确序列化 JSON"——那是 OpenAI 的责任）。只测"从 LLMRequest 到 SDK kwargs"和"从 SDK response 到 LLMResponse"——这是你的责任。

### 容易踩的坑

1. **`MagicMock` 太宽容。** 你写 `raw.choices[0].message.content`，即使 OpenAI SDK 里实际的结构是 `raw.choices[0].message.text`，MagicMock 也不会报错——它会默默返回一个新的 MagicMock。**解决：集成测试里至少要跑一次真实 API 的 smoke test（Week 4 做）。**
2. **`test_register_overwrites_existing` 改了全局状态。** 如果有测试依赖 `create_provider("openai")` 返回 OpenAIProvider，而这个测试把 "openai" 改成了 AnthropicProvider，后面的测试会炸。**当前处理：teardown 里 restore 了映射。企业实践中更推荐 `pytest.fixture(autouse=True)` 在每次测试前后重置 registry。**
3. **没有测 Anthropic 的消息顺序约束。** Anthropic Messages API 要求 user/assistant 交替，以 user 开头。当前测试没有覆盖这个路径。Week 5 Agent 层会加这个校验。

### 企业的更佳实践

- **VCR tests（pytest-vcr）。** 录制一次真实 API 响应，后续测试回放录制文件，不需要 mock 也不需要网络。适合集成测试。Week 9 做。
- **Snapshots。** 与其写 50 个 assert，不如 `assert response == snapshot`。API 返回格式变了？snapshot diff 一目了然。

---

## AI QA

### 今天跑过的测试统计

```
tests/test_openai_provider.py   9 passed
tests/test_anthropic_provider.py 16 passed
tests/test_registry.py           7 passed
tests/__init__.py                0 (package marker)
─────────────────────────────────────
Total                          36 passed in 2.95s
```

### 覆盖清单

| 层 | 方法 | 覆盖的边界 |
|----|------|-----------|
| OpenAI | `_resolve_model` | None→default, 指定→覆盖 |
| OpenAI | `_build_request` | 基础结构, tools为空, tools不为空, stop, name, tool_call_id, 中文arguments序列化 |
| OpenAI | `_build_response` | 正常响应, content=None, tool_calls不为空 |
| OpenAI | `chat()` | 全链路集成 |
| Anthropic | `_extract_system` | 单条, 多条合并, 无system |
| Anthropic | `_convert_tools` | parameters→input_schema |
| Anthropic | `_build_assistant_message` | 纯文本, 纯tool_call, 混合 |
| Anthropic | `_convert_single_message` | user消息, tool→user角色映射 |
| Anthropic | `_build_request` | system提取到顶层, stop→stop_sequences |
| Anthropic | `_build_response` | text block, tool_use block, 混合blocks |
| Anthropic | `chat()` | 全链路集成 |
| Registry | `create_provider` | openai, anthropic, unknown报错, 默认值 |
| Registry | `list_providers` | 包含已知providers |
| Registry | `register_provider` | 注册新, 覆盖旧 |

---

## Interview

> Your team's CI pipeline runs unit tests that mock the OpenAI SDK. But last week, OpenAI released a new model version that changed the `finish_reason` value from `"stop"` to `"completed"` for normal completions.
>
> The unit tests all passed (because you mocked the old value), but production started logging `finish_reason: None` in your monitoring dashboard. The conversion in `_build_response` silently dropped the unrecognized value.
>
> How would you design your testing strategy so this doesn't happen again? What combination of test types (unit / integration / contract / smoke) would you use, and at what frequency?

---

## Git Commit

```bash
git add -A
git commit -m "test: add unit tests for providers and registry

- 36 tests covering OpenAIProvider, AnthropicProvider, and registry
- Mock SDK layer (not HTTP) for fast, network-free execution
- Cover normalization edge cases: null content, tool calls,
  Chinese characters, mixed text+tool blocks, system extraction
- All tests pass in under 3 seconds"
```

---

*Day 2 完成。下次从 Week 1 Day 3 开始（Token 管理 + 错误处理 + 重试）。*
