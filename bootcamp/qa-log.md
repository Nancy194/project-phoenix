# Q&A 日志

> Project Phoenix Bootcamp 每日疑问与解答汇总。

---

## Day 1 — 2026-07-10（Week 1 / Part 1 & 2）

**学习内容：** 项目骨架 + Settings 配置 + LLM 类型系统 + BaseProvider + OpenAIProvider

---

### 1-1. Python 环境

**Q: Python 3.12 比 3.10 多了什么，这个项目必须用吗？**

A: Week 1-4 阶段 3.10 完全够用。选 3.12 的理由：
- 性能：3.11 比 3.10 快 10-60%，3.12 更快
- 支持周期：3.10 安全补丁到 2026-10，项目做一半就 EOL；3.12 支持到 2028-10
- `@override` 装饰器：Week 2 写子类时 mypy 能校验是否真的覆盖了父类方法

**Q: 我只见过 requirements.txt，pyproject.toml 是什么？**

A:

| | requirements.txt | pyproject.toml |
|---|---|---|
| 干什么的 | "我要装哪些包" | "我**是一个**包" |
| 适用场景 | 部署应用 | 开发库/平台 |

因为 Project Phoenix 是可复用的平台（别人可以 `pip install` 它），需要告诉 pip：包名叫什么、版本号多少、怎么构建。

**Q: 创建 venv 那几行命令是什么意思？**

- `python3.12 -m venv .venv` — `-m` = run module，`venv` = Python 内置虚拟环境模块
- `source .venv/bin/activate` — 把 `.venv/bin` 插到 `$PATH` 前面
- `pip install -e ".[dev]"` — `-e` = 可编辑模式，`[dev]` = dev 依赖组，双引号防止 zsh glob 展开

---

### 1-2. 配置设计

**Q: settings.py 里配了 base_url，.env 里也有，是不是重复了？**

A: 不是重复，是优先级覆盖：`settings.py 默认值 < .env 文件值 < export 环境变量`。`.env.example` 是模板，不会被加载。

**Q: "模块级 settings 单例不是反模式"——什么是单例，什么是反模式？**

A:
- 单例：全局只有一个实例。Python 里模块级变量天然是单例。
- 反模式：看似能解决问题、但长期会带来麻烦的写法。
- Settings 是纯数据（只读环境变量，无可变状态），单例安全。测试时新建独立实例即可。

---

### 1-3. 类型系统

**Q: `class Role(str, Enum)` 是什么语法？**

A: 同时继承 `str` 和 `Enum`。让成员既能运行时校验，又能像字符串一样比较和序列化。

> 勘误：`(str, Enum)` 在 Python 3.12 的 `str()` 转换不生效，已改为 `StrEnum`。

**Q: types.py 里那么多类分别干什么的？**

A: 核心关系：`LLMRequest`（入）→ `LLMResponse`（出），`Message` 是一条对话，`ToolDefinition`/`ToolCall` 是工具调用，`Usage` 是 token 统计。当前只需掌握 `Message`、`Role`、`LLMRequest`、`LLMResponse`。

**Q: 输入是什么类型？输出是什么类型？**

A: 输入 `LLMRequest`（不是 `list`），输出 `LLMResponse`（不是 `str`）。Pydantic Model 给了结构 + 校验 + IDE 自动补全。

---

### 1-4. 学习方式

**Q: 代码都是 AI 生成的，能算我的能力吗？**

A: 能说清为什么这样设计，就算。面试问的不是"你用不用 AI"，而是"为什么选这个设计"。

**Q: 代码量太大，不知道要搞懂哪些。**

A: 每 Part 分三层 —— 第一层徒手能写（核心文件）、第二层理解意图（架构决策）、第三层知道存在（工程习惯）。

**Q: 这个项目最后到底是什么样的？**

A: 可复用的 AI 工程平台。一行切 Provider，一行启动 Agent，一行出评估报告。面试关键词：multi-provider, agent, evaluation, CI/CD。

---

### 1-5. Provider 架构

**Q: 为什么需要 BaseProvider + OpenAIProvider 两层？**

A: 归一化。`LLMRequest`/`LLMResponse` 是内部通用货币。每个 Provider 只负责两次转换（`_build_request` + `_build_response`）。调用方只认识 `BaseProvider`。

---

### 1-6. Part 2 代码走读

**Q: `content=msg.content or ""` 为什么加 `or ""`？**

A: OpenAI 在 Tool Call 场景下 `message.content = None`。不加 Pydantic 直接 `ValidationError`。`or ""` 把 "LLM 没说话" 统一成空字符串。

**Q: `_resolve_model` 的功能逻辑？**

A: 就一行 `return request.model or self.default_model`。单独抽方法是为了将来扩展（不同任务自动选不同模型）只改一处。

**Q: 加 Azure OpenAI 需不需要新建 Provider 类？**

A: API 兼容 + 同鉴权方式 → 不需要，改 `base_url` 即可。鉴权不同（如 AD Token）→ 需要子类。Provider 粒度 = API 协议 + 认证方式。

**Q: BaseProvider 的 chat/achat 为什么是空的？**

A: `@abstractmethod` 只签名不实现。强制子类自己写，忘了的在实例化时就报错，不是运行时。

