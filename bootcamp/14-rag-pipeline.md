# 14: RAG Pipeline — 检索增强生成全链路

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 把前三课串成完整 RAG 链路：切分 → 向量化 → 存储 → 搜索 → 生成 |
| **预计耗时** | ~1h |
| **最终产出** | `pipeline.ingest(doc)` + `pipeline.query("问题？")` — 两行代码跑完 RAG |

---

## Architecture

### 全链路数据流

```
ingest（入库）:
  文档 "退货政策：7天无理由..."
    │  Chunker.split()
    ├─ "退货政策：7天无理由"  (chunk 0)
    └─ "退款3个工作日到账"    (chunk 1)
    │  EmbeddingProvider.embed()
    ├─ [0.012, ..., 0.045]   (vector 0)
    └─ [-0.031, ..., 0.089]  (vector 1)
    │  VectorStore.add()
    └─ 存入内存，带 metadata {text, source, chunk_index}

query（查询）:
  问题 "怎么退货？"
    │  EmbeddingProvider.embed()
    └─ [0.013, ..., 0.044]   (query vector)
    │  VectorStore.search()
    └─ [chunk 0 (score: 0.98), chunk 1 (score: 0.72)]
    │  RAGPipeline._build_prompt()
    └─ "Context:\n[1] 退货政策：7天无理由...\n\nAnswer: 怎么退货？"
    │  LLM.chat()
    └─ "您可以在7天内无理由退货。退款在3个工作日内到账。"
```

### 为什么叫 Pipeline

因为不是"一个类做所有事"，而是"一个类调度四个组件"。Pipeline 自己不切分、不向量化、不搜索、不生成——它只决定**谁先谁后、数据怎么传递**。

```
RAGPipeline
  ├─ Chunker          (owned: 可替换切分策略)
  ├─ EmbeddingProvider (injected: 可替换 embedding 模型)
  ├─ VectorStore       (injected: 可替换存储后端)
  └─ LLM               (injected: 可替换生成模型)
```

**每个组件都可替换。换 Chunker 不改 Pipeline，换 embedding 模型不改 Chunker。** 这就是 Week 1 到 Week 3 积累的架构红利。

### ingest vs query：两个方向

| | ingest | query |
|------|--------|-------|
| 方向 | 文档 → 向量库 | 问题 → 向量库 → LLM |
| 输入 | 长文档 | 一句话 |
| 切分 | 是 | 否（问题不需要切） |
| LLM | 不调 | 调用 |
| 频率 | 建库时大量调用 | 用户每次提问调用 |

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/rag/pipeline.py` | 新增 | RAGPipeline 核心类 |
| `tests/test_pipeline.py` | 新增 | 9 个测试 |

### Step 1: ingest —— 文档入库

```python
def ingest(self, document: str, source: str | None = None) -> int:
    chunks = self.chunker.split(document)
    if not chunks:
        return 0                          # ← 空文档不调 embedder

    result = self.embedder.embed(chunks)  # ← 批量 embedding，一次 API 调用
    metadatas = [
        {"text": chunk, "source": source, "chunk_index": i}
        for i, chunk in enumerate(chunks)
    ]
    return self.store.add(result.embeddings, metadatas)
```

**关键决策：`embed(chunks)` 一次调用而不是循环。** OpenAI 的 embedding API 支持批量输入（最多 2048 条），一次网络往返完成所有 chunk 的向量化。循环调用 = N 次网络往返 + N 倍耗时 + N 倍 Rate Limit 消耗。

**`source` 自由格式：** 可以是文件名、URL、数据库 ID——Pipeline 不解析它，透明存进 metadata，搜索时透明返回。调用方自己定义含义。

### Step 2: query —— 检索 + 生成

```python
def query(self, question: str, top_k: int = 5) -> LLMResponse:
    # ① 问题向量化
    result = self.embedder.embed(question)
    query_vector = result.embeddings[0].vector

    # ② 相似度搜索
    search_results = self.store.search(query_vector, top_k=top_k)

    # ③ 构建增强 prompt
    if not search_results:
        request = LLMRequest(
            messages=[Message(role=Role.USER, content=question)]
        )
    else:
        context = "\n\n".join(
            f"[{i+1}] {r.metadata.get('text', '')}"
            for i, r in enumerate(search_results)
        )
        system = RAG_SYSTEM_PROMPT.format(context=context)
        request = LLMRequest(
            messages=[
                Message(role=Role.SYSTEM, content=system),
                Message(role=Role.USER, content=question),
            ],
        )

    # ④ 生成
    return self.llm.chat(request)
