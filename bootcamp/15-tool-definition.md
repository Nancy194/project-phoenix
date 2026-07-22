# 15: Tool 定义与执行器

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 实现 Tool 抽象 + ToolExecutor，让 LLM 能调用你定义的函数 |
| **预计耗时** | ~1h |
| **最终产出** | `@tool(...)` 装饰器 + `executor.execute(tool_call)` — 一行注册，一行执行 |

---

## Architecture

### LLM 怎么调用你的函数

```
1. 你告诉 LLM 有哪些工具可用
   request.tools = [get_weather.to_definition(), calculator.to_definition()]
   │
2. LLM 决定是否调用工具
   │
   ├─ 不需要工具 → response.content = "今天深圳天气很好"
   │
   └─ 需要工具 → response.tool_calls = [ToolCall(name="get_weather", arguments={"city": "深圳"})]
                  │
                  ▼
3. 你的代码执行工具，结果返回给 LLM
   result = get_weather(city="深圳")  # → "深圳: 22°C, sunny"
   │
4. LLM 基于工具结果生成最终回答
   "深圳今天 22°C，晴天。适合户外活动。"
```

**LLM 不执行你的函数——它只输出"我想调哪个工具、传什么参数"。你的代码负责执行。**

### 为什么需要 JSON Schema

LLM 需要知道每个参数的类型和含义才能正确传参。你不能说"第一个参数是 city"，你得说：

```json
{
  "type": "object",
  "properties": {
    "city": {"type": "string", "description": "City name"}
  },
  "required": ["city"]
}
```

**JSON Schema 是你和 LLM 之间的 API 契约。** 你写 Schema，LLM 按 Schema 输出 arguments，ToolExecutor 原样传给函数。

### 两个类的关系

```
Tool                          ToolExecutor
─────────────────────────     ─────────────────────
包装一个函数                  管理一组 Tool
提供 to_definition() 给 LLM   根据 ToolCall.name 找到 Tool
可调用（tool(**args)）         执行并返回 str 结果
```

### 为什么 Tool 是可调用的

```python
@tool(name="get_weather", ...)
def get_weather(city: str) -> str:
    return f"{city}: 22°C"

# 两种用法
get_weather(city="Beijing")                    # ① 直接当函数调
executor.execute(ToolCall(name="get_weather",  # ② LLM 驱动
    arguments={"city": "Beijing"}))
```

**装饰器不改变调用方式**——`get_weather(city="Beijing")` 在测试和脚本中照样工作。`Tool.__call__` 代理到原函数，只是一个 pass-through。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/agent/__init__.py` | 新增 | agent 包 |
| `phoenix/agent/tool.py` | 新增 | Tool + @tool + ToolExecutor |
| `tests/test_tool.py` | 新增 | 9 个测试 |

### Step 1: Tool —— 函数 + 元数据

```python
class Tool:
    def __init__(self, name, description, parameters, fn):
        self.name = name
        self.description = description
        self.parameters = parameters  # JSON Schema dict
        self._fn = fn

    def __call__(self, **kwargs):
        return self._fn(**kwargs)

    def to_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )
```

**Tool 同时是三个角色：**
1. 元数据容器（name + description + parameters）→ 给 LLM 看
2. 可调用对象 → 本地测试和直接使用
3. 类型适配器 → `to_definition()` 桥接到 Phoenix 的类型系统

### Step 2: @tool 装饰器

```python
def tool(name, description, parameters):
    def decorator(fn):
        return Tool(name=name, description=description, parameters=parameters, fn=fn)
    return decorator
```

**为什么是三层嵌套：** `@tool(name=..., description=..., parameters=...)` — 带参数的装饰器需要三层。外层接收配置，中层接收函数，内层构造 Tool。如果你只需要 `@tool` 不带参数，两层就够了。但 Tool 必须有 name + description + schema，这些信息不能从函数自动推断。

### Step 3: ToolExecutor —— 注册 + 执行

```python
class ToolExecutor:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def execute(self, tool_call: ToolCall) -> str:
        tool = self._tools[tool_call.name]
        return str(tool(**tool_call.arguments))

    @property
    def definitions(self) -> list[ToolDefinition]:
        return [t.to_definition() for t in self._tools.values()]
```

**注册按 name 索引——同名覆盖。** 这是刻意行为：测试时可以覆盖"发邮件"为 mock 版本，而不用改 Agent 代码。

**execute 返回 str。** 即使原函数返回 `int`（如 calculator 返回 `42`），也转成 `"42"`。LLM API 的 tool result content 是字符串类型，非字符串在传给 OpenAI/Anthropic 时会崩。

### Step 4: 验证

```bash
pytest tests/ -q
# 108 passed in 2.07s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/agent/tool.py` | 最高 | Agent 基础设施——每个 tool call 都经过这两个类 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 execute() 返回 str 而不是原函数返回类型？ | 不理解 LLM API 对 tool result 的类型要求 |
| 2 | Tool 为什么要实现 `__call__`？ | 不理解"LLM 调用"和"本地调用"两条路径 |
| 3 | JSON Schema 的 `required` 字段不写会怎样？ | 不理解 LLM 可能跳过参数 |

---

## Tech Lead Review

### 优点