**Q: 没看到 `_async_client` 和 `_client`？**

A: 在 `openai.py` 构造函数中。同步和异步是 OpenAI SDK 的两个不同类，需要两个实例。

**Q: Fallback Provider 放在哪一层？**

A: BaseProvider 和具体 Provider 之间，作为独立 Wrapper（装饰器模式）。不放基类（破坏单一职责），不放子类（耦合死组合）。用 `model_map` 处理 model name mismatch。

**Q: Part 2 为什么没有测试代码？**

A: 集中在 Day 2 Part 2（Provider 单元测试专题）。等 Anthropic 加完后接口稳定，一次性写齐。

---

### Day 1 关键收获

| # | 要点 |
|---|------|
| 1 | `LLMRequest` 和 `LLMResponse` 是平台的通用货币——所有 Provider 归一化到这两个类型 |
| 2 | `BaseProvider` 只管契约（有什么方法），不管实现（每个 Provider API 不同） |
| 3 | `_build_request`（向下转换）+ `_build_response`（向上转换）= 一个 Provider 的完整职责 |
| 4 | `pyproject.toml` 定义"我是一个包"，`requirements.txt` 只声明依赖 |
| 5 | Settings 三层优先级：代码默认值 < .env < 环境变量 |
| 6 | `StrEnum` 替代 `(str, Enum)`——Python 3.12 元类覆盖 `__str__` 的坑 |

---

## Day 2 — 2026-07-11 ~ 2026-07-12（Week 1 / Part 3）

**学习内容：** Anthropic Provider + Provider Registry

---

### 2-1. 环境操作

**Q: `source .venv/bin/activate` 的意义是什么？**

A: 把 `.venv/bin` 插到 `$PATH` 最前面。之后 `python` 和 `pip` 自动指向 `.venv` 里的版本，而不是系统全局的。`activate` 脚本只做这一件事。

---

### 2-2. 概念理解 vs 细节记忆

**Q: 6 个 API 差异细节太多，背下来难度大。目前只能理解概念层面。**

A: 不需要背。教材列出 6 个差异的目的不是让你记住，是让你相信归一化层不是过度设计。你脑子里只需要留一句话：
> "每个 Provider 的 API 长得不一样——system prompt 位置不同、tool 格式不同、返回值结构不同。所以需要 `_build_request` 和 `_build_response` 把差异关在门里。"

面试官也不会让你背 Anthropic 的 API 文档。他们问的是"加新 Provider 改哪里"——答出"只加新子类，不改接口"就够了。**理解概念就是正确的深度。**

---

### 2-4. Registry 与配置

**Q: Registry 的 `getattr(settings, f"{prefix}_api_key")` 什么时候会炸？**

A: 当 prefix 和 Settings 字段名不一致时，`AttributeError` 运行时才炸，mypy 检查不了字符串拼接。convention over configuration 的脆弱性：3-5 个 Provider 没问题，20 个时容易拼写出错。

**Q: 加 DeepSeek（API 和 OpenAI 完全兼容）要改几个文件？**

A: 改 2 个文件，**不需要新增 `.py`**。`settings.py` 加 3 个字段 + `registry.py` 加 2 行映射。因为 DeepSeek API 兼容，直接复用 `OpenAIProvider`——这是 4 个 Provider 问题里唯一不需要新文件的场景。

---

### 2-5. 面试题回答

**Q: 第 6 个 Provider 使用完全不同的范式，如何扩展？**

用户的回答：选 B（新建抽象类），A 改动大破坏原有结构，C 有兼容性风险。

**评分：75 分。** 方向正确。

90 分补充：
- **A 的真正问题**：不是"冗余"，是违反接口隔离原则——5 个已有 Provider 被迫实现它们不需要的方法
- **C 应该先尝试**：如果 task+context 能自然映射到 system+user messages，统一接口比类型纯度更有价值
- **决策顺序**：C（映射）→ B（新抽象类）→ 绝不选 A

面试官要听的不是"A bad B good"，而是"什么条件下选哪个"。

---

### 2-6. 单元测试（Part 2 完成）

36 个测试，2.95 秒跑完，0 网络依赖。

核心技巧：
- Mock 在 SDK 层（`patch.object(client.chat.completions, "create")`），不是 HTTP 层
- 转换方法是纯函数，不需要 mock
- `MagicMock` 构造假 SDK 返回值，比写 FakeResponse 类更务实
- 每个 Provider 只写**一个**集成测试验证全链路

---

### Day 2 关键收获

| # | 要点 |
|---|------|
| 1 | Anthropic 的 6 个 API 差异证明了归一化设计——Provider 越不同，统一接口的价值越大 |
| 2 | 不需要背 API 差异细节，需要理解"差异被关在 `_build_request` 和 `_build_response` 里" |
| 3 | Provider Registry = 工厂模式——调用方不 import 具体类，只通过名字获取 Provider |
| 4 | `getattr` 动态读配置 = 简洁但脆弱——convention 要配测试保证字段名一致 |
| 5 | 加兼容 API（DeepSeek/Azure）不需要新文件，只改配置和注册表 |
| 6 | Mock SDK 层（不 Mock HTTP 层）——只测自己的转换逻辑，不测别人的 SDK |
| 7 | 36 个测试覆盖了 6 个文件的全部转换路径和边界条件 |

