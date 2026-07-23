# 19: RAG 质量控制 — 端到端测试

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 把 RAG Pipeline + Eval Metrics 串成可运行的端到端测试用例 |
| **预计耗时** | ~1.5h |
| **最终产出** | `harness.run(case)` → 一条用例验证检索质量 + 生成质量 + 内容完整性 |

---

## Architecture

### 为什么要端到端测试

```
你单独测过：
  chunker.split()          → 单元测试 ✅
  embedder.embed()         → 单元测试 ✅
  store.search()           → 单元测试 ✅
  evaluator.evaluate()     → 单元测试 ✅

但这些拼在一起，能不能回答"退货要几天"？
  → 不知道。没有任何测试验证全链路。
```

**单元测试验证每个零件合格。端到端测试验证组装后的机器能完成用户任务。**

### 测试的三层检查

```
RAGTestCase:
  ┌─────────────────────────────────────────────┐
  │ documents: [("policy.pdf", "退货政策...")]   │  ← 已知文档
  │ question: "怎么退货？"                       │  ← 用户问题
  ├─────────────────────────────────────────────┤
  │ ① expected_context_contains: ["7天"]         │  ← 检索检查
  │ ② min_faithfulness: 0.7                     │  ← 幻觉检查
  │ ③ min_context_relevance: 0.6                │  ← 检索质量检查
  └─────────────────────────────────────────────┘
```

**第一层（检索检查）：** 用最简单粗暴的方式验证——期望的关键词有没有出现在检索到的文档里。这是你 12 年 QA 最熟悉的检查方式：`assert "7天" in context`。不需要 LLM，不需要向量，就是字符串匹配。

**第二层（幻觉检查）：** faithfulness 指标验证 LLM 的回答有没有编造。

**第三层（检索质量检查）：** context_relevance 指标验证检索到的文档是不是和问题相关。

### 为什么每层都不能省

```
只有 ②③ 没有 ①：LLM 裁判可能会给 5 分——因为 faithfulness 只看"回答是否忠于 context"，
                 不看"context 是否包含正确答案"。如果检索错了（上下文是"包邮政策"），
                 faithfulness 和 context_relevance 可能都高，但答案是错的。

只有 ① 没有 ②③：context 里有"7天"，但不能保证 LLM 正确使用了它。
                 LLM 可能忽略检索结果，用自己的训练数据回答。

三层都通过 → 检索对 + 上下文相关 + 回答没编 = RAG 系统正常工作
```

### 测试用例的结构

```python
class RAGTestCase(BaseModel):
    name: str                                 # 用例名称
    documents: list[tuple[str, str]]          # [(来源, 内容), ...]
    question: str                             # 用户问题
    expected_context_contains: list[str] = [] # 检索文档应包含的关键词
    min_faithfulness: float = 0.7             # 最低忠实度
    min_context_relevance: float = 0.6        # 最低上下文相关性
```

**每条用例自带文档集。** 测试不依赖外部数据库——文档定义在用例里，harness 每次创建一个干净的 VectorStore。这意味着测试可以在任何环境运行，不依赖已有数据。

### Harness 执行流程

```
harness.run(case):
  ① 创建干净 VectorStore
  ② 逐条 ingest 文档
  ③ pipeline.retrieve(question) → 拿到检索结果
  ④ pipeline.query(question) → 拿到 LLM 回答
  ⑤ evaluator.evaluate(question, answer, contexts) → 拿指标分
  ⑥ 检查 context 是否包含 expected 关键词
  ⑦ 汇总 failures → 返回 RAGTestResult
```