- **Tool 是薄包装。** 不修改原函数签名，不过滤参数，不捕获异常。所有行为由原函数决定——Tool 是一个透明代理。
- **ToolExecutor 不关心工具内部逻辑。** 它只按名字找工具、按参数调工具、把结果转字符串。这种"无知"意味着你可以注册任何东西——API 调用、数据库查询、文件操作——ToolExecutor 不区分。
- **同名覆盖是特性不是 bug。** 测试时 `executor.register(mock_tool)` 无缝替换真实工具，不需要依赖注入框架。

### 容易踩的坑

1. **JSON Schema 写错 LLM 传参就乱。** `"type": "string"` 写成 `"type": "str"` 在 Python 测试里不会报任何错——`Tool.__init__` 不做 schema 校验。这个错误会以 LLM 传错参数类型的形式在运行时出现。Week 6 加 schema 校验。
2. **`str(result)` 不是万能转换。** `str([1, 2, 3])` → `"[1, 2, 3]"` 勉强能用。`str(<Response 200>)` → 一团乱。返回复杂对象的函数应该自己做好序列化，别依赖 `str()`。
3. **Tool 没有超时。** 如果工具里有个 `time.sleep(120)`，Agent 会挂两分钟。生产环境要加 `asyncio.wait_for` 或信号量。

### 和 Provider 层 Tool Calling 的关系

```
你的代码                Phoenix                    LLM API
────────              ────────                  ────────
Tool.to_definition() → ToolDefinition           → OpenAI tool format
                       (phoenix/llm/types.py)      (openai.py _build_request)

ToolCall              ← ToolCall                ← OpenAI response.tool_calls
(LLM 返回)              (phoenix/llm/types.py)     (openai.py _build_response)

ToolExecutor.execute() → 执行 → str result
```

**Phoenix 的 ToolDefinition 和 ToolCall 已经在 Provider 层完整实现。** 本课只是在它们上面加了一层"定义 + 执行"的薄抽象。你不需要碰 Provider 代码——它已经支持三种格式（OpenAI tool、Anthropic tool_use、标准 ToolCall）。

---

## AI QA

### 测试覆盖分析

```
TestTool:
  test_callable_delegates_to_function          ← 核心：Tool 可调用
  test_to_definition_produces_correct_schema   ← 核心：Tool→ToolDefinition
  test_decorator_returns_tool_instance         ← 核心：@tool 语法糖

TestToolExecutor:
  test_execute_runs_tool_and_returns_string    ← 核心：执行 + 类型转换
  test_execute_unknown_tool_raises_keyerror    ← 边界：未注册工具
  test_definitions_returns_all_registered_tools ← 核心：批量获取定义
  test_register_overwrites_by_name             ← 边界：同名覆盖
  test_contains_and_len                        ← 辅助：容器方法
  test_non_string_result_is_converted          ← 边界：int → str
```

**9 个测试，0 mock。** Tool 和 ToolExecutor 是纯数据 + 纯逻辑，不调外部 API。

### 没覆盖但不需要测的

- **JSON Schema 合法性：** Python 不校验 JSON Schema——只有 OpenAI API 收到后会报错。单元测试无法模拟 API 的 schema 校验。
- **复杂嵌套 Schema（array of objects）：** 语法和简单 Schema 一样，只是字典嵌套更深。测试逻辑相同。
- **并发注册：** ToolExecutor 没有锁——单线程 Agent loop 不需要。上 FastAPI 时再说。

---

## Interview

### 面试题

**Q: 线上有个 Agent，用户可以自定义工具上传。你怎么防止用户上传的工具搞崩你的服务？**

想 3 分钟再往下翻。

---

**A:**

三个层次的安全防护：

**1. 沙箱执行（最核心）。**

```
用户工具 → 子进程 / Docker 容器 → 结果
           │
           ├─ 限制 CPU 时间（超时 30s kill）
           ├─ 限制内存（256MB 上限）
           ├─ 禁止网络（除非 whitelist）
           └─ 禁止文件系统写入（只读 /tmp）
```

不用同一进程执行不受信任的代码。`subprocess.run(timeout=30)` 是最低成本的隔离。

**2. JSON Schema 校验（输入层）。** 执行前先 validate arguments 是否符合 Schema。防止 `{"city": "__import__('os').system('rm -rf /')"}` 这类注入——Schema 说 city 是 string 就只接受 string，不会 eval。

**3. 白名单 + 速率限制（策略层）。** 不是所有工具对所有用户开放。`executor.execute()` 前加一层鉴权：`if tool.name not in user.allowed_tools: raise Forbidden`。再加 per-user rate limit 防滥用。

**面试官想听的：** 不是"我会过滤输入"（你以为的 SQL 注入防护），而是"不能信任用户的代码，必须在隔离环境中运行"。前者是 web 安全思维，后者是平台安全思维——Agent 平台和代码执行平台（如 GitHub Actions）面临的是同一类威胁模型。

---

## Git Commit

```bash
git add phoenix/agent/ tests/test_tool.py bootcamp/15-tool-definition.md
git commit -m "feat: add Tool abstraction and ToolExecutor for LLM function calling

- Tool wraps function + JSON Schema, callable and LLM-friendly
- @tool decorator for concise tool definition
- ToolExecutor manages registration and execution
- 9 tests, 108 total, 2.07s"
```

---

*15 结束。16 是 Agent Loop —— 把 LLM + ToolExecutor 串成 think → act → observe → repeat 循环。*