---

## Day 3 — 2026-07-15 ~ 2026-07-16（05 错误处理 & 06 Token 成本）

**学习内容：** 错误分类 + 指数退避重试 + Token 成本追踪 + Rate Limiter 设计

---

### 3-1. 测试概念

**Q: Smoke / Regression / Eval 是什么？**

A:
- **Smoke（冒烟测试）：** 每天跑一次，只问"还活着吗？" 2 个请求验证 API 能通
- **Regression（回归测试）：** 修过的 bug 不能再被搞坏。每修一个 bug 写一条 test，CI 里永久跑
- **Eval（评估测试）：** AI 没有"正确答案"，只能打分。用更强大的 LLM 当裁判给另一个 LLM 的回复评分

**Q: Eval 怎么判断质量好不好？**

A: 四种方式：
1. 规则检查（太短/脏话/拒绝回答 → 直接 0 分）
2. 参考答案对比（文本相似度算法）
3. LLM 当裁判（用 GPT-4o 给其他 LLM 的输出打分，企业最主流）
4. 人工评分（只做一次，校准用）

**Q: 单元测试在企业里是开发写还是 QA 写？**

A: 跟语言无关（Java/Python 都一样），跟职责有关。单元测试=开发写，集成/E2E=QA(SDET)写。AI QA Engineer 额外写 Smoke/Eval/Regression。

---

### 3-2. Python 基础

**Q: `def provider() -> OpenAIProvider:` 这个 `->` 是什么意思？**

A: 返回类型标注。运行时不影响执行，但 IDE 根据它做自动补全、mypy 做静态检查。

**Q: `@patch` 装饰器是 Python 自带的吗？**

A: 是的，来自 `unittest.mock`（Python 3.3+ 标准库）。`patch` 和 `MagicMock` 都是标准库的。

**Q: `@patch("time.sleep", return_value=None)` 做了什么？**

A: 雇替身演员把 `time.sleep` 替换成空函数（no-op）。不真睡，但记录被调了几次、传了什么参数。测试结束自动恢复。

---

### 3-3. 面试题回答

**Q: 多租户 SaaS 中一个租户打满 Rate Limit 影响所有租户，怎么隔离？**

用户的回答：在基类新增 flag 参数标记租户是否被限。

**评分：方向对，但方案有问题。**
- flag 是 0/1 开关太粗暴，表达不了不同租户不同配额
- Provider 不该知道租户的存在（职责越界）
- 计数存在哪？（全局变量多线程乱，Provider 实例做不到 per-tenant）

**正确答案：** RateLimiter 是独立层，放在 Provider 外面。每个租户一个 Token Bucket。

**Q: 怎么监控哪个租户在被限？**

A: 在 `acquire()` 里埋两个点——被限时 logger.warning，用量超 80% 时预警。生产环境用 Prometheus counter + Grafana 柱状图。

---

### 3-4. Token Bucket 算法

**Q: Token Bucket 怎么实现？**

A: 一桶水底上有洞。`rate`（每秒加水速度）、`capacity`（桶容量上限）、`tokens`（当前水量）。`acquire()` = `_refill()`（先加水）+ 判断够不够。不是"每分钟重置"，是"每秒平滑加"——避免了固定窗口的突发问题。

**Q: 调用方式？**

A: `limiter.acquire("acme-corp")` — 一行。所有租户共用一个 limiter，但 tenant_id 不同 → 查不同的桶。

---

### 3-5. 文件管理

**Q: 课程文件改为序号命名。**

A: 已执行。`week-01-day-XX-part-XX.md` → `01-xxx.md` ~ `06-xxx.md`，qa-log.md 不动。

---

### Day 3 关键收获

| # | 要点 |
|---|------|
| 1 | Retry 在基类、分类在子类——模板方法模式。加 Provider 只需 5 行 `_classify_error` |
| 2 | 指数退避 1s→2s→4s——比固定间隔更能让 Rate Limit 自然衰减 |
| 3 | `calculate_cost` 是纯函数——输入 Usage+model，输出金额。不放 LLMResponse 里 |
| 4 | 定价表硬编码是对的——没有"get pricing"API，手动维护一年 2-3 次 |
| 5 | Token Bucket > Fixed Window：平滑限流，防止突发打爆 |
| 6 | RateLimiter 放在 Provider 外面——租户隔离不应侵入 Provider 层 |
| 7 | 59 个测试，3 秒跑完——覆盖转换、重试、成本三个维度 |

---

## Day 4 — 2026-07-16 ~ 2026-07-20（06 Token 成本 & 07 LLM Facade）

**学习内容：** Token 估算、成本定价、LLM Facade、Demo、DeepSeek 接入

---

### 4-1. Token 估算

**Q: `estimate_tokens` 怎么保证准确？**

A: 保证不了。不同模型用不同 tokenizer（GPT 有 tiktoken，Claude 和 DeepSeek 没公开）。用途不是精确计费，是**调用前预算**（会不会超 context window）。测试也只验证范围，不验证精确值。

**Q: 为什么每次都有精确的 usage 还要预估？**

