# Day 1 Q&A 记录

> 2026-07-10，Week 1 Day 1 Part 1 & 2 学习过程中的所有疑问与解答。

---

## 1. Python 环境

### Q: Python 3.12 比 3.10 多了什么，这个项目必须用吗？

**A:** Week 1-4 阶段 3.10 完全够用。选 3.12 的理由：
- **性能：** 3.11 比 3.10 快 10-60%，3.12 更快
- **官方支持周期：** 3.10 安全补丁到 2026-10，项目做一半就 EOL；3.12 支持到 2028-10
- **`@override` 装饰器：** Week 2 写子类时 mypy 能校验是否真的覆盖了父类方法

### Q: 我只见过 requirements.txt，pyproject.toml 是什么？

**A:** 

| | `requirements.txt` | `pyproject.toml` |
|---|---|---|
| **干什么的** | "我要装哪些包" | "我**是一个**包" |
| **适用场景** | 部署应用 | 开发库/平台 |
| **谁来读** | `pip install -r` | setuptools 构建系统 |

因为 Project Phoenix 是**一个可复用的平台**（别人可以 `pip install` 它），需要告诉 pip：包名叫什么、版本号多少、怎么构建。`requirements.txt` 只声明依赖，不定义包。

企业实践：两者都保留。`pyproject.toml` 松约束（`>=`），`requirements.txt` 紧约束（`==`），CI 用后者。

### Q: 创建 venv 那几行命令是什么意思？

```bash
cd /Users/nancy/Documents/project/project-phoenix    # 进入项目
python3.12 -m venv .venv           # 用 3.12 创建虚拟环境目录 .venv
source .venv/bin/activate          # 激活：把 .venv/bin 插到 $PATH 前面
pip install -e ".[dev]"            # 可编辑模式安装 + dev 依赖
```

- `-m venv`：`-m` = run module，`venv` = Python 内置虚拟环境模块
- `source`：让 activate 脚本的环境变量修改作用到当前 shell，而非子进程
- `-e`：editable mode，源码改了立即生效，不用重新 install
- `[dev]`：安装 `pyproject.toml` 里 `[project.optional-dependencies]` 的 `dev` 组
- `"` 双引号：防止 zsh 把 `[dev]` 解释成 glob pattern

---

## 2. 配置设计

### Q: settings.py 里配了 base_url，.env 里也有，是不是重复了？

**A:** 不是重复，是**优先级覆盖**。

```
settings.py 默认值（最低优先级）
       ↓
   .env 文件值（覆盖默认值）
       ↓
  export 环境变量（最高优先级）
```

三层设计让你**同一份代码**在本地、测试服务器、CI 三个环境无缝跑。改环境不改代码——企业项目的基本要求。

`.env.example` 只是模板文件，不会被加载。实际加载的是 `.env`（不存在时用默认值）。

### Q: "模块级 settings 单例不是反模式"——什么是单例，什么是反模式？

**A:**

- **单例：** 全局只有一个实例。Python 里最简单的实现方式就是模块级变量（`.py` 文件被 import 时只执行一次）。
- **反模式：** 看似能解决问题、但长期会带来麻烦的写法。

单例在有些场景是反模式（如数据库连接对象——测试时需要连不同数据库）。但 `Settings` 是**纯数据**（只读环境变量，无可变状态），所以单例不是问题。

测试中需要覆盖配置时：`test_settings = Settings(openai_api_key="fake")` — 新建独立实例，不碰全局单例。

---

## 3. 类型系统

### Q: `class Role(str, Enum)` 是什么语法？

**A:** 同时继承两个父类。

- 普通 `Enum`：成员不是字符串，`Role.SYSTEM == "system"` → `False`，`json.dumps` 报错
- `(str, Enum)`：成员同时是枚举又是字符串，`== "system"` → `True`，`json.dumps` 正常

> **Day 1 勘误：** `(str, Enum)` 在 Python 3.12 的 `str()` 转换上不生效（Enum 元类覆盖了 `__str__`），已改为 `StrEnum`（Python 3.11+ 原生支持）。

**`Literal["system", "user"]` vs `Enum` vs `str, Enum`：**

