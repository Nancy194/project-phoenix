# 21: AI 故障诊断实战 — 零代码，纯分析

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 学会根据评估指标定位 AI 系统故障——不看代码，只看数据 |
| **代码量** | 0 行 |
| **分析量** | 6 个真实故障场景 |

---

## 核心方法论：二分定位

```
一个 RAG 系统出问题，只有两种可能：

  上半段（检索）：context_relevance ← 搜对了吗？
  下半段（生成）：faithfulness      ← 编了吗？
  
  先看这两个指标，把排查范围缩小一半。
  然后再逐层下钻。
```

**这和传统软件测试的二分法完全一样——先确定问题在哪个模块，再深入排查。**

---

## 场景 1：检索废了，但 LLM 没编

### 数据

```
RAG 评估结果：
  faithfulness:       0.92  ✅
  context_relevance:  0.18  ❌
  overall_score:      0.55

用户反馈："问退货政策，它说'这个我不太确定，建议你联系客服'"
```

### 问题：系统怎么了？

```
──────────────────────────────
先自己想，再往下翻
──────────────────────────────
```

---

### 诊断

```
faithfulness 高（0.92）+ context_relevance 低（0.18）

= 检索到的文档不相关，LLM 很诚实地承认不知道

排查链路：
  context_relevance=0.18 → 搜到的文档和问题无关
  ↓
  看具体 ratings：哪些文档得了 1 分？
  → "包邮政策""新用户优惠" → 和"退货"完全无关
  ↓
  这些文档为什么会出现在检索结果里？
  → embedding 模型对"退货"和"包邮"做了错误匹配
  或 → vector store 里大部分是营销文档，退货文档太少
```

**根因不是 LLM，是检索。先修 context_relevance，不要把时间花在调 prompt 上。**

---

## 场景 2：检索对了，但 LLM 在编

### 数据

```
RAG 评估结果：
  faithfulness:       0.31  ❌
  context_relevance:  0.88  ✅
  overall_score:      0.60

Claim 分析：
  "7天内退货"          → supported ✅  （上下文里明确说了）
  "支持上门取件"        → NOT supported ❌ （上下文里没提）
  "退货免运费"          → NOT supported ❌ （上下文里明明说了"退货运费自理"）
```

### 问题：系统怎么了？

```
──────────────────────────────
先自己想，再往下翻
──────────────────────────────
```

---

### 诊断

```
context_relevance 高（0.88）+ faithfulness 低（0.31）

= 检索质量没问题，LLM 在编造额外信息

排查链路：
  逐条看 claims：
    ① "7天内退货" → supported   ✅
    ② "支持上门取件" → NOT supported ❌ → LLM 从哪学的"上门取件"？
    ③ "退货免运费" → NOT supported ❌ → 和上下文矛盾！

  假说 1：system prompt 不够强调"只基于上下文回答"
    → 加 "Do not add any information not in the context."
  
  假说 2：上下文太长，LLM 注意力在末尾衰减
    → 看"退货运费自理"在上下文的什么位置
    → 如果在第 1 段，而 "7天内" 在第 3 段 → LLM 关注了最后的内容，忘了前面的限制
  
  假说 3：LLM 的训练数据里有大量"免费退货"样本
    → temperature=0.7 + 常见电商话术 → 概率上偏向"免运费"
    → 本质上是 LLM 在用训练先验覆盖检索结果
```

**根因可能是 prompt 不够严格 + temperature 太高。不是检索的问题，别动 embedding。**

---

## 场景 3：Agent 选错工具，但选了之后干对了

### 数据

```
Agent 测试结果：
  expected_tool_sequence: ["search_knowledge_base"]
  actual_tool_sequence:   ["web_search"]
  answer: "根据搜索结果，退货政策是7天无理由退货。退款3个工作日内到账。"
  
  用户的 question: "退货要几天？"

指标：
  faithfulness: 0.95  ✅（答案对，但来自错误的数据源）
```

### 问题：这算通过还是失败？为什么？

```
──────────────────────────────
先自己想，再往下翻
──────────────────────────────
```

---

### 分析

```
技术上：faithfulness=0.95，答案正确
行为上：Agent 用了错误的工具

为什么这是 FAIL：

  ① web_search 搜到的是公开网页，不是公司内部政策
     → 今天网页上写"7天"，明天网页改了，答案就变了
     → search_knowledge_base 才指向公司的官方政策库

  ② 合规问题
     → 如果用户问"我的订单金额是多少"
     → web_search 不可能答出来
     → 但 Agent 可能也选择 web_search → 返回无关结果

  ③ 审计问题
     → 当答案出错时，你需要追溯信息来源
     → web_search 的结果不可追溯、不可版本控制
     → search_knowledge_base 是内部维护的，每次变更都有记录
```

**工具选择的正确性不取决于"这次结果对不对"，而取决于"数据来源的可靠性"。** 这是 Agent 测试和 RAG 测试的关键区别——Agent 测试要验证过程，不是只看最终输出。

### 修复方向