A: 单次调用场景几乎没有意义。两个真正用途：
1. 防止 prompt 超 context window（调 API 前检查）
2. 批处理前预估总成本（Week 3 RAG：10000 个文档 embedding 要花多少钱？不用真跑 10000 次）

**Q: `estimate_tokens` 估算的是输入的 token 还是输出的？**

A: 只能算输入（prompt 在你手里）。输出在调用前不存在，无法估算。调完 API 后直接用 `usage.completion_tokens` 精确值。

---

### 4-2. 成本定价

**Q: 为什么输入和输出定价不同？最贵谁来买单？**

A: 两者叠加计费，不是选其一。输出比输入贵 4-10 倍——因为输出 token 是逐个**生成**出来的（每次跑完整神经网络），输入 token 只是被**读**一遍。同一个调用：输入 $0.003 + 输出 $0.004 = 总价 $0.007。

**Q: 简约的 prompt 是不是便宜些？专业长 prompt 很费钱？**

A: 两个都对。长 system prompt 一天 10000 次调用，一个月差 $135。优化策略：砍废话、用英文写 system prompt（更省 token）、限制 max_tokens、非关键任务用便宜模型、OpenAI 自动缓存重复 system prompt 半价。

**Q: 企业怎么统计成本？用平均值不精确吧？**

A: 实际结算不用平均值——每次调用的 usage 精确记录到数据库，月底 SUM 一下，精确到分。平均值只用于**预估未来切换模型**的成本。99% 的企业全量记录每次调用，规模极大时才采样。

**Q: 全存的话，是不是可以精确计算切换到其他模型的成本？**

A: 输入成本可以（prompt 不变），输出成本只能估（GPT-4o 输出 400 token 不意味着 Claude 也输出 400）。企业标准流程：shadow traffic（1-5% 流量跑 Claude）→ 拿到真实 output 分布 → 算精确成本 → 全量切换。不做一次性全切。

---

### 4-3. DeepSeek 接入

**Q: 手动添加 DeepSeek，检查有没有遗漏。**

A: 发现 3 个问题：
1. `default_provider` = `"deepseek-v4-pro"` 但 registry key 是 `"deepseek"` → `create_provider()` 不传参会报 KeyError
2. `deepseek_base_url` 尾部斜杠导致 URL 拼接双斜杠
3. cost.py 定价表用的 model 名（`deepseek-chat`）和 API 返回的 model 名（`deepseek-v4-pro`）不一致 → 成本静默返回 None

三个问题用户均已自行修复。

---

### 4-4. Python 语法

**Q: `f"{name:>10}"` 和 `f"{'':>10}"` 是什么意思？**

A: 格式化对齐。`:>10` = 右对齐占 10 位，`:.6f` = 浮点 6 位小数。纯视觉效果，不影响逻辑。

**Q: `len(sys.argv)` 是什么？**

A: `sys.argv` 是命令行参数列表。`python demo.py 1` → `sys.argv = ["demo.py", "1"]`。`len(sys.argv) > 1` 判断用户是否传了额外参数。

---

### 4-5. 面试题回答

**Q: LLM API 设计：函数 vs 类实例。**

用户的回答：B 可以自由切换模型，A 做不到。

**评分：60 分。** 方向对，但缺了几个维度。

补充：
- **实例 = 作用域。** 一个 `LLM` 对象 = 独立 Provider + 独立 CostTracker。A 方案需要全局状态
- **多 Provider 并行。** `openai_llm` 和 `claude_llm` 两个实例同时存在互不干扰
- **成本隔离。** A/B 测试时各自累加成本，月底一目了然
- **可测试性。** 测试可以 new 一个用 fake key 的实例

---

### Day 4 关键收获

| # | 要点 |
|---|------|
| 1 | Token 估算不追求精确——防止超 context window 和批处理预估成本 |
| 2 | 输入和输出 token 同时计费，输出比输入贵 4-10 倍 |
| 3 | 企业的成本统计是精确累加每次 usage，不是平均值估算 |
| 4 | 切换模型的精确成本需要先跑 shadow traffic，不能纯靠历史数据推算 |
| 5 | Facade 模式 = 把 Provider、Retry、Cost 三层塞进一个对象 |
| 6 | `from phoenix import LLM` → `llm.chat("hello")` — Week 1 毕业 |


---

## Day 5 — 2026-07-18 ~ 2026-07-20（08 Streaming & 09 Async & 10 异常统一）

**学习内容：** 流式输出、异步改造、FastAPI、异常统一、Week 2 收尾

---

### 5-1. Streaming（08）

**Q: delta 是什么，是 Python 定义的一种类型吗？**

A: 不是。就是英文"增量"的意思。`StreamChunk.content` 是 delta——每次只带新增的文字片段，不是累积全文。OpenAI SDK 叫 `delta.content`，Anthropic SDK 叫 `delta.text`，Phoenix 统一成 `content`。

**Q: 记住 Anthropic 的 `content_block_delta` 和 `message_stop` 这些细节吗？**

A: 不需要。理解模式即可：所有流式 API 只有两种事件——"文字来了"和"结束了"。具体字段名写代码时看一眼 SDK 文档就行。

**Q: Tool Calling 是干什么的？**

