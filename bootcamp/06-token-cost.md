# 06: Token 计数与成本追踪

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 实现 Token 成本计算、CostTracker 累加器、Token 估算工具 |
| **预计耗时** | ~1.5h |
| **最终产出** | `calculate_cost("gpt-4o", usage)` 直接返回美元金额，`CostTracker` 跨调用累计 |

---

## Architecture

### 为什么不把 cost 直接放进 LLMResponse

```
LLMResponse          ← 通用货币，所有 Provider 统一
    content, model, finish_reason, tool_calls, usage
    
Cost                   ← 衍生数据，跟 response 同级别但不同职责
    calculate_cost(model, usage) → float
```

**如果放进 LLMResponse：** 每次 `_build_response` 都要传 model → pricing 查找，增加了 Provider 的职责。而且 cost 是可选的（未知模型返回 None），跟 response 的必填语义冲突。

**更好的设计：** `Usage` 是事实（API 返回的 token 数），`Cost` 是计算（根据定价表推导）。两者分离——`calculate_cost` 是一个纯函数，输入 Usage + model，输出金额。不需要放在任何类里。

### 定价表设计

```python
_PRICING = {
    "gpt-4o":          {"input": 2.50, "output": 10.00},
    "gpt-4o-mini":     {"input": 0.15, "output": 0.60},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    ...
}
# 单位：USD / 1M tokens
```

**为什么不查 API 实时获取定价：** Provider 的定价 API 不存在。这不是汇率 API——OpenAI 和 Anthropic 不提供一个 "get pricing" 接口。所以定价表是**手动维护的字典**。变化频率很低（一年 2-3 次），不值得做动态拉取。

### CostTracker —— 跨调用的累加器

```python
tracker = CostTracker()
tracker.record("gpt-4o", usage1)         # $0.0075
tracker.record("claude-sonnet-4-6", usage2)  # $0.045
tracker.record("gpt-4o", usage3)         # $0.0025
print(tracker.summary())
# Total: $0.0550 across 3 calls
#   claude-sonnet-4-6: $0.0450
#   gpt-4o: $0.0100
```

**为什么需要它：** 单个 API 调用的成本是 $0.0075——小到你会忽略。但跑了 10 万次以后是 $750。CostTracker 让你在开发阶段就知道**这个功能上线后每天多少钱**。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/llm/cost.py` | 新增 | 定价表 + `calculate_cost` + `CostTracker` + `estimate_tokens` |
| `tests/test_cost.py` | 新增 | 13 个测试覆盖定价、累加、估算 |

### Step 1: 核心函数 `calculate_cost`

```python
def calculate_cost(model: str, usage: Usage) -> float | None:
    pricing = _PRICING.get(model)
    if pricing is None:
        return None                     # ← 未知模型不抛异常，返回 None

    input_cost = (usage.prompt_tokens / 1_000_000) * pricing["input"]
    output_cost = (usage.completion_tokens / 1_000_000) * pricing["output"]

    return round(input_cost + output_cost, 6)
```

**设计细节：** `usage.prompt_tokens` 和 `usage.completion_tokens` 都来自 API 返回的真实 token 数——不需要本地计数，直接拿 Use 里的值。

**小数点 6 位：** 最小单位是 $0.000001（百万分之一个 token 的 2.5 倍）。6 位够精确，也更人类可读。

### Step 2: CostTracker 累加器

```python
class CostTracker:
    def record(self, model: str, usage: Usage) -> float | None:
        cost = calculate_cost(model, usage)
        if cost is not None:
            self._total_cost += cost
            self._by_model[model] = self._by_model.get(model, 0.0) + cost
        self._call_count += 1
        return cost
```

**未知模型的 call 也计数。** 不会因为缺少定价就丢统计——`call_count` 还是递增的，只是金额不加。

### Step 3: Token 估算

```python
def estimate_tokens(text: str) -> int:
    chinese_chars = sum(1 for c in text if "一" <= c <= "鿿")
    other_chars = len(text) - chinese_chars
    return int(chinese_chars / 1.5 + other_chars / 4)