```

**四步，每一步都是调用已有组件——Pipeline 本身 0 算法逻辑。**

### Step 3: System Prompt 设计

```python
RAG_SYSTEM_PROMPT = """\
Answer the user's question based on the following retrieved context.

Context:
{context}

If the context doesn't contain relevant information, say so honestly."""
```

**为什么用 system prompt 而不是拼进 user message：**
- System prompt 在所有 Provider 中都是"最高优先级指令"
- 用户说的话和检索到的文档天然是两个角色——system 是资料，user 是问题
- 拼进 user message 的话 LLM 可能混淆"哪部分是我该回答的、哪部分是背景资料"

**诚实条款 "say so honestly"：** 防止 LLM 在检索不准时瞎编。不给这个指令，LLM 会默认用自身训练数据回答——RAG 就白做了。

### Step 4: 验证

```bash
pytest tests/ -q
# 99 passed in 1.94s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/rag/pipeline.py` | 最高 | RAG 的编排层——三周积累的组件在此汇合 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么 `ingest` 里 embed 是一次调用而不是循环？ | 不理解批量 API 和网络开销 |
| 2 | context 为什么放在 system message 而不是 user message？ | 不理解 prompt 的角色分工 |
| 3 | 空搜索结果时为什么不用 system prompt？ | 不理解"无上下文时不应限制 LLM 行为" |

---

## Tech Lead Review

### 优点

- **Pipeline 自己不干活。** 0 算法，0 网络调用，0 格式转换。它只管"先调谁、后调谁、数据往哪传"。这是编排层的理想状态——薄到几乎看不见，但把整个链路串了起来。
- **依赖注入。** embedder、store、llm 都是构造时注入，不是 Pipeline 内部创建。这意味着测试时换 mock、生产时换 ChromaDB，Pipeline 一行不改。
- **ingest 返回 chunk 数。** 调用方可以打日志、更新进度条、判断是否为空文档——返回值给调用方留下了控制空间。

### 容易踩的坑

1. **embed(chunks) 的 chunk 数和 store.add 的 metadata 数必须严格对齐。** 现在的实现通过同一个 `chunks` 列表生成两份数据，天然对齐。但如果以后加了"过滤空 chunk"逻辑，必须同步过滤 metadata——不然 add() 里的 Length mismatch 就炸了。
2. **top_k 不是越大越好。** 10 个相关文档塞进 prompt，context window 很快爆。本课默认 5，生产环境 3-7 是黄金区间。
3. **ingest 没有去重。** 同一文档 ingest 两次 = 重复向量占两份空间。Week 8 上 ChromaDB 时再处理——去重是存储层的职责，不是 Pipeline 的。

### 三周架构回顾

```
Week 1: LLM Provider 抽象层
  BaseProvider → OpenAI/Anthropic/DeepSeek
  解决了"怎么调不同的 LLM"

Week 2: 工程化
  Streaming + Async + Retry + Cost
  解决了"怎么调得更好"

Week 3: RAG
  Embedding + Chunking + Vector Store + Pipeline
  解决了"怎么让 LLM 基于真实文档回答"
```

**这三层每一层都不依赖上一层。** LLM Provider 层不知道 RAG 的存在，RAG 层直接复用 LLM Provider 层的 `chat()` 接口。这就是分层架构的意义——上层依赖下层，下层不感知上层。