A: 让 LLM 能调用你的函数。LLM 不执行——它只说"我想调 X，参数是 Y"。你的代码负责执行并返回结果。Agent（Week 5-6）就是 Tool Calling 的升级版。用户表示先记着这个概念，到 Week 5 实战时再理解。

---

### 5-2. Async（09）

**Q: 同步调用和异步调用分别出现在哪些场景？**

A:
- **Sync 够用：** CLI 脚本、Jupyter、后台批处理、demo.py
- **必须 Async：** Web 服务器（FastAPI）、Slack Bot、同时调多个工具（Agent）

一句话：只有一个用户没有并发 → Sync。同时服务多个用户或多个请求 → Async。

**Q: FastAPI 是什么？**

A: Python 最流行的异步 Web 框架。和你测试的 Flask/Django 接口对调用方完全一样（都是 HTTP JSON），区别在后端：FastAPI 原生支持 async/await，单线程同时处理多个请求；自带 Pydantic 校验、自动生成 Swagger 文档、WebSocket 支持。

**Q: FastAPI 除了 await，还有什么不同？**

A:
1. Pydantic 自动校验请求参数（你之前测的手写 if/else 校验代码，FastAPI 里声明类型就够了）
2. 路由用 `@app.post()` 而不是 `@app.route(methods=["POST"])`
3. 返回值自动序列化 + 自动生成 API 文档（`/docs`）
4. 依赖注入（`Depends()`），Flask 没有

**Q: 异步方法将来会在 Project Phoenix 什么场景用到？**

A: 两个场景：
1. Agent 同时调多个工具（`asyncio.gather` 并发 5 个请求）
2. FastAPI 服务把 `llm.achat()` 暴露为在线 API（Week 9）

---

### 5-3. 异常统一（10）

无新增提问，内容在 08-09 过程中已通过代码覆盖。

---

### 5-4. 面试题回答

**Q: 能不能只用 Streaming 不用非流式 API？**

用户的回答：如果不考虑成本统计和重试逻辑，可以；否则不行。

**评分：50 分。** 方向对但漏了三个关键维度。

补充：
1. **Streaming 拿不到 usage**——最后一个 chunk 才可能有 token 统计，且不是所有 Provider 都支持
2. **Tool Calling 没法流式处理**——LLM 返回半个 JSON 工具参数没法执行
3. **错误处理位置不同**——流式失败时用户已经看到半句话，无法撤回

| 场景 | 用哪个 |
|------|--------|
| 聊天 UI | Streaming（首字延迟低） |
| 后台批处理 | chat()（延迟更低 + 有 usage） |
| Tool Calling | chat()（需要完整参数） |
| 长文本生成 | Streaming（用户不用等） |

**Q: API 设计：函数 vs 类实例。**

用户的回答：B 可以自由切换模型。

**评分：60 分。** 补充要点见 Day 4 记录。

---

### Day 5 关键收获

| # | 要点 |
|---|------|
| 1 | StreamChunk.content 是 delta（增量），不是累积——调用方自己拼接 |
| 2 | 所有流式 API 只有"文字来了"和"结束了"两种事件——OpenAI 用字段区分，Anthropic 用 type 区分 |
| 3 | sync→async 只需改两处：`time.sleep`→`asyncio.sleep`、`for`→`async for` |
| 4 | FastAPI 和 Flask 的 API 对调用方完全一样——区别在后端能并发处理多个请求 |
| 5 | `_classify_error` 用于 retry 判断，`_wrap_error` 用于异常类型统一——两个方法职责不同 |
| 6 | max_retries 从 settings 读取 → 改一行 `.env` 所有 Provider 生效 |
| 7 | Week 1-2 完成：4 种调用方式（sync/async × 单次/流式）+ 63 个测试 |

---

### 5-5. 面试题回答

**Q: 是否应该规范化错误消息？**

用户的回答：保留原始消息会导致分类多不好管理，一般规范化就够了。

**评分：60 分。** 方向对但漏了关键点。

补充：
- 规范化消息会**丢失诊断信息**（如 OpenAI 告诉你具体哪个 org 被限了）
- 规范化消息会**过时**（Provider 改了措辞你的映射表就漏了）
- **正确答案：两套都存。** `raw_message` 留给排错的人看，`error_code`（RATE_LIMIT / AUTH_ERROR）给监控面板分组。一个字段给机器，一个字段给人。

---

---

## Day 6 — 2026-07-21（11 Embedding & 大模型原理）

**学习内容：** Embedding 向量、大模型训练原理、RAG 工作流程

---

### 6-1. Embedding 与向量

**Q: 不理解向量维度，也不理解 Embedding。**

A: 用 Excel 描述手机类比——用 5 个数字（价格/屏幕/电池/RAM/评分）描述每台手机，相似手机的数字接近。Embedding 是把文字变成 1536 个数字的"指纹"，相似文本的数字接近。维度 = 用多少个数字来描述。

**Q: 向量格式是所有大模型通用的吗？**

A: 不是。每个 Embedding 模型有自己独立的"坐标系统"。OpenAI 的 1536 维和 BGE 的 1024 维完全不兼容。选定了 Embedding 模型就不能混用——换模型 = 所有文档重新嵌入。

**Q: "翻译"（文字→向量）的过程是怎样的？**