| | Literal | Enum | str, Enum |
|---|---|---|---|
| mypy 静态检查 | 可以 | 可以 | 可以 |
| 运行时校验 | 不做 | 可以 | 可以 |
| 字符串兼容 | 本来就是 | 要 `.value` | 直接兼容 |
| 遍历所有合法值 | 不能 | `list(Role)` | `list(Role)` |

### Q: types.py 里那么多类分别干什么的？

**A:** 用一次真实的 LLM 工具调用串起来：

```
LLMRequest                      你发给 LLM 的整包数据
├── messages: list[Message]      对话历史（每条有 role + content）
│   └── role: Role               USER / ASSISTANT / SYSTEM / TOOL
├── tools: list[ToolDefinition]  可选工具的说明书
│   ├── name                    工具名
│   ├── description             工具描述
│   └── parameters               参数定义（JSON Schema）

LLMResponse                     LLM 返回给你的整包数据
├── content: str                 LLM 说的话
├── tool_calls: list[ToolCall]   LLM 要调用的工具
│   ├── id                      调用唯一 ID
│   ├── name                    工具名
│   └── arguments               参数值（dict）
├── usage: Usage                花了多少 token
│   ├── prompt_tokens
│   ├── completion_tokens
│   └── total_tokens
└── finish_reason               为什么停（"stop" / "tool_calls" / "length"）
```

当前只需深入理解：`Message`、`Role`、`LLMRequest`、`LLMResponse`。`Usage`、`ToolCall`、`ToolDefinition` 到对应 Week 自然会加深。

### Q: 输入是什么类型？输出是什么类型？

**我的回答（纠正前）：** `list` 和 `str`

**正确答案：**
- 输入：`LLMRequest`（Pydantic Model，包装了 messages **列表** + temperature + model 等）
- 输出：`LLMResponse`（Pydantic Model，包装了 content **字符串** + usage + model 等）

**为什么不能直接用 list/str：** 原始类型只给数据，Pydantic Model 给了**结构 + 校验 + IDE 自动补全**。一个 `LLMRequest` 覆盖所有调用场景（最简单对话、Function Calling、Streaming），调三个 Provider 返回同一个类型。

---

## 4. 学习方式

### Q: 代码都是你生成的，能算我的能力吗？

**A:** 如果你的回答是"代码是 AI 写的"，不算。如果你能说清**为什么这样设计**，算。

2026 年面试不问"你用不用 AI"，问的是："你项目中的多 Provider 抽象层，为什么选 OpenAI 格式做基准？如果要加 Ollama，需要改哪几个文件？"

Bootcamp 保障你掌握的方式：Interview 环节无答案思考、Tech Lead Review 里故意留需要自己决策的设计点、Week 4/8/12 独立实战（给 Spec 不给代码）。

### Q: 代码量太大，我不知道每个部分要搞懂哪些。

**A:** 每个 Part 的代码分三层：

| 层级 | 要求 | 示例（Part 1） |
|------|------|---------------|
| **第一层：徒手能写** | 核心能力 | `types.py`、`settings.py` |
| **第二层：理解意图** | 架构能力 | `pyproject.toml` |
| **第三层：知道存在** | 工程习惯 | `.gitignore`、`.env.example` |

以后每个 Part 结尾会标注"今日核心文件"和"必须能回答的问题"，不需要搞懂每一行。

### Q: 这个项目最后到底是什么样的？

**A:** 一个可复用的 AI 工程平台。最终效果：

```python
from phoenix.llm import LLM
from phoenix.agent import CodeReviewAgent

llm = LLM.from_config("anthropic")        # 一行切 Provider
agent = CodeReviewAgent(llm=llm)
review = agent.review_pr(repo="company/api", pr_number=42)
```

面试官看到的关键词：**multi-provider, agent, evaluation, provider-agnostic, CI/CD。**

---

## 5. Provider 架构

### Q: （Part 2 隐含理解）为什么需要 BaseProvider + OpenAIProvider 两层？

**A:** 归一化。`LLMRequest` / `LLMResponse` 是内部通用货币。每个 Provider 的职责只是两次转换：

```
LLMRequest (Phoenix)
    → _build_request() → Provider 格式 → API 调用
    → _build_response() → LLMResponse (Phoenix)
```

调用方只需要知道 `BaseProvider`。换 Provider、做 A/B 测试、加 Fallback——调用方代码一行不改。

---

*本文件会在每个 Day 结束后更新追加。*