```

**为什么不用 tiktoken 而用估算：**
- `tiktoken` 只支持 OpenAI 模型，对 Claude 无效
- Anthropic 没有公开 tokenizer
- 这是我们**唯一的选择**——不是"暂时用估算，后续用精确"，是"在 Anthropic 公开 tokenizer 之前，估算就是正确答案"
- 误差通常在 ±10% 以内，对成本预估够用

### Step 4: 运行验证

```bash
pytest tests/ -v
# 59 passed in 3.05s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/llm/cost.py` | 最高 | 成本是所有企业的真实关切——不是学术概念 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 `calculate_cost` 是独立函数而不是 LLMResponse 的方法？ | 不理解"事实"和"计算"为什么该分离 |
| 2 | 为什么定价表不查 API 实时获取？ | 不理解 LLM 基础设施的实际情况 |
| 3 | CostTracker 遇到未知模型时，为什么 call_count 仍然递增？ | 不理解数据完整性和成本精确性的区别 |

---

## Tech Lead Review

### 优点

- **全静态计算。** `calculate_cost` 是纯函数，输入为 `Usage` + `model`，不涉及任何网络、异步、状态。可测到每一分钱。
- **硬编码定价是对的。** 没有去调一个不存在的 API，没有用一个会被 breaking change 影响的 scraping 脚本。手动维护一年 2-3 次，成本远低于自动化方案。

### 容易踩的坑

1. **输入和输出 token 价格不同。** GPT-4o 输出价是输入的 4 倍（$2.50 vs $10.00）。Claude 输出是输入的 5 倍（$3 vs $15）。这不是疏忽——**生成 token 的计算量远大于处理 token**。你在跟踪成本时永远要分开算 input 和 output。
2. **batch pricing 不同。** 批量 API 调用的价格往往半价（$1.25 vs $2.50），但本文未实现。这是因为批量请求的 token usage 计算方式和实时请求一样——使用量不变，只是单元价便宜。
3. **微调模型没有独立定价。** 微调后的 GPT 按使用量收费，不按所有权。所以我的 `_PRICING` 里没有 `ft:` 前缀的模型。加它们就是加行字典就够了。

### 企业的更佳实践

- **Budget Alert。** 在 CostTracker 上挂一个阈值：当单月成本超过 $100 时发邮件/Slack 通知。10 行代码，但比任何事后分析都有用。
- **Cost 日志格式达到 OpenTelemetry 标准。** 每个 LLM 调用的 cost 作为 span attribute 打进 trace，方便在 Grafana 里按 model/tenant/feature 聚合。

---

## AI QA

### 测试覆盖

| 路径 | 测试 |
|------|------|
| GPT-4o 正常成本 | test_gpt4o_cost |
| 零 token | test_zero_tokens |
| 未知模型 | test_unknown_model_returns_none |
| Claude 成本 | test_claude_cost |
| 单 token 非零 | test_single_token_not_rounded_to_zero |
| 累计成本 | test_accumulates_costs |
| 按模型分组 | test_by_model_breakdown |
| 未知模型不累计成本 | test_unknown_model_not_counted |
| 未知模型仍计 call_count | test_call_count_includes_unknown |
| 英文估算 | test_english_estimation |
| 中文估算 | test_chinese_estimation |
| 混合估算 | test_mixed_estimation |
| 空字符串 | test_empty_string |

59 tests total, 3.05s.

---

## Interview

> Your service processes 1M LLM calls per day. The CFO asks you to estimate the monthly cost of switching from GPT-4o ($2.50/$10.00 per 1M tokens) to Claude Sonnet 4 ($3.00/$15.00 per 1M tokens).
>
> You have these metrics from the last 30 days:
> - Average prompt tokens per call: 1,200
> - Average completion tokens per call: 400
> - Daily call volume: between 800K and 1.2M
>
> Walk through your cost estimation. What's the range? And what one metric — if missing — would make your estimate unreliable?

---

## Git Commit

```bash
git add -A
git commit -m "feat: add cost tracking and token estimation

- Add calculate_cost() with per-model pricing tables (OpenAI, Anthropic, DeepSeek)
- Add CostTracker for accumulating costs across calls with per-model breakdown
- Add estimate_tokens() for rough pre-call token estimation
- 13 tests covering pricing, accumulation, and estimation edge cases"
```

---

*06 结束。07 是 Week 1 收尾——整合所有模块：LLM Facade + 第一个可运行 Demo。*