```
1. 改 tool description，让 search_knowledge_base 的优先级高于 web_search
2. system prompt 加指令："优先使用 search_knowledge_base，
   只在知识库没有相关信息时才使用 web_search"
3. 如果 search_knowledge_base 返回结果，强制禁止 web_search
```

---

## 场景 4：更新了 embedding 模型后，质量全面下降

### 数据

```
发布时间线：
  Day 1-7：  faithfulness 均值 0.85
  Day 8：    上线新 embedding 模型 "bge-large-v2"
  Day 9-15： faithfulness 均值 0.67  ← 降了 0.18

RAG 评估详情（Day 9-15）：
  faithfulness:       0.67
  context_relevance:  0.42  ← 之前是 0.78
```

### 问题：换 embedding 模型为什么会降低 faithfulness？

```
──────────────────────────────
先自己想，再往下翻
──────────────────────────────
```

---

### 诊断

```
关键线索：context_relevance 从 0.78 降到 0.42

换 embedding 模型 → context_relevance 骤降 → faithfulness 跟着降

为什么 faithfulness 也降了？
  → LLM 收到不相关的上下文 → "这些文档没用" → 绕过上下文用自己的知识回答
  → 用自己的知识 = 没有 ground-truth 约束 → faithfulness 下降

为什么 context_relevance 降了？
  → 新旧 embedding 模型的向量空间不兼容
  → 旧模型产生的向量和新模型产生的向量处于不同坐标系统
  → 新问题用新模型嵌入，但旧文档的向量还是旧模型生成的
  → 相似度计算在两个不同空间里跑 → 结果随机
```

**根因：换了 embedding 模型但没重建向量库。** 这是 RAG 最常见的生产事故之一。

### 正确流程

```
换 embedding 模型 = 全量文档重新嵌入 + 重建向量库
不重建 → 两个坐标系统的向量混用 → 检索结果随机
```

---

## 场景 5：评估系统自己出了问题

### 数据

```
人工抽查 50 个被 EvalJudge 评分为 5 分的回答：

  人工判断：30 个确实好，15 个有明显问题，5 个严重错误

Judge LLM 的评分和人工判断的相关系数：0.41（低于可接受阈值 0.7）

按维度拆分：
  accuracy 维度：相关性 0.72  ← 还可以
  completeness 维度：相关性 0.31  ← 很差
```

### 问题：评估系统出了什么问题？先修什么？

```
──────────────────────────────
先自己想，再往下翻
──────────────────────────────
```

---

### 诊断

```
整体相关性 0.41 < 0.7 → Judge 不可靠

拆分维度后：
  accuracy=0.72  → 还行，Judge 能判断事实是否正确
  completeness=0.31 → 很差，Judge 根本不懂什么叫"完整"

问题不在 Judge LLM 本身，在 completeness 维度的评分标准。

看 prompt 里的 completeness 定义：
  "completeness: Does the answer cover the key information (1-5)?"

这个定义太模糊。"key information"是什么？Judge 不知道。

修复：
  改 prompt → "completeness: Compare the answer to the reference.
    List every key point in the reference. For each point,
    check if the answer mentions it. Score = covered / total."

  这样就从"感觉完不完整"变成了"逐点对照"。
  和 faithfulness 的逐条断言法逻辑一致。
```

**当评估系统不可靠时，先校准最差的那个维度，不要换 Judge LLM。** 大多数时候不是 Judge 模型不够强，是 prompt 不够明确。

---

## 场景 6：Agent 在循环里卡住了

### 数据

```
Agent 执行日志：
  Iteration 1: llm.chat → tool_calls=["get_weather"]
               executor.execute("get_weather", {"city": "Beijing"})
               → "Beijing: 22°C, sunny"
  
  Iteration 2: llm.chat → tool_calls=["get_weather"]          ← 又调了？！
               executor.execute("get_weather", {"city": "Beijing"})
               → "Beijing: 22°C, sunny"
  
  Iteration 3: llm.chat → tool_calls=["get_weather"]          ← 还在调！
               executor.execute("get_weather", {"city": "Beijing"})
               → "Beijing: 22°C, sunny"
  
  Iteration 4: max_iterations reached → 强制返回

原始 question: "北京今天天气怎么样？"
```

### 问题：Agent 为什么反复调同一个工具？

```
──────────────────────────────
先自己想，再往下翻
──────────────────────────────
```

---

### 诊断

```
LLM 每次收到"Beijing: 22°C, sunny"后，继续调同一个工具
→ 说明 LLM 没有"看到"工具结果

排查方向：

  ① 消息历史构建错误
     → TOOL 消息的 tool_call_id 和 ASSISTANT 消息中的不匹配
     → LLM 不知道这个结果是哪个调用的返回 → 认为调用还没完成
  
  ② TOOL 消息的 role 不对
     → Anthropic 期望 tool_result type，但代码传了 "tool" role
     → LLM 不识别这个 role → 当成普通消息 → 忽略工具结果
  
  ③ 结果格式问题
     → 工具返回了 dict/list 而不是 str
     → LLM 期望文本但收到了 JSON → 解析失败 → 忽略

最可能的原因：① 或 ②，具体取决于用的哪个 Provider。

定位方法：
  打印 Iteration 2 时传给 LLM 的完整 messages
  检查 ASSISTANT.tool_calls[0].id 和 TOOL.tool_call_id 是否一致
```

