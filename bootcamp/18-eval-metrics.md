# 18: RAG 评估指标 — Faithfulness & Context Relevance

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 实现两个 RAG 核心指标 + 组合评估器，精确衡量 RAG 系统的检索和生成质量 |
| **预计耗时** | ~1.5h |
| **最终产出** | `evaluator.evaluate(question, answer, contexts)` → 两个维度分 + 总分 |

---

## Architecture

### 为什么需要专项指标

17 课的 EvalJudge 评的是**通用对话**（accuracy, relevance, completeness）。RAG 系统有它自己的失败模式：

```
RAG 的两段式结构：

  检索段                      生成段
  ───────                    ───────
  问题 → 向量搜索 → 文档     LLM → 回答
         ↑                        ↑
    context_relevance        faithfulness
    (搜对了吗？)             (编了吗？)
```

**两个指标分别覆盖两段：context_relevance 测检索质量，faithfulness 测生成质量。** 如果一个 RAG 系统的回答很差，看这两个指标就知道问题出在上半段还是下半段。

### Faithfulness（忠实度）—— 答案有没有编造

```
回答：您可以在7天内退货，退款将在3个工作日内到账。
上下文：退货政策：7天无理由退货。退款在3个工作日内处理。

拆成断言：
  ① "7天内退货" → 上下文中有 "7天无理由退货" → supported ✅
  ② "退款3个工作日" → 上下文中有 "3个工作日内处理" → supported ✅

Faithfulness = 2/2 = 1.0 ← 完美，没有编造
```

```
回答：您可以在7天内退货，我们还提供免费上门取件服务。
上下文：退货政策：7天无理由退货。

拆成断言：
  ① "7天内退货" → 上下文中有 → supported ✅
  ② "免费上门取件" → 上下文中没有 → NOT supported ❌

Faithfulness = 1/2 = 0.5 ← 一半内容是编的
```

**这就是 hallucination 的精确度量。** 不是说"感觉在编"，而是逐条断言对照上下文验证。

### Context Relevance（上下文相关性）—— 搜到的文档有没有用

```
问题：退货要几天？
检索到：
  [0] 退货政策：7天无理由退货，退款3个工作日。 → rating: 3 (高度相关)
  [1] 包邮政策：满99元包邮。                   → rating: 1 (无关)

Context Relevance = (3 + 1) / (2 × 3) = 0.67 ← 两个文档中有一个是废的
```

**这个指标直接衡量检索质量。** 如果 context_relevance 长期低于 0.5，说明 vector store 里塞了大量无关内容，或者 embedding 模型和文档领域不匹配。

### 两个指标的关系

| faithfulness | context_relevance | 诊断 |
|-------------|-------------------|------|
| 高 | 高 | 系统正常 ✅ |
| 高 | 低 | 检索差但 LLM 诚实（没检索到相关信息，但也没编） |
| 低 | 高 | 检索对但 LLM 在编（hallucination 问题） |
| 低 | 低 | 两个环节都崩了 |

**这个 2×2 矩阵就是 RAG 系统排障的第一层。** 你不需要猜问题在哪——指标直接告诉你。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/eval/metrics.py` | 新增 | Faithfulness + ContextRelevance + RAGEvaluator |
| `tests/test_metrics.py` | 新增 | 7 个测试 |

### Step 1: Faithfulness —— 断言验证法

```python
FAITHFULNESS_PROMPT = """\
Break the answer into individual factual claims.
For each claim, check if it is explicitly supported by the context.
Score = (number of supported claims) / (total claims).
Return ONLY a JSON object...
"""
```

**为什么是"逐条断言"而不是整体打分：** 整体打分（"这个回答忠实吗，1-5分"）有两个问题：
1. LLM 对"忠实"的理解不一致——有的觉得"大意对就行"，有的严格逐字对照
2. 混在一起无法定位——如果得分 3/5，是哪些内容编造的？

逐条断言法（claim-level verification）来自 Apple 2023 年的论文《Faithfulness in Natural Language Generation》，是学术界验证过的方法。

### Step 2: Context Relevance —— 文档相关性

```python
CONTEXT_RELEVANCE_PROMPT = """\
For each context document, rate its relevance on a 1-3 scale.
Score = (sum of ratings) / (number of documents × 3).
Return ONLY a JSON object...
"""
```

**1-3 而非 1-5 的理由：** 相关性是粗粒度的——"直接相关"(3)、"有点关系"(2)、"完全无关"(1)。不需要 4 和 5 的精细度，因为检索结果要么能用要么不能用，模糊地带很小。

### Step 3: RAGEvaluator —— 组合评分

```python
class RAGEvaluator:
    def evaluate(self, question, answer, contexts) -> RAGEvalResult:
        results = []
        for metric in self.metrics:
            if isinstance(metric, FaithfulnessMetric):
                results.append(metric.evaluate(answer, contexts))
            elif isinstance(metric, ContextRelevanceMetric):
                results.append(metric.evaluate(question, contexts))
        overall = sum(r.score for r in results) / len(results)
        return RAGEvalResult(metrics=results, overall_score=overall,
                            passed=overall >= self.pass_threshold)
```

**默认 pass_threshold=0.6。** 两个指标平均达到 0.6 才通过——这意味着不能有一个指标特别差。如果 faithfulness=1.0 但 context_relevance=0.1，总分 0.55 不通过——这很合理，因为检索差意味着每次用户问的问题都不一样，没法保证质量。

### Step 4: 验证

```bash
pytest tests/ -q
# 130 passed in 1.97s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/eval/metrics.py` | 最高 | RAG 质量的两个核心指标——这会在你的 AI 测试 portfolio 里反复出现 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 faithfulness 用"逐条断言"而不是整体打分？ | 不理解评估粒度对可调试性的影响 |
| 2 | context_relevance 的 1-3 评分和 EvalJudge 的 1-5 评分为什么不同？ | 不理解不同指标的粒度需求 |
| 3 | faithfulness 高但 context_relevance 低意味着什么？ | 不理解 2×2 矩阵排障法 |

