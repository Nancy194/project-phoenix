# 16: Agent Loop — think → act → observe

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 实现 Agent 循环，让 LLM 能自主决定何时调用工具、调用哪个、用结果继续推理 |
| **预计耗时** | ~1h |
| **最终产出** | `agent.run("问题")` — 自动推理 + 调工具 + 返回最终答案 |

---

## Architecture

### 核心模式：ReAct (Reasoning + Acting)

```
     ┌──────────┐
     │  开始     │
     └─────┬────┘
           ▼
   ┌───────────────┐
   │  LLM 推理      │  ← think: "我需要查天气"
   │  (chat + tools) │
   └───────┬───────┘
           │
    ┌──────┴──────┐
    │  有 tool_call?  │
    └──┬──────┬───┘
       │ YES  │ NO → 返回答案
       ▼
   ┌───────────────┐
   │  执行工具       │  ← act: get_weather(city="北京")
   │  executor.execute │
   └───────┬───────┘
           │
           ▼
   ┌───────────────┐
   │  结果喂回 LLM   │  ← observe: "北京: 22°C, sunny"
   │  (TOOL message) │
   └───────┬───────┘
           │
           └──→ 回到 LLM 推理
```

**这个循环叫 ReAct 模式，2023 年由 Google 提出，现在是所有 Agent 框架的底层逻辑。**

### Agent 和普通 chat 的区别

```
普通 chat:
  用户 → LLM → 回答（一次性）

Agent:
  用户 → LLM → 想 → 调工具 → 看结果 → 再想 → 调工具 → ... → 最终回答
              └────────── 循环 ──────────────┘
```

关键差异：Agent 有**消息历史**。每轮调完工具，结果以新消息的形式追加，LLM 在下一轮能看到"我刚才调了什么、结果是什么"。

### 消息历史的三种角色

```
[USER]      北京今天天气怎么样？
[ASSISTANT]          ← content="", tool_calls=[get_weather(city="北京")]
[TOOL]      北京: 22°C, sunny          ← tool_call_id="call_1"
[ASSISTANT]  北京今天 22°C，晴天。适合户外活动。  ← content 非空，无 tool_calls → 停止
```

**TOOL 角色通过 `tool_call_id` 和 ASSISTANT 中的 tool_call 配对。** OpenAI 用这个 id 匹配"这是哪个工具调用的结果"，Anthropic 用 `tool_use_id`。

### max_iterations：安全阀

如果不限制循环次数，一个 bug 工具（返回让 LLM 困惑的结果）会导致无限循环——LLM 反复调用同一个工具，永远到不了最终回答。

```
max_iterations = 5
  第 1 轮 → tool_call
  第 2 轮 → tool_call
  ...
  第 5 轮 → tool_call（但 max_iterations 到了）→ 强制返回
```

**默认 5 是实践值：大多数任务 1-3 轮完成，5 轮还没停说明 LLM 卡住了。**

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/agent/loop.py` | 新增 | Agent 循环逻辑 |
| `tests/test_agent.py` | 新增 | 6 个测试 |

### Step 1: Agent 循环

```python
def run(self, question: str) -> LLMResponse:
    messages = [Message(role=Role.USER, content=question)]

    for _ in range(self.max_iterations):
        tools = self.executor.definitions or None
        request = LLMRequest(messages=messages, tools=tools)
        response = self.llm.chat(request)

        if not response.tool_calls:
            return response                        # ← 终止条件

        messages.append(Message(
            role=Role.ASSISTANT,
            content=response.content,
            tool_calls=response.tool_calls,
        ))

        for tc in response.tool_calls:
            try:
                result = self.executor.execute(tc)
            except Exception as exc:
                result = f"Error: {exc}"            # ← 异常不中断循环
            messages.append(Message(
                role=Role.TOOL,
                content=result,
                tool_call_id=tc.id,
            ))

    return response  # max_iterations reached
```

**四条路径：**
1. LLM 直接回答（无 tool_calls）→ 立即返回
2. LLM 调用工具成功 → 结果追加，继续循环
3. LLM 调用工具失败 → 错误消息追加，继续循环（LLM 可以换个工具或直接回答）
4. 达到 max_iterations → 强制返回最后一个 response

### Step 2: 异常处理设计

```python
try:
    result = self.executor.execute(tc)
except Exception as exc:
    result = f"Error: {exc}"
```

**异常不向上抛，而是变成 TOOL 消息喂给 LLM。** 这样 LLM 能看到错误（比如 "Error: Connection refused"），自己决定怎么办——重试、换工具、或者告诉用户"这个功能暂时不可用"。

这和普通代码的 try-catch 思路完全不同：普通代码是**阻止错误传播**，Agent 是**把错误变成对话内容**。

### Step 3: 验证

```bash
pytest tests/ -q
# 114 passed in 1.95s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/agent/loop.py` | 最高 | Agent 的核心——整个 Week 4 就为了这个循环 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 tool 执行失败用 `try-catch` 返回错误消息而不是向上抛？ | 不理解 Agent 和普通程序的错误处理差异 |
| 2 | max_iterations 到了返回什么？ | 不理解安全限制的取舍——宁可返回不完整答案也不无限循环 |
| 3 | TOOL 消息的 `tool_call_id` 是干什么的？ | 不理解多工具并行调用时 LLM 怎么区分结果 |

---

## Tech Lead Review

### 优点

