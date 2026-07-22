# 17: LLM-as-Judge — 用 LLM 评估 LLM

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 实现 LLM-as-Judge 评估框架——用一个 LLM 当裁判，给另一个 LLM 的回答打分 |
| **预计耗时** | ~1.5h |
| **最终产出** | `judge.evaluate(question, answer, reference)` → 1-5 分 + 三维度详解 |

---

## Architecture

### 为什么传统测试方法对 AI 无效

```
传统测试：
  def test_addition():
      assert add(2, 3) == 5  ← 有唯一正确答案

AI 测试：
  def test_llm_response():
      response = llm.chat("退货要几天？")
      assert response == ???  ← 没有"唯一正确答案"
```

**LLM 的回答没有一个 `==` 能判定的标准答案。** 同样问"退货要几天"，以下都是合格回答：

- "7 天内可退货。"
- "您可以在购买后 7 天内申请退货。"
- "我们的退货窗口是 7 天。"

这三个回答用 `assert response == "7天"` 全部失败，但是都是对的。

### LLM-as-Judge 的基本原理

```
你的 LLM 生成了回答 → 裁判 LLM 评分：
                         accuracy:    4/5
                         relevance:   5/5
                         completeness: 3/5
                         总分: 4/5, 通过 ✅
```

**核心思路：用更强大/更稳定的 LLM 当裁判，按照你定义的评分标准给另一个 LLM 打分。**

为什么这比正则/关键词/相似度算法好：
- 正则只能匹配"7天"这个模式，但识别不了"一周"或"7个工作日"
- 语义相似度只看文本接近程度，不是"事实正确性"
- LLM 裁判理解语义，能判断"答案说的对吗"而不是"答案和标准答案像吗"

### 三维评估维度

| 维度 | 问什么 | 1 分 | 5 分 |
|------|--------|------|------|
| accuracy | 答案事实正确吗？（对照参考资料） | 完全错误，编造 | 完全符合参考资料 |
| relevance | 答案直接回答了问题吗？ | 跑题，答非所问 | 精准命中问题 |
| completeness | 答案覆盖了关键信息吗？ | 漏掉几乎所有要点 | 覆盖全部要点 |

**不是所有场景都需要三维。** 简单 Q&A 可能只看 relevance，RAG 检索型任务 accuracy 权重最高。当前三维护评估是最常用的基线。

### 为什么 temperature=0.0

```python
llm_request = LLMRequest(
    messages=[...],
    temperature=0.0,  # ← 关键
)
```

**裁判 LLM 需要确定性，不是创造性。** 同一个答案今天评 4 分明天评 2 分 → 你的质量门毫无意义。temperature=0.0 让裁判尽可能返回一致的结果。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/eval/__init__.py` | 新增 | eval 包 |
| `phoenix/eval/judge.py` | 新增 | EvalJudge + 数据模型 |
| `tests/test_judge.py` | 新增 | 9 个测试 |

### Step 1: Judge Prompt —— 核心资产

```python
JUDGE_SYSTEM_PROMPT = """\
You are an expert evaluator of AI-generated answers.

Evaluate on these dimensions (each scored 1-5):
- accuracy: Is the answer factually correct based on the reference?
- relevance: Does the answer directly address the question?
- completeness: Does the answer cover the key information?

Return ONLY a JSON object in this exact format:
{
  "overall_score": <1-5>,
  "dimensions": [
    {"name": "accuracy", "score": <1-5>, "reasoning": "..."},
    ...
  ],
  "summary": "..."
}"""
```

**这个 prompt 是整个评估系统的核心——比你写的任何代码都重要。** 裁判 prompt 决定了评分质量。如果 prompt 写得模糊（"打分"而不是"1=完全错误,5=完全正确"），裁判会给出一致性极差的分数。

**企业实践中，judge prompt 需要版本控制和测试。** 改了 prompt → 跑历史用例看分数分布变化 → 确认新 prompt 更准确后才上线。

### Step 2: JSON 解析 —— 容错设计

```python
def _parse_json(self, raw: str) -> dict:
    try:
        return json.loads(raw)              # ① 理想情况：纯 JSON
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", raw, re.DOTALL)  # ② LLM 包了 ```json
    if match:
        return json.loads(match.group())
    raise ValueError(...)                    # ③ 彻底失败
```

**三道兜底。** LLM 经常不听话——即使 prompt 说 "Return ONLY JSON"，它还是可能包上 markdown 代码块。容错解析是 LLM-as-Judge 生产化的第一道坎。

### Step 3: 评分结果

```python
class EvalResult(BaseModel):
    overall_score: int              # 1-5
    dimensions: list[EvalDimension] # 三维详解
    summary: str                    # 一句话总结
    passed: bool                    # score >= threshold
```

**`passed` 是给 CI/CD 用的。** 你可以设 `pass_threshold=3`，PR 里所有 AI 功能的评分低于 3 就 CI 不过。这就是 AI 测试的质量门。

### Step 4: 验证

```bash
pytest tests/ -q
# 123 passed in 2.09s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/eval/judge.py` | 最高 | 评估引擎——这是你以后面试时展示的核心能力 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么裁判 LLM 要设置 temperature=0.0？ | 不理解评估需要确定性 |
| 2 | judge prompt 为什么需要版本控制？ | 不理解 prompt 是测试资产 |
| 3 | `passed` 字段是干什么的？ | 不理解 AI 测试的 CI/CD 质量门 |

---

## Tech Lead Review

### 优点