A: 分词 → 每个词映射到初始数字 ID → 多层 Transformer 计算词之间的关系 → 输出层压缩成固定长度向量。内部维度含义对你是黑盒的，不需要理解。

---

### 6-2. 大模型原理

**Q: 被训练之前的大模型是怎样的存在？**

A: 代码几千行（架构） + 一堆随机数（权重参数）。代码是通用的，真正值钱的是训练完的 `.bin` 文件——里面是几千万美元电费烧出来的几百 GB 浮点数。

**Q: 大模型怎么通过数字回答问题？**

A: 输入文字→转数字ID→96层矩阵乘法（每层所有词互相"看"）→输出 50257 个概率→选概率最高的作为下一个字。不是"查找答案"，是"预测下一个字最可能是什么"。每次只预测一个字，拼回去继续预测。

**Q: 训练就是喂所有知识并告诉它正确答案吗？**

A: 对，但不需要人工标注。互联网上的文章自带了问答——遮住最后一字，前面是问题，后面是标准答案。人类只做数据收集和训练代码，标注是免费的。

**Q: GPT 各版本的区别是什么？**

A: 四个维度：训练数据更多、参数更多、多模态（文字→图片→语音）、训练方法改进（RLHF 人类反馈强化学习）。GPT-4o 同时做到了更快+更便宜+更聪明，是架构优化而非简单叠参数。

**Q: DeepSeek 为什么省算力？和中文有关吗？**

A: 和中文无关。核心技术是 MoE（混合专家）——671B 参数每次只激活 37B。相关专家被叫来开会，不需要全员到场。

**Q: 为什么其他模型不用同样的方法省钱？**

A: MoE 不是 DeepSeek 发明的。代价是：训练更难（MoE 训练极不稳定）、显存占用大（671B 全要装进显存）、推理基础设施复杂。三家选了三套不同的代价函数。

---

### 6-3. RAG 架构理解

**Q: 我们定义的 Embedding 方法和类将来怎么被使用？**

A: RAG 三步：① `embedder.embed(doc)` — 建库时把所有文档转成向量存起来 ② `embedder.embed(question)` — 用户问问题时把问题也转成向量 ③ `db.search(question_vector)` — 在向量库里搜最接近的文档 → 喂给 `llm.chat(文档+问题)`。问题和文档通过同一个方法变成向量，在同一个空间搜。

**Q: 我们写的 embed() 是不是外面公用的？**

A: 是。跟 chat() 一样，你只是包装了 OpenAI 的公开 API。真正的算法在 OpenAI 服务器上。你的价值是 Provider 抽象 + 归一化。

**Q: 既然各模型向量格式不一致，为什么代码中没看到差异处理？**

A: 因为目前只有一个 Provider（OpenAI）。等加 BGE 本地模型时，4 个差异（协议/输入格式/输出格式/usage字段）就会出现在 `_build_request` 和 `_build_response` 的变体里，和 Anthropic Provider 当时处理 6 个差异一样。

---

### Day 6 关键收获

| # | 要点 |
|---|------|
| 1 | Embedding = 文字转数字指纹，相似文本的数字接近 |
| 2 | 向量维度 = 用多少个数字描述一段文本（1536 vs 3072） |
| 3 | 每个 Embedding 模型有独立坐标系统，选定不能混用 |
| 4 | 大模型不是"查答案"，是"预测下一个字"，每次预测一个字 |
| 5 | 训练 = 用海量数据反复调参数，数据自带答案不需要人工标注 |
| 6 | MoE（混合专家）= 每次只激活部分参数，省电不省钱（训练难、部署复杂） |
| 7 | RAG = embed(文档) → 存向量库 → embed(问题) → 搜索 → feed LLM |


*以上内容会在每天结束时自动汇总。*

---

## Day 7 — 2026-07-21 ~ 2026-07-23（Week 4 Agent & Week 5 Eval）

**学习内容：** Tool Calling、Agent Loop、LLM-as-Judge、Eval Metrics、RAG 端到端测试、Agent 行为测试、故障诊断

---

### 7-1. Tool Calling 本质

**Q: agent 调的工具是哪里的，LLM 内部应该有吧？**

A: LLM API 只提供"函数调用的能力"（能输出"我想调 X，参数是 Y"），不是"已经写好的函数"。ChatGPT 产品里的搜索/代码执行是 OpenAI 工程师写的，API 用户拿不到。LLM 提供大脑（推理+决策），你提供手脚（实际执行）。

**Q: 查天气一看就是很公共的工具，没必要自定义吧？**

A: 你写的不是天气逻辑，是"让 LLM 能触发天气 API"的适配器。LLM API 只管"说话"不管"做事"。规则：需要外部系统/实时数据/精确计算的 → 必须写成 Tool。LLM 自己能完成的（翻译、摘要）→ 不需要。

**Q: 要写的函数岂不是非常多？**

A: 通用工具 LangChain 等框架已经预写了上百个。AI 测试工程师不负责写完所有工具，负责验证 Agent 用对了工具。

**Q: agent 几乎都是 Python 写的吗？**

A: Agent 开发层 95% 用 Python，但 Agent 调的工具可以是任何语言。对 AI 测试来说，Python 完全够用。

---

### 7-2. temperature 参数