---

## AI QA

### 测试策略分析

```
9 个测试，2 个 mock 对象（embedder + llm），0 网络调用。

Mock 层次选择：
  embedder → MagicMock（控制返回的向量）
  llm      → MagicMock（捕获 prompt + 控制返回的回答）
  store    → 真实 VectorStore（纯逻辑，不需要 mock）
  chunker  → 真实 Chunker（纯逻辑，不需要 mock）
```

**为什么只 mock 外部依赖：** embedder 调 OpenAI API，llm 调 DeepSeek API——这是网络边界。store 和 chunker 是纯 Python 计算，mock 它们等于测假代码。

### 关键测试用例

| 测试 | 验证什么 |
|------|---------|
| `test_stores_chunks_with_metadata` | ingest 全链路：切分→embed→存储，metadata 完整 |
| `test_empty_document_returns_zero` | 边界：空文档不调 embedder |
| `test_includes_context_in_system_prompt` | query 核心：检索到的文档确实传给了 LLM |
| `test_empty_store_no_system_prompt` | 边界：无搜索结果时不注入 system prompt |
| `test_respects_top_k` | top_k 正确限制上下文数量 |
| `test_context_formatting` | 多文档的编号格式正确 |

### 没覆盖但不需要测的

- **真实 LLM 生成质量：** 那是 Eval（Week 6）的事，单元测试只验证"prompt 构造正确"
- **真实 Embedding 相似度：** 那是 test_embedding.py 的事
- **超长文档（100 万 chunk）的搜索性能：** 那是压力测试的事，不在单元测试范围

---

## Interview

### 面试题

**Q: 用户反馈 RAG 回答质量差。你怎么排查是检索的问题还是生成的问题？**

想 3 分钟再往下翻。

---

**A:**

这是 RAG 生产环境最常见的故障类型。排查分三步：

**1. 先看检索结果（定位问题在上半段还是下半段）**

```python
# 在 query() 里加一行 log
print(f"Search results: {[(r.score, r.metadata['text'][:50]) for r in search_results]}")
```

- 检索结果和问题相关 → 问题在下半段（prompt 设计 / LLM 没用好上下文）
- 检索结果和问题无关 → 问题在上半段（embedding / 切分 / 搜索）

**2. 上半段问题——检索不准**

| 症状 | 可能原因 | 验证方法 |
|------|---------|---------|
| top result score 都很低（<0.7） | embedding 模型和文档领域不匹配 | 换 domain-specific embedding |
| 相关文档在结果里但排名靠后 | chunk_size 太大/太小 | 调 chunk_size，看 score 分布变化 |
| 同义词搜不到 | embedding 模型对中文支持差 | 改用 BGE 中文模型 |

**3. 下半段问题——生成没用好上下文**

| 症状 | 可能原因 | 验证方法 |
|------|---------|---------|
| LLM 忽略了上下文 | system prompt 不够强调 | 加强 "based on the context" 措辞 |
| LLM 混淆了多个文档 | top_k 太大，噪声多 | 减小 top_k 到 3 |
| 上下文太长被截断 | 超 context window | 限制每个 chunk 在 prompt 中的长度 |

**面试官想听的：** 不是"我猜是 embedding 的问题"，而是"我先二分定位上下半段，再逐个变量排查"。二分法 + 变量对比——这就是工程化排障的核心思维。

---

## Git Commit

```bash
git add phoenix/rag/pipeline.py tests/test_pipeline.py bootcamp/14-rag-pipeline.md
git commit -m "feat: add RAG pipeline orchestrating chunk, embed, search, and generate

- ingest() splits, embeds, and stores documents with metadata
- query() embeds question, searches store, and augments LLM prompt
- 9 tests, 99 total, 1.94s"
```

---

*Week 3 完成。从 Embedding 到 Chunking 到 Vector Store 到 RAG Pipeline——四个组件组合成完整的检索增强生成链路。*