**每步都在 RAGTestResult 里留下证据。** 测试失败时不需要重现——result 里有 answer、context_texts、metrics、failures 列表，一眼就能定位问题。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/rag/pipeline.py` | 修改 | 添加 `retrieve()` 方法暴露检索结果 |
| `phoenix/eval/harness.py` | 新增 | RAGTestCase + RAGTestResult + RAGTestHarness |
| `tests/test_harness.py` | 新增 | 6 个测试 |

### Step 1: 暴露检索结果

```python
# pipeline.py 新增方法
def retrieve(self, question: str, top_k: int = 5) -> list[SearchResult]:
    """Search for relevant chunks without calling the LLM."""
    result = self.embedder.embed(question)
    query_vector = result.embeddings[0].vector
    return self.store.search(query_vector, top_k=top_k)
```

**不调用 LLM——纯检索。** 这让测试可以独立验证检索质量，不需要等 LLM 回答完才知道搜没搜对。

### Step 2: 三层检查的 harness

```python
# ① 检索检查 — 纯字符串，不需要 LLM
for pattern in case.expected_context_contains:
    if not any(pattern in ctx for ctx in context_texts):
        failures.append(f"context missing: '{pattern}'")

# ②③ 指标检查 — LLM-as-Judge
metrics = self.evaluator.evaluate(question, answer, contexts)
for m in metrics.metrics:
    if m.metric == "faithfulness" and m.score < case.min_faithfulness:
        failures.append(f"faithfulness {m.score:.2f} < {case.min_faithfulness}")
```

**字符串检查在前，LLM 检查在后。** 字符串检查免费、瞬时、100% 确定性。如果关键词都没出现在 context 里，后面的 LLM 评估都不用跑了。

### Step 3: 验证

```bash
pytest tests/ -q
# 136 passed in 1.98s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/eval/harness.py` | 最高 | 这是 AI 测试的"pytest"——你以后的项目所有的 RAG 质量测试都基于这个模式 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么三层检查缺一不可？ | 不理解每层覆盖了什么故障模式 |
| 2 | 为什么每个 test case 自带文档而不是依赖已有数据库？ | 不理解测试隔离的基础原则 |
| 3 | 字符串检查为什么放在 LLM 检查前面？ | 不理解测试成本（字符串检查免费，LLM 检查花钱） |

---

## Tech Lead Review

### 优点

- **Harness 创建干净 store。** 每个测试用例独立——case A 的文档不会污染 case B，测试之间可以并行执行。
- **failures 是消息列表，不是异常。** 一条用例可能有多个问题（faithfulness 低 AND 检索漏了关键词），异常只能报告第一个错误，failures 列表一次全部收集。这是测试框架的成熟设计。
- **expected_context_contains 用 `any()` 而非 `all()`。** `any(pattern in ctx for ctx in context_texts)` — 一个关键词在一个文档里找到就够了。用 `all()` 会要求每个文档都包含关键词，这不符合检索的语义。

### 容易踩的坑

1. **`expected_context_contains` 不是测试"答案应该包含什么"。** 它是测试"检索到了什么文档"。很多新手把答案验证和检索验证搞混——前者用 faithfulness，后者用 expected_context_contains。
2. **threshold 是默认值，需要按业务调整。** 法律合同的 RAG 可能需要 faithfulness=0.95（不能编造一条法律条款），电商客服可能 faithfulness=0.6 就够用（偶尔编个优惠信息问题不大）。默认值只是起点。
3. **metrics 的 evaluate 内部调了 LLM。** 端到端测试虽然单条用例是离线跑的，但 20 条用例 = 20 次 embedding + 20 次 LLM query + 40 次 LLM judge 调用 = 不小的 API 成本。CI 里不需要全跑，选 3-5 条核心用例作为质量门。

### 和你之前做的自动化测试的区别

```
传统自动化测试：
  assert add(2, 3) == 5        ← 一行断言，毫秒级，免费

AI 端到端测试：
  result = harness.run(case)   ← 涉及 embedding + LLM × 2，秒级，花钱
  assert result.passed
```

**同一个工程思维（给定输入、验证输出），但验证手段从"等号"变成了"LLM 打分 + 关键词匹配"。** 这就是 AI 测试和传统测试的差异——你用同样的方法论（test case design、isolation、failure collection），但验证工具不同。