**Q: temperature=0.0 是什么意思？**

A: 控制 LLM 输出随机性的参数，范围 0.0-2.0。0.0 = 每次都选概率最高的词，几乎不变。2.0 = 概率被抹平，冷门候选有机会被选中。裁判 LLM 要 0.0（确定性评分），聊天 LLM 要 0.7（创造性）。

---

### 7-3. eval 术语

**Q: eval 这个词本身是什么意思，为什么用这个单词？**

A: evaluation（评估）的缩写。AI 用 eval 而不是 test，因为 test 假设有标准答案（pass/fail），eval 面对的是光谱状的分数。传统 test 问"登录功能正常吗"，AI eval 问"这个回答有多好"。

---

### 7-4. 课程方向调整

**用户反馈：** 学习目标是为进入欧美外企做 AI 测试，不是做 AI 工程师。感觉自己代码能力较差，希望从"构建系统"转向"测试系统"。

**调整内容：**
- Week 5 起课程从"构建 AI 系统"转向"测试 AI 系统"
- 减少写代码量，提高分析测试结果和定位问题的比例
- Eval 模块成为核心
- 目标岗位：AI QA Engineer / AI SDET
- 课程路线已更新到 CONTEXT.md 和 memory/

---

### 7-5. 深圳 AI 企业市场调研

**Q: 深圳的大型企业投入 AI 且需要测试职位的，都在做什么？**

A: 详见 `bootcamp/shenzhen-ai-job-market.md`。核心发现：
- 互联网巨头：腾讯（元宝/Work Buddy/CodeBuddy/金融AI）、字节（Skill工程师）、阿里（通义实验室）
- 具身智能（深圳最大增长极）：智平方（200亿估值）、优必选（上市）、逐际动力、普渡科技、墨奇智能（天使轮10亿）等12+家
- 自动驾驶：小马智行（Robotaxi单车月盈利转正）、黑芝麻智能、足下科技
- 大模型基础设施：面壁智能（独角兽）、华为
- AI 测试三个方向：Agent/应用测试、具身智能测试、模型/芯片测试
- 趋势：测试岗位从"会写自动化脚本"转向"能设计 AI 测试系统"

---

### 7-6. RAG 与 Embedding 深入

**Q: embedding 模型对"退货"和"包邮"做了错误匹配，是怎么做的？**

A: 模型的相似度基于训练数据中的上下文模式。"退货政策"和"包邮政策"句式结构相同、词汇重叠多、经常出现在电商帮助中心相邻页面 → embedding 向量方向接近 → cosine 高分。模型学到的是"同一上下文中出现的文本=语义接近"，但"句式一样但含义不同"的情况会翻车。

**Q: 模型层面的问题，不是代码 bug，怎么修？**

A: 五条路，按成本从低到高：
1. Metadata 预过滤（1天）
2. 关键词+向量混合搜索（配置即可）
3. Re-rank 二阶段检索（加精排模型）
4. 换领域专用 embedding 模型（半天）
5. 微调（需要标注数据，最后手段）

**Q: 微调 Embedding 模型是怎么做的？API 能微调吗？**

A: 微调是继续训练，不是调配置。准备 500-1000 组（查询，正例，负例）数据 → 在开源模型上继续训练 → 参数被更新 → 部署新模型。OpenAI 通过 Fine-tuning API 支持，开源模型（BGE/M3E）下载到本地训练，DeepSeek 暂不支持。

**Q: 向量数量 = 文档数量吗？是不是一个问题切成 3 段，就有 3 次全量对比？**

A: 切分的是文档，不是问题。文档长所以要切，问题短所以不切。50000 个文档 → 50000 个向量，搜索时用 1 个问题向量和 50000 个文档向量逐个算余弦相似度。复合问题才需要拆分（query decomposition）。

**Q: tool_call_id 为什么是动态的？**

A: id 是 LLM 每次调用时生成的，不是固定值。你的代码负责原封不动传回去做配对。如果 id 不匹配（自己编了 id、中间环节丢失、异步执行搞混顺序），LLM 就不知道工具结果对应哪个调用 → 认为没执行完 → 重复调用 → 死循环。

---

### Day 7 关键收获

| # | 要点 |
|---|------|
| 1 | Agent 的工具是私有适配层——LLM 只管"想调什么"，执行靠你的代码 |
| 2 | temperature=0.0 用于裁判（确定性），0.7 用于聊天（创造性） |
| 3 | AI 用 eval 而不是 test——因为输出是光谱，不是对/错 |
| 4 | 深圳 AI 测试三个方向：Agent/应用、具身智能、模型/芯片 |
| 5 | Embedding 翻车常因句式相似但含义不同——五条路递进修复 |
| 6 | 文档需要切分，问题不需要——复合问题才拆子问题 |
| 7 | tool_call_id 配对错误是 Agent 死循环的常见根因 |

---

## Day 8 — 2026-07-24（CI/CD、RAG 深入、裸调 LLM 实战）

---

### 8-1. CI/CD 基础

**Q: CI 是自动构建 + 自动测试，都没部署到环境，也只能测单元测试吧？**