---

## 故障诊断速查表

| 症状 | 最可能的根因 | 先查什么 |
|------|-------------|---------|
| faithfulness 高，context_relevance 低 | 检索问题（embedding 模型/切分/库内容） | context_relevance 的 ratings |
| faithfulness 低，context_relevance 高 | LLM hallucination（prompt 太松/temperature 太高） | claims 分析，逐个看 |
| 两者都低 | 两个环节都崩了 | 先修 context_relevance（检索是上游） |
| Agent 选错工具 | tool description 不清晰/工具间有歧义 | 对比 tool descriptions |
| Agent 参数错误 | schema 的 description 不够精确 | 检查 parameter descriptions |
| Agent 反复调同一个工具 | 消息历史错误（id 不匹配/role 不对） | 打印完整 messages |
| 换 embedding 后全面下降 | 向量库没重建，两个坐标系统混用 | 确认是否全量 re-embed |
| Judge 评分和人工不一致 | 评分标准太模糊，不是 Judge 模型太弱 | 按维度拆分，找最差的维度 |
| 某一维度特别差 | 该维度的 prompt 定义不明确 | 改成逐点对照法 |

---

---

## 补充：场景 1 的解决方案 —— 模型层面的问题怎么修

### 既然不是代码 bug，你能做什么

Embedding 模型分不清"退货"和"包邮"——模型层面的问题，代码没 bug。但你不能跟产品经理说"这是模型的问题，我修不了"。你有五条路，按成本从低到高：

### 方案 1：Metadata 预过滤（成本最低，最快见效）

```
现在：用户问"退货要几天" → 在所有文档里搜向量 → 混入"包邮政策"

改后：用户问"退货要几天" → 只在 returns 类别里搜 → 只剩退货相关

实现：
  入库时给文档打标签
  {"text": "退货政策：7天内可退货", "category": "returns"}
  {"text": "包邮政策：满99元包邮", "category": "shipping"}

  搜索时先分类再检索
  query_category = classify("退货要几天") → "returns"
  只在 category="returns" 的子集里做向量搜索
```

**把 50000 个向量缩小到 500 个相关类别的，噪声自然就少了。**

### 方案 2：关键词 + 向量混合搜索

```
最终得分 = 向量相似度 × 0.7 + 关键词匹配度 × 0.3

"包邮政策" 向量分 0.90，但"退货"二字完全没出现 → 关键词分 0
  最终 = 0.90×0.7 + 0×0.3 = 0.63

"退货政策" 向量分 0.85，"退货"精确命中 → 关键词分 1.0
  最终 = 0.85×0.7 + 1.0×0.3 = 0.895  ← 反超
```

**向量做召回，关键词做精排。** Elasticsearch、Pinecone、Weaviate 都内置支持。

### 方案 3：Re-rank —— 二阶段检索

```
第一阶段（粗排）：向量搜索，召回 top 20
第二阶段（精排）：用更强的模型对 20 个候选重新排序

第二阶段可以用：
  - Cross-encoder 模型（比 embedding 更准，只在 20 条上用）
  - 轻量 LLM："以下文档和'退货要几天'相关吗？回答是/否"
```

**只在 20 个候选中用重模型，不在 50000 个里用。** 成本可控。

### 方案 4：换领域专用 Embedding 模型

```
通用中文 embedding（新闻/网页训练）→ 不理解电商政策文本的特殊性

换成 BGE/M3E 的电商/客服专用版本
→ 训练数据里见过大量电商政策文本
→ 知道"退货"和"包邮"虽然句式相似但语义不同
```

**半天搞定。不需要自己训练。**

### 方案 5：微调 Embedding 模型

```
收集 500-1000 对标注数据：
  （"退货要几天"，"退货政策-正确"，"包邮政策-错误"）
  （"怎么免邮"，"包邮政策-正确"，"退货政策-错误"）

用这些数据在通用模型上微调
→ 让模型学会你的业务场景下什么是"相关"
```

**需要一周 + 标注人力。大多数公司先用方案 4，不够再微调。**

### 选哪个

| 情况 | 推荐 |
|------|------|
| 文档天然有分类 | 方案 1：metadata 预过滤，1 天 |
| 已有 Elasticsearch/向量数据库 | 方案 2：混合搜索，配置即可 |
| 合规/法律场景（检索质量要求高） | 方案 3：加 re-rank |
| 通用模型始终不准 | 方案 4：换领域专用模型 |
| 以上都不够 | 方案 5：微调 |

**面试时能说出"先试方案 1，成本最低，效果不够再叠方案 2 或 3，实在不行再方案 4"——这就够了。**

---

*21 结束。22 是 AI Testing Portfolio —— 综合实战，你的面试作品。*