---

## AI QA

### 测试策略分析

```
6 个测试，3 层 mock：
  embedder  → MagicMock（控制 embed 的返回值）
  llm       → MagicMock（控制 chat 的返回值）
  evaluator → MagicMock（控制评估分，不调真实 LLM judge）

Harness 的逻辑测试不依赖真实的 LLM 输出质量。
真实的 LLM 输出质量 → Eval 阶段，不是 Unit Test。
```

### 路径覆盖

| 测试 | 覆盖 |
|------|------|
| `test_all_checks_pass` | 三层全通过 |
| `test_faithfulness_below_threshold_fails` | 单指标失败 |
| `test_context_content_missing_fails` | 关键词缺失失败 |
| `test_multiple_patterns_all_checked` | 多文档多关键词全通过 |
| `test_no_expected_context_always_passes_check` | 无关键词检查不误报 |
| `test_case_name_preserved_in_result` | 结果溯源 |

### 没覆盖但不需要测的

- **真实文档切分后的检索准确性：** 需要针对具体文档内容设计用例，属于 Test Suite 设计不是 Harness 代码测试。
- **pipeline 内部异常：** 由 test_pipeline.py 覆盖。

---

## Interview

### 面试题

**Q: 你的 RAG 系统有 500 条测试用例。全量跑一次要 30 分钟 + $2 API 费用。每次 PR 都跑太贵了，你怎么设计分层策略？**

这是 AI 测试的 CI/CD 成本问题——你最可能在实际工作中遇到的挑战。

想 3 分钟再往下翻。

---

**A:**

**三层金字塔策略：**

```
         ┌──────┐
         │ E2E  │  5 条核心用例   每次 PR 跑    ← 便宜但慢的 LLM judge
         ├──────┤
         │ 指标  │  20 条回归用例  每天跑一次    ← 中等成本和速度
         ├──────┤
         │ 单元  │  475 条单元测试  每次 commit 跑 ← 免费 + 毫秒级
         └──────┘
```

**第一层（每次 commit）：** 不调 LLM 的测试——chunker 切分正确、store 搜索正确、pipeline 消息结构正确。就是你现在 136 个测试里的那些。免费，毫秒级。

**第二层（每天一次）：** 用 EvalJudge 和 Metrics 跑 20 条代表性用例。这些用例覆盖了核心业务场景（退货、物流、支付），跑一次约 2 分钟，$0.10。发现有退化时再排查。

**第三层（每次 PR）：** 选 5 条"绝对不能出问题"的用例——比如合规条款不能编造、退货天数不能错。这些是质量门，不通过 PR 不能合。

**额外：分层选择标准。**

```
哪些用例放第一层：纯逻辑，不调 API
哪些用例放第二层：覆盖核心业务场景
哪些用例放第三层：
  ① 历史上出过 production bug 的场景
  ② 合规/安全相关（编造条款 → 法律风险）
  ③ 用户投诉最多的场景
```

**面试官想听的：** 不是"我会优化 LLM 调用"（这是工程优化），而是"我会把测试分优先级——不是所有测试都需要每次 PR 跑"。**AI 测试的核心挑战之一是测试成本管理，这和传统测试的"CI 里全跑"思维完全不同。**

---

## Git Commit

```bash
git add phoenix/rag/pipeline.py phoenix/eval/harness.py tests/test_harness.py bootcamp/19-rag-quality-testing.md
git commit -m "feat: add RAG test harness for end-to-end quality testing

- RAGTestCase defines known docs, question, and quality thresholds
- RAGTestHarness runs 3-layer checks: keyword, faithfulness, context relevance
- pipeline.retrieve() exposes search results for test inspection
- 6 tests, 136 total, 1.98s"
```

---

*19 结束。20 是 Agent Behavior Testing —— 把同一条思路用在 Agent 上：验证 Agent 是否选了正确的工具、参数是否准确、多步执行逻辑是否符合预期。*
