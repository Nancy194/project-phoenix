# 13: 向量存储 Vector Store

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 实现内存向量存储 + 余弦相似度搜索 |
| **预计耗时** | ~1h |
| **最终产出** | `store.search(query_vector, top_k=5)` — 找到最相似的文档 |

---

## Architecture

### Vector Store 在 RAG 中的位置

```
文档 → Chunker（12 课）→ EmbeddingProvider（11 课）→ VectorStore（本课）→ 搜索 → LLM
                                                         ↑
                                                    你在这里
```

上两课解决了"怎么切"和"怎么向量化"。这一课解决"怎么存、怎么搜"。

### 为什么需要专门的存储

把向量存 `list` 里不就行了？——对，第一版就是 `list` 里。但搜的时候不能 `if vector == query_vector`：

```
[0.012, -0.034, 0.089, ...] == [0.013, -0.033, 0.091, ...]  → False
```

向量几乎永远不会完全相等。需要**相似度计算**来回答"有多接近"。

### 余弦相似度 vs 其他度量

```
欧氏距离：两点之间的直线距离
  d = sqrt((a₁-b₁)² + (a₂-b₂)² + ...)
  问题：高维空间里所有点距离都差不多（维度灾难）

点积：a·b = a₁b₁ + a₂b₂ + ...
  问题：长向量天然点积更大，不是更相似，只是更长

余弦相似度：cos = (a·b) / (|a| × |b|)
  优势：只看方向不看长度，归一化到 [0,1]
```

**一句话：两个向量指向同一个方向 = 它们描述的语义相似。余弦相似度只量方向，不量长度。**

### 为什么用内存存储而不是 ChromaDB/Pinecone

| 阶段 | 存储方案 | 原因 |
|------|---------|------|
| 学习（现在） | `list[VectorRecord]` + 线性扫描 | 0 依赖，理解底层机制 |
| 生产 | ChromaDB / Pinecone / Milvus | 支持百万级向量、索引加速、持久化 |

线性扫描 O(n) 在 <10000 条时毫秒级完成，完全够用。Week 8 换 ChromaDB 时接口不变。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/rag/store.py` | 新增 | VectorRecord、SearchResult、VectorStore |
| `tests/test_store.py` | 新增 | 11 个测试 |

### Step 1: 数据结构

```python
@dataclass
class VectorRecord:
    vector: list[float]   # 从 EmbeddingVector.vector 取出
    metadata: dict         # {"text": "原始文本", "chunk_index": 0, ...}

@dataclass
class SearchResult:
    score: float           # 余弦相似度，0~1
    metadata: dict         # 原封不动返回，调用方自己解析
```

用 `dataclass` 而非 Pydantic Model：这两个只是内存里的数据容器，不跨网络、不序列化、不需要校验。Pydantic 留给 API 边界（`EmbeddingVector`），内部传递用更轻的结构。

### Step 2: add —— 入库

```python
def add(self, embeddings: list[EmbeddingVector], metadatas: list[dict]) -> int:
    if len(embeddings) != len(metadatas):
        raise ValueError(...)
    for emb, meta in zip(embeddings, metadatas):
        self._records.append(VectorRecord(vector=emb.vector, metadata=meta))
    return len(self._records)
```

**设计决策：只接受 list，不接受单个。** RAG 场景下永远是批量操作（一个文档切 50 个 chunk，一次性全部入库）。单条入库是罕见用例，不为此增加 API 复杂度。

**为什么只存 vector 不存 EmbeddingVector：** `EmbeddingVector` 带了 `model` 和 `dimension` 字段，但搜索不关心这些。省内存，且在换 embedding 模型后重建索引时必须清空全库——混用不同模型的向量没有任何意义。

### Step 3: search —— 搜索

```python
def search(self, query_vector: list[float], top_k: int = 5) -> list[SearchResult]:
    if not self._records:
        return []

    scored = [
        (self._cosine_similarity(query_vector, rec.vector), rec.metadata)
        for rec in self._records
    ]
    scored.sort(key=lambda x: x[0], reverse=True)

    return [
        SearchResult(score=round(score, 6), metadata=metadata)
        for score, metadata in scored[:top_k]
    ]
```

**线性扫描 → 排序 → 截取 top_k。** 简单但正确。

### Step 4: 余弦相似度

```python
@staticmethod
def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
```

**零向量保护：** `[0.0, 0.0, 0.0]` 除以 0 会炸。Zero vector 在真实 embedding 中不会出现（OpenAI 的向量不可能全零），但测试构造时可能遇到。防御性处理 0 成本很低。

### Step 5: 验证

```bash
pytest tests/ -q
# 90 passed in 1.92s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/rag/store.py` | 最高 | RAG 检索的核心——存和搜都在这里 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么用余弦相似度而不是欧氏距离？ | 不理解高维空间的维度灾难 |
| 2 | `add()` 为什么不接受单个向量？ | 不理解 RAG 的批量操作特性 |
| 3 | 换 embedding 模型后为什么必须清空 VectorStore 重建？ | 不理解不同模型的向量空间不兼容 |

