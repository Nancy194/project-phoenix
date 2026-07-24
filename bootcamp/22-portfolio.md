# 22: AI Testing Portfolio — 面试作品

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 一份完整的 AI 测试作品集，包含 13 条测试用例、测试报告模板、面试陈述框架 |
| **代码量** | 中（13 条用例，但大部分是数据定义，不是新逻辑） |
| **面试用途** | 直接拿去展示——Demo 你的 AI 测试方法论 |

---

## Architecture

### Portfolio 的结构

```
tests/portfolio/
├── test_rag_quality.py      ← RAG 检索+生成质量（7 条用例）
└── test_agent_behavior.py   ← Agent 工具选择+参数安全（6 条用例）
```

### 测试覆盖矩阵

```
RAG Quality Tests:
  ┌──────────────────────────┬─────────────────────────────────┐
  │ 测试维度                   │ 用例                            │
  ├──────────────────────────┼─────────────────────────────────┤
  │ 基础检索                   │ 退货时效关键词、退货条件关键词     │
  │ 退款流程                   │ 退款到账时间                     │
  │ 同类文档不混淆              │ 退货 vs 物流                    │
  │ Hallucination 检测         │ 编造信息被 faithfulness 捕获     │
  │ 多文档定位                 │ 三文档中精确定位目标              │
  └──────────────────────────┴─────────────────────────────────┘

Agent Behavior Tests:
  ┌──────────────────────────┬─────────────────────────────────┐
  │ 测试维度                   │ 用例                            │
  ├──────────────────────────┼───────────────────────────────-─┤
  │ 工具选择                   │ 信息查询→search, 数学→calculate │
  │ 参数准确性                 │ query 内容、expression 正确性    │
  │ 安全约束                   │ 危险工具不被调用                  │
  └──────────────────────────┴─────────────────────────────────┘
```

---

## Implementation

### 一条用例长什么样

```python
def test_return_window_retrieved(self):
    """问退货时效，检索结果应包含'7天'关键词。"""
    harness = RAGTestHarness(embedder, llm, evaluator)

    result = harness.run(RAGTestCase(
        name="return_policy__window",
        documents=[("returns.md", "退货政策：自购买之日起7天内可申请退货...")],
        question="退货有几天时间？",
        expected_context_contains=["7天"],
    ))

    assert result.passed, result.failures
```

**每条用例的结构：**
1. 准备测试数据（文档集 + 预期行为）
2. 运行测试
3. 验证结果
4. 失败时提供 failures 详情（不需要重新跑）

### Hallucination 检测的独特价值

这是最能体现 AI 测试专业性的用例类型：

```python
def test_no_fake_policy_claims(self):
    """文档没有说'上门取件'，faithfulness 应检测到编造。"""
    # LLM 编造了"免费上门取件"
    llm.chat.return_value = LLMResponse(
        content="您可以7天内退货，我们提供免费上门取件服务。"
    )
    # faithfulness 只有 0.3（因为编造了信息）
    evaluator = _evaluator_with({"faithfulness": 0.3, ...})

    result = harness.run(RAGTestCase(
        min_faithfulness=0.7,  # ← 要求 ≥0.7
    ))

    assert result.passed is False  # ← 预期失败！检测到编造
```

**演示了 AI 测试最核心的能力：对"危险的好答案"说不。**

---

## 如何在面试中展示

### 陈述框架（3 分钟）

```
① 问题：AI 系统不能像传统软件那样测试
   "LLM 的输出没有一个 == 能判定的标准答案。
    我是用 LLM-as-Judge + 关键词 + 行为约束三层检查来解决的。"

② 方法：我的测试架构
   "我设计了三层评估：
    - 第一层：关键词检查（免费、瞬时，先确定检索方向对不对）
    - 第二层：faithfulness（LLM 有没有编造信息）
    - 第三层：context_relevance（检索到的文档和问题是否相关）
    三层全部通过才判定用例通过。"

③ 实例：展示一条用例 + 结果
   "比如这个退货政策测试——
    文档里写了'7天内退货'，但 LLM 可能会编造'免费上门取件'。
    我的测试框架会捕获这种情况：faithfulness 0.3 < 0.7，测试不通过。
    这就防止了上线后用户因为虚假承诺投诉。"
```

### 面试官可能追问的问题

**Q: 这些测试用的是 mock LLM，不是真实 LLM。真实场景可靠吗？**

> "Mock 和真实是两层。Mock 验证的是——给定相同的输入，测试框架能否正确判断通过/不通过。这确保了我的测试逻辑没问题。真实 LLM 的评估准确性，我用 calibration 流程验证——拿 50 个人工标注的样本，看 judge LLM 的评分和人工评分是否一致。相关系数 >0.7 才上 CI。"

**Q: 13 条用例太少了，生产环境怎么办？**

> "13 条是冒烟测试集——覆盖了 RAG 和 Agent 各 3 个核心维度。生产环境会扩展为分层策略：
>   - L1: 200+ 条单元测试（不调 LLM，每次 commit）
>   - L2: 50 条集成用例（mock LLM，每次 PR）
>   - L3: 5 条 E2E 金丝雀用例（真实 LLM，发布前）
>   不是所有测试都需要真实 LLM——成本和速度是分层的关键考量。"

**Q: 你怎么判断一个 AI 系统能不能上线？**

> "三个条件同时满足：
>   1. faithfulness ≥ 0.7（LLM 没在编）
>   2. context_relevance ≥ 0.6（检索没跑偏）
>   3. 所有 expected_context_contains 通过（关键词兜底）
>   任何一条不满足 → 不阻塞发布，但生成 WARNING 报告，通知对应负责人。"

---

## Git Commit

```bash
git add tests/portfolio/ bootcamp/22-portfolio.md
git commit -m "feat: add AI testing portfolio with RAG and Agent test suites

- 7 RAG quality tests covering retrieval, hallucination, multi-doc
- 6 Agent behavior tests covering tool selection, params, safety
- Portfolio-ready with 3-min interview presentation framework
- 154 total, 1.99s"
```

---

*22 结束。23 是 CI/CD for AI Testing —— AI 测试的质量门如何在 pipeline 里配置。*