A: CI 里可以临时启动环境（Docker 容器），测完销毁。不需要长期测试环境。三类测试的部署需求不同：单元测试不需要部署、集成测试启动临时容器、E2E 测试才需要真实环境。CI 不是"不部署就测"，是"在临时环境里测，通过了再部署到正式环境"。

**Q: 哪些企业在 CI 环节做了测试？**

A: 公开确认的有 Google（每次 commit 超 1 亿条用例）、Meta（增量测试）、Netflix（Chaos Monkey 混沌测试）、Shopify（3 分钟内完成）、快手（每天 10 万+ 用例）、字节跳动（PR 失败率 15%）。传统企业（银行、保险）手动构建+手动部署仍是主流。

**Q: PR 是什么意思？**

A: Pull Request——GitHub/GitLab 上"请求合并代码"的操作。CI 在 PR 阶段自动跑测试，不通过就拦，不让合代码。

**Q: 没有做过 CI/CD，企业中是怎么做的？**

A: 详细解释见 `bootcamp/23-ci-cd-for-ai-testing.md`（已重写）。核心：git push 触发 → 自动构建 → 自动测试 → 结果自动反馈。工具用 GitHub Actions（中小公司）、GitLab CI（中大型）、Jenkins（传统企业）。QA 不需要搭建，需要知道怎么把 pytest 命令配置到 pipeline 里。

---

### 8-2. RAG 深入理解

**Q: RAG 解决知识冻结，就是自己提供知识库的意思吗？**

A: 是，但不只是塞文档。知识库是你提供的，检索是自动的。50000 个文档，用户问一句 → 向量搜索自动找到最相关的 3 段 → 只把这 3 段塞进 prompt。手动塞文档也能解决幻觉，但不可规模化——RAG 就是把"手动塞正确资料"自动化了。

**Q: 是不是每个模型的客户端版已经做了 RAG？**

A: 部分做了。ChatGPT 网页版有联网搜索+文件上传（临时向量库）。Claude CLI 能读本地代码文件。但它们搜不到你公司内部的退货政策文档、Confluence、数据库——你需要的是"公司内部档案室"，得自己做。

**Q: RAG 是怎么解决幻觉问题的？**

A: 解决幻觉的不是 RAG，是"给 LLM 看正确资料"这件事。RAG 只是让这件事自动发生。逻辑完全一样——你手动塞文档到 prompt，LLM 照着回答不幻觉；RAG 自动搜文档塞到 prompt，LLM 照着回答不幻觉。

---

### 8-3. 裸调 LLM API 实战

**Q: 想直接调一次 DeepSeek API，看看没有包装时的原始响应。**

A: 写了 `examples/raw_deepseek_call.py`，三个场景：
1. GIL 是什么 → 知识范围内 → 正确回答
2. Project Phoenix 的 Provider → 不知道 → 编造了另一个同名项目的配置（典型 hallucination）
3. 深圳天气 → 没有实时数据 → 诚实说不知道，但无法获取

三个场景恰好对应 LLM 的三种状态：知道/不知道+编造/知道不能做但做不了。

**Q: Agent 和普通 LLM 调用的区别，LLM 本身不会思考吗？**

A: LLM 有"说自己需要调工具"的能力（客户端和 API 都有），但没有"真的去执行"的能力（只有客户端有，API 没有）。豆包/千问/ChatGPT 客户端在模型返回 tool_call 后自动执行了工具调用——Agent 循环是客户端做的，不是 LLM 做的。API 只返回"我想调 X"，后面的执行需要你写代码。

**Q: Claude CLI 的同类产品有哪些？**

A: Gemini CLI（Google，免费量大）、Codex CLI（OpenAI 官方开源）、GitHub Copilot（微软，企业首选）、OpenCode（开源 185K+ stars）、Aider（Git 集成最好）、Cursor（IDE 形态）、Windsurf、Cline（VS Code 插件）。

---

### 8-4. Metadata 预过滤

**Q: metadata 预过滤具体怎么做？**

A: 入库时给 metadata 加 category 标签 → 搜索时先判断问题类型 → 只在同类型文档子集里算向量相似度。filter 查 metadata（免费、瞬时），cosine 只算子集（数量从 50000 降到 500）。标签存在向量库的 metadata 里，不参与向量计算。分类可以用关键词匹配（简单、免费）或 LLM 分类（更准、多一次 API 调用）。

**Q: E2E test 是什么？**

A: End-to-End Test，端到端测试。不测单个函数，测整个用户场景从头到尾能不能走通。单元测试=测零件，集成测试=测组件，E2E=测整车从深圳开到广州。E2E 最贵最慢最不稳定，只在关键场景跑 5-10 条。

---

### Day 8 关键收获

| # | 要点 |
|---|------|
| 1 | CI/CD 分层：每次 commit(单元)、每次 PR(mock 集成)、release 前(真实 E2E) |
| 2 | RAG 解决幻觉的本质：自动把正确资料塞进 prompt，和你手动塞逻辑一样 |
| 3 | 客户端有 Agent（自动执行工具），API 没有（返回意图等你执行） |
| 4 | 裸调 LLM 暴露三种状态：知道、不知道+编造、知道不能做 |
| 5 | metadata 预过滤成本最低、最快见效——就是给搜索加个 if |
| 6 | E2E 测的是用户场景，不是代码逻辑 |