- **循环极简。** 57 行，一个 `for` + 一个 `if`。Agent 的复杂度在 LLM 和 ToolExecutor 里，不在循环本身。循环只负责"消息管理"和"什么时候停"。
- **异常当消息处理。** 不打断循环，让 LLM 看到错误后自主决策。这是 Agent 和脚本最大的区别——脚本遇到异常就死了，Agent 可以换方案。
- **message history 自包含。** `run()` 内部创建 messages 列表，不依赖外部状态。同一个 Agent 实例可以反复调用 `run()`，每次独立——无状态 = 无并发问题。

### 容易踩的坑

1. **Agent 不知道工具花了多少钱。** 如果 `get_weather` 内部调了一次 LLM，Agent 完全感知不到成本翻倍。生产环境需要给 ToolExecutor 加成本追踪。
2. **max_iterations 太大会烧钱。** 每次循环 = 一次 LLM 调用 + 消息历史越来越长。5 轮 1 个工具的对话 ≈ 第 5 轮的 prompt 长度是第 1 轮的 5 倍。3-5 是成本和质量的最佳平衡点。
3. **LLM 可能"忘记"历史。** 第 4 轮时第 1 轮的工具结果可能已经在消息窗口深处，长上下文模型的注意力会衰减。关键信息放在最近的 TOOL 消息中。

### 这是最后一节"构建"课

```
已学（构建视角）:
  Week 1-2  如何调 LLM
  Week 3    如何让 LLM 基于文档回答
  Week 4    如何让 LLM 使用工具

接下来（测试视角）:
  Week 5    Agent 选对工具了吗？参数对吗？RAG 检索到正确文档了吗？
```

**你现在的代码能力足够理解 AI 测试对象。从下一课开始，你从一个"写 AI 系统的人"变成一个"评估 AI 系统的人"。**

---

## AI QA

### 测试策略分析

```
6 个测试，2 个 mock（llm + executor 的工具函数），0 网络调用。

Mock 层次:
  llm.chat       → side_effect 模拟多轮对话（第一次 tool_call，第二次 answer）
  executor       → 真实 ToolExecutor（纯 dict 操作）
  工具函数        → 注册真实函数或故意抛异常的版本
```

**关键测试设计：`side_effect` 数组模拟多轮对话。** 每个元素是 LLM 在该轮的响应——第一个元素是 tool_call，第二个是最终回答。这是测试可预测 LLM 行为的标准手法。

### 路径覆盖

| 测试 | 覆盖路径 |
|------|---------|
| `test_direct_answer_no_tools` | 路径 1：无工具，直接回答 |
| `test_single_tool_call` | 路径 1→2→1：调一次工具然后回答 |
| `test_multi_turn_tool_calls` | 路径 1→2→2→1：调两次工具然后回答 |
| `test_max_iterations_stops_loop` | 路径 4：永远 tool_call → 强停 |
| `test_tool_error_is_fed_back` | 路径 3：工具异常 → 错误消息 → 继续 |
| `test_message_history_accumulates` | 验证所有路径的消息结构 |

**6 个测试覆盖了 4 条路径的全部组合。**

### 没覆盖但不需要测的

- **真实 LLM 的 Agent 行为：** 这是 Eval（Week 5-6）的事。单元测试不判断"LLM 有没有选对工具"，只判断"消息结构是否正确传递"。
- **并发 run()：** Agent 无状态（messages 是局部变量），天然线程安全。

---

## Interview

### 面试题

**Q: Agent 循环中，LLM 返回了 3 个 tool_call（并行调三个工具），其中第二个执行失败了。Agent 应该继续还是全部重试？**

想 3 分钟再往下翻。

---

**A:**

**当前实现是继续——每个 tool_call 独立 try-catch，失败的返回 Error 消息，成功的正常返回结果。全部不中断。**

为什么这个设计是正确的：

1. **已成功的工具不需要重跑。** 如果 `get_weather("北京")` 和 `get_weather("上海")` 都成功了，只有 `get_weather("不存在的城市")` 失败——重跑前两个是浪费时间和金钱。

2. **LLM 比代码更擅长决定下一步。** 把三个结果（两个成功 + 一个 Error）都喂给 LLM，它自己判断要不要换城市名重试。代码写死"全部重试"或"不重试"都是错的——这个决策需要语义理解。

3. **但有一个例外：如果三个 tool_call 有依赖关系。** 比如 tool_1 的返回值是 tool_2 的输入参数——这种情况工具不应该并行调用，应该在 prompt 里说明依赖。Agent 本身不建模依赖关系。

**面试官想听的补充：**
> "生产环境我会给 tool_call 加 timeouts 和 retries，在 ToolExecutor 层面而不是 Agent 层面。Agent 只管对话，ToolExecutor 管执行可靠性。"
>
> 这是架构分层思维——Agent 不理解工具，就不该替工具做重试决策。

---

## Git Commit

```bash
git add phoenix/agent/loop.py tests/test_agent.py bootcamp/16-agent-loop.md
git commit -m "feat: add Agent loop with think-act-observe cycle

- ReAct pattern: iterate tool calls until final answer
- max_iterations safety limit prevents infinite loops
- Tool errors captured as messages, loop continues
- 6 tests, 114 total, 1.95s"
```

---

*16 结束。Week 4 完成。从 17 开始进入 Week 5 —— AI 评估体系，你的主场。*