---

## Tech Lead Review

### 优点

- **一对指标覆盖一对故障模式。** 两个指标正好对应 RAG 的两段——少一个就漏掉一类故障。多一个（加个 readability）在 MVP 阶段是过度设计。
- **显式锚点。** faithfulness 说"explicitly supported"（显式支持），context_relevance 说"1=not relevant at all"——每个分数都有不许模糊的定义。这不仅让 LLM 评分更一致，也让人类 audit 评分结果时知道该看什么。
- **RAGEvaluator 的 dispatch 模式。** `isinstance` 检查不是最优雅的，但最显式——加新指标类型不会静默跳过。如果将来有 10 个指标，换成注册表模式；现在 2-3 个，显式 dispatch 比动态反射更可读。

### 容易踩的坑

1. **faithfulness 的"显式支持"是严格标准。** LLM 有时会把"上下文中暗示了"当成"显式支持"——比如上下文说"退款"但没有说"退款到原支付方式"，LLM 可能认为这算支持。需要定期人工抽查 faithfullness=1.0 的样本，确认裁判没有放水。
2. **context_relevance 无法验证"有没有该搜到但没搜到的文档"。** 这个指标只看搜到的文档是否相关，不看是否有遗漏。衡量"遗漏"需要 context_recall（要有 ground-truth 标注），这是 Week 6 的内容。
3. **指标之间有相关性但不是互相替代的。** faithfulness=0.8 不意味着 context_relevance=0.8。它们是独立的故障模式——这就是为什么需要两个指标。

---

## AI QA

### 测试策略分析

```
7 个测试，1 个 mock（LLM），0 网络调用。

每个指标独立测：完美分 + 零分。
RAGEvaluator 测：多指标组合、阈值判断、自定义指标列表。

Mock 返回预设 JSON → 测试解析和聚合逻辑，不测真实 LLM 打分准确性。
```

### 和 17 课 EvalJudge 的关系

| | EvalJudge (17) | Metrics (18) |
|------|----------------|--------------|
| 评估对象 | 通用对话 | RAG 系统 |
| 维度 | accuracy, relevance, completeness | faithfulness, context_relevance |
| 粒度 | 整体打分 1-5 | 逐条断言 + 文档级评分 |
| 用途 | 快速判断回答好不好 | 定位 RAG 故障在哪一段 |

**两者互补。** 17 课的 judge 适合日常开发时快速检查，18 课的 metrics 适合 CI/CD 质量门和故障排障。

### 没覆盖但不需要测的

- **真实 LLM 对 RAG 回答的评分准确性：** Calibration 测试，需要人工标注的 RAG 回答数据集。Week 6 的"综合实战"会覆盖。
- **多语言 faithfulness：** 逐条断言法对英文效果最好（论文数据），中文效果需要用中文 RAG 数据集 calibrate。逻辑相同，prompt 需要中文版。

---

## Interview

### 面试题

**Q: 你的 RAG 系统 faithfulness=0.9, context_relevance=0.3。你会怎么优化，先做什么后做什么？**

想 3 分钟再往下翻。

---

**A:**

**先修 context_relevance。因为两个原因：**

1. **检索是生成的上游。** 检索不准 → 喂给 LLM 的是不相关文档 → LLM 诚实（faithfulness=0.9 说明它没编）但回答不了用户问题。修好检索后，高 faithfulness 会自然转化成高答案质量。

2. **faithfulness 高可能是因为 LLM 一直在说"我不知道"或跳过不相关上下文直接用自己的知识回答。** 前者是 RAG 失效（检索了等于没检索），后者是 silent hallucination（看起来 faithfulness 高，因为没有 claim 违反上下文——但上下文本身就是错的）。所以 context_relevance 低时会掩盖 faithfulness 的假高。

**修 context_relevance 的步骤：**

```
① 看 context_relevance 的 ratings，哪些文档得了 1 分？
   → 这些垃圾文档为什么会被检索到？

② 检查 chunking 策略
   → chunk_size 太大 → 一个 chunk 包含多个主题 → 关键词匹配到但内容不相关
   → chunk_size 太小 → 语义碎片化 → 向量相似但信息量不够

③ 检查 embedding 模型
   → 如果是英文文档用中文 embedding 模型 → 换多语言模型
   → 如果文档有大量专业术语 → 换 domain-specific embedding

④ 加 metadata 预过滤
   → "退货政策"只搜 policy 类文档，不搜 product 类文档
   → 把 50 万向量→ 5 万，context_relevance 自然提升
```

**面试官想听的：** 不是"我会调参数"，而是系统性的优化顺序——先定位（context_relevance 里哪些文档得了 1 分），再逐层排查（切分 → embedding → 预过滤），最终有一个明确的成功标准（context_relevance 回到 0.7+）。

---

## Git Commit

```bash
git add phoenix/eval/metrics.py tests/test_metrics.py bootcamp/18-eval-metrics.md
git commit -m "feat: add RAG evaluation metrics for faithfulness and context relevance

- FaithfulnessMetric: claim-level verification against context
- ContextRelevanceMetric: per-document relevance rating
- RAGEvaluator: composite scoring with configurable pass threshold
- 7 tests, 130 total, 1.97s"
```

---

*18 结束。19 是 RAG Quality Testing —— 把 14 课的 RAG Pipeline 和 18 课的 metrics 串起来，写完整的端到端 RAG 质量测试用例。*