- **裁判 prompt 定义了清晰的锚点。** "1=completely wrong, 5=perfectly correct" —— 每个分数对应具体含义，不是模糊的"好/中/差"。这对 LLM 理解评分尺度至关重要。
- **JSON 解析三道兜底。** 直接 parse → 正则提取 → 报错。生产级 LLM 系统的标准模式——永远假设 LLM 不听话。
- **温度隔离。** `temperature=0.0` 是裁判专用设置，不影响被测试的 LLM。这两个 LLM 可以是同一个 Provider 的不同实例——一个 temperature=0 当裁判，一个 temperature=0.7 生成回答。

### 容易踩的坑

1. **裁判 LLM 不能和被评估 LLM 是同一个模型。** GPT-4o 评 GPT-4o 的回答 → 它对自己的输出更宽容。理想情况用更强的模型当裁判（如 Claude Opus 评 GPT-4o 的输出），或者至少用不同 Provider 的模型。
2. **reference 决定了评分上限。** 如果 reference 写得不完整或过时，accuracy 和 completeness 的评分就不可靠。reference 质量 = 评估质量。这是一句废话但也是最常被忽略的事实。
3. **1-5 分不是均匀分布的。** LLM 倾向于打 3-5 分，很少打 1-2 分。如果 90% 的结果都是 4 分，你的评估就没有区分度——需要收紧评分标准（描述更严格的 5 分标准）。

### 这是课程的分水岭

```
之前 16 课：你在写代码让 AI 工作
从这一课起：你在写代码判断 AI 工作得好不好
```

**两者用的是同一套技能（Python + LLM + prompt），但思考方式完全不同。** Builder 问"我怎么让它做 X"，Tester 问"我凭什么相信它做对了 X"。这个思维切换是 AI 测试工程师和普通 QA 的核心区别。

---

## AI QA

### 测试策略分析

```
9 个测试，1 个 mock（judge LLM），0 网络调用。

Mock 策略:
  judge_llm.chat.return_value → 预设 JSON 字符串
  测试的是解析逻辑 + 阈值逻辑 + prompt 结构，不是真实 LLM 的评分准确性
```

**为什么不测真实评分准确性：** 那是 Calibration（校准）的事——拿 100 个人工评分的样本，跑 judge LLM 打分，计算 human-judge agreement 相关系数。这是 Week 6 的内容。单元测试只验证"代码逻辑正确"。

### 路径覆盖

| 测试 | 覆盖什么 |
|------|---------|
| `test_evaluate_returns_result` | 主流程：输入三参数 → 输出 EvalResult |
| `test_dimensions_are_parsed` | JSON → 三维度正确提取 |
| `test_passed_when_score_equals_threshold` | 边界：score=threshold → passed=True |
| `test_failed_when_score_below_threshold` | 阈值判断正确 |
| `test_parses_json_from_markdown_block` | 容错：\`\`\`json 包裹 → 正常解析 |
| `test_parse_failure_raises_value_error` | 容错失败：不可解析 → 报错 |
| `test_custom_pass_threshold` | 阈值可自定义 |
| `test_summary_is_extracted` | 文本字段提取正确 |
| `test_judge_receives_system_and_user_messages` | prompt 结构验证 + temperature=0.0 |

### 没覆盖但不需要测的

- **真实 judge LLM 评分一致性：** Calibration 测试，需要人工标注数据集，属于 Eval 范畴不是 Unit Test。
- **非英文评估：** prompt 和维度设计是通用的，但实际效果需要按语言 calibrate。

---

## Interview

### 面试题

**Q: 你设计的 LLM-as-Judge 框架三个月后，产品经理告诉你"评估分数和我们用户反馈对不上——有些评 5 分的回答用户说很差"。你怎么排查和修复？**

这是一个测试系统本身的测试问题。想 3 分钟再往下翻。

---

**A:**

**第一步：确认是裁判偏差还是评估标准偏差。**

```
拿 50 个用户说"差"的回答，人工看一遍：
  ├─ 裁判评了 5 分，但确实差 → 裁判不可靠（可能是模型问题）
  └─ 裁判评了 5 分，但回答其实还行，用户要求太高 → 评估标准需要调整
```

**第二步：如果是裁判偏差 → Calibrate。**

```
1. 人工标注 50 个"好/中/差"样本
2. 用裁判 LLM 重新打分
3. 计算 human-judge correlation
4. 如果相关性 <0.7 → 换更强的裁判模型 或 调 prompt
5. 如果相关性 >=0.7 但个别维度不对 → 收紧该维度的评分标准
```

**第三步：如果是评估标准偏差 → 拆维度。**

```
用户说"差"但裁判给 accuracy=5 → 
  可能用户不满意的是 completeness（漏了关键信息）
  或者是 relevance（回答了但没完全命中意图）

→ 维度分和用户反馈交叉分析，找到真正该加权的维度
→ 调整 overall_score 的加权公式（completeness 权重从 0.33 提到 0.5）
```

**第四步：A/B 测试新评分标准。**

```
新标准上线 → 观察两周 → 新标准的"差评率"是否和用户反馈更一致
```

**面试官想听的：** 不是"我会修 prompt"，而是系统性的诊断流程——先定位（裁判问题 or 标准问题），再验证（human correlation），再上线（A/B test）。**你测试的是评估系统——这才是 AI 测试工程师的真正工作内容。**

---

## Git Commit

```bash
git add phoenix/eval/ tests/test_judge.py bootcamp/17-llm-as-judge.md
git commit -m "feat: add LLM-as-Judge evaluation framework

- EvalJudge scores answers on accuracy, relevance, completeness
- JSON parsing with markdown block tolerance
- Configurable pass threshold for CI/CD quality gates
- temperature=0.0 for deterministic scoring
- 9 tests, 123 total, 2.09s"
```

---

*17 结束。18 是 Eval Metrics —— 把三个维度扩展成完整的指标系统，加入 faithfulness、context precision、answer relevance 等 RAG 专项指标。*