---

## Tech Lead Review

### 优点

- **职责分离干净。** VectorStore 不知道 embedding 怎么来的、chunk 怎么切的——它只关心向量和相似度。这种"无知"是好的设计：换 OpenAI 为 BGE、换 fixed 为 recursive，VectorStore 一行不改。
- **metadata 透传。** 不定义 metadata 的 schema——那是调用方的业务逻辑。VectorStore 只是"把 metadata 存起来，搜索时原样返回"。少定义类型 = 少写迁移。

### 容易踩的坑

1. **top_k 太大没有收益。** 超过 10 以后，第 11 名的相似度通常已经很低。更大的 top_k 只是多传无用文档给 LLM，浪费 token。默认 5 是实践值。
2. **`round(score, 6)` 不是装饰。** 浮点运算会产生 `0.7071067811865476` 这样的值——技术上正确，但对调试和日志没用。6 位小数足够区分相似度差异。
3. **线性扫描的极限。** 10000 个 1536 维向量 = 1536 万次浮点乘法 = Python 里约 50ms。50000 个约 250ms。超过这个量级该上索引了。内存存储是过渡方案，不是最终方案。

### 本期 Debug 记录

无。本课是纯数据结构操作，没有外部依赖和异步逻辑。**最简单的代码往往出最少的 bug。**

---

## AI QA

### 测试覆盖分析

```
test_empty_store_returns_empty          ← 边界：空库
test_self_search_is_perfect_match       ← 核心：同向量 = 分 1.0
test_orthogonal_vectors_score_zero      ← 边界：正交向量 = 分 0.0
test_top_k_limits_results               ← 核心：限制返回数量
test_results_sorted_by_score_descending ← 核心：排序正确
test_metadata_roundtrips                ← 核心：metadata 不变
test_len_tracks_records                 ← 辅助：计数
test_batch_add_returns_count            ← 核心：返回值正确
test_length_mismatch_raises             ← 边界：输入校验
test_zero_vector_does_not_crash         ← 边界：除零保护
test_partial_match                      ← 核心：计算准确性
```

**11 个测试，0 个 mock。** 纯计算逻辑天然可测——不需要网络、不需要 fixture、不需要 patch。

### 没覆盖但不需要测的

- **1536 维真实向量：** 和 3 维的数学逻辑完全一样，只是数字更多。单元测试验证的是计算逻辑，不是数据规模。
- **并发写入：** 第一版没加锁，单线程场景不需要。上 FastAPI 时再加 `asyncio.Lock`。
- **top_k > 库内总数：** Python 的 `[:top_k]` 切片自动截断到列表长度，不会越界。

---

## Interview

### 面试题

**Q: 线上有 50 万个向量，用户抱怨搜索越来越慢。不改代码，不改外部依赖，有什么办法先扛住？**

想 3 分钟再往下翻。

---

**A:**

三个递进的优化思路：

1. **缩小搜索范围（最便宜）。** 用 metadata 做粗筛：比如按文档类别、时间范围先过滤，再在子集里做线性扫描。50 万 → 5 万，速度提 10 倍。不需要改 VectorStore 代码——调用方加 filter 逻辑即可。

2. **向量降维。** 如果用的是 1536 维，PCA 降到 256 维。每次比较的乘法量降到 1/6，速度提 6 倍。代价：召回率略微下降（约 1-2%）。生产环境常用这个技巧。

3. **上近似最近邻索引（ANN）。** 如 FAISS、Annoy。不比较全部 50 万个向量，而是先把空间分区，只在相近分区内搜索。O(n) → O(log n)。这是最终方案。

**面试官想听的：** 不是"加机器"，是"你理解什么操作占用了时间（乘法次数 × 向量数），以及有哪些不花钱的优化方向"。优化顺序：砍范围 → 降维度 → 换算法。绝不跳步。

---

## Git Commit

```bash
git add phoenix/rag/store.py tests/test_store.py bootcamp/13-vector-store.md
git commit -m "feat: add in-memory vector store with cosine similarity search

- VectorStore.add() for batch storage with metadata
- VectorStore.search() with top_k and cosine similarity
- Zero-vector guard to prevent division by zero
- 11 tests, 90 total, 1.92s"
```

---

*13 结束。14 是 RAG Pipeline —— 把 Chunker + Embedding + VectorStore + LLM 串成完整的检索增强生成链路。*
