# 11: Embedding — 文本转向量（Week 3 开始）

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 创建 `phoenix/rag` 模块，实现 EmbeddingProvider 抽象类 + OpenAI Embedding Provider |
| **预计耗时** | ~1.5h |
| **最终产出** | `embed = OpenAIEmbeddingProvider(...); vectors = embed.embed("hello")` |

---

## Architecture

### Embedding 是什么

```
"深圳是一个充满活力的城市"
        ↓  embedding model
[0.012, -0.034, 0.089, ..., 0.045]    ← 1536 个浮点数（text-embedding-3-small）
```

**含义相似的文本，向量距离更近。**

```
"深圳是一个充满活力的城市"  → vector_a
"深圳很有活力"              → vector_b    ← distance(a, b) ≈ 0.1（很近）
"今天天气不错"              → vector_c    ← distance(a, c) ≈ 0.7（很远）
```

RAG 的核心就是：把用户的 query 转成向量 → 在数据库中找最接近的文档向量 → 把文档喂给 LLM。

### 为什么和 LLM 模块结构一样

```
phoenix/llm/                    phoenix/rag/
    base.py    ← Provider 契约       base.py    ← EmbeddingProvider 契约
    types.py   ← 通用类型           types.py   ← EmbeddingVector, EmbeddingResult
    providers/                     providers/
        openai.py                       openai.py
```

**同样的分层、同样的命名、同样的设计思想。** 你学 Week 1-2 LLM 模块时建立的思维模型直接复用。

### 关键差异

| | LLM | Embedding |
|---|---|---|
| 输入 | 消息列表 | 字符串或字符串列表 |
| 输出 | 一段文字 | 一组浮点数（向量） |
| 用途 | 对话、生成 | 相似度搜索 |
| 维度 | 无 | 1536 或 3072 |

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/rag/__init__.py` | 新增 | rag 模块入口 |
| `phoenix/rag/types.py` | 新增 | `EmbeddingVector` + `EmbeddingResult` + `EmbeddingUsage` |
| `phoenix/rag/base.py` | 新增 | `EmbeddingProvider` 抽象类 |
| `phoenix/rag/providers/openai.py` | 新增 | OpenAI Embedding Provider |
| `tests/test_embedding.py` | 新增 | 6 个测试 |

### Step 1: 类型定义

```python
class EmbeddingVector(BaseModel):
    vector: list[float]      # 浮点数数组
    model: str               # 哪个模型生成的
    dimension: int           # 向量维度（1536 或 3072）
```

**为什么 `dimension` 单独存——** 因为 `len(vector)` 也能拿到，但显式存储让下游代码不依赖"向量长度等于维度"这个假设。将来换了模型维度变了，下游可以直接读 `dimension` 字段。

### Step 2: OpenAI Embedding Provider

```python
class OpenAIEmbeddingProvider(EmbeddingProvider):
    def embed(self, texts: str | list[str], model=None) -> EmbeddingResult:
        if isinstance(texts, str):
            texts = [texts]                # 统一成列表

        raw = self._client.embeddings.create(
            input=texts,                   # 支持批量（最多 2048 条）
            model=model or self.default_model,
        )

        return EmbeddingResult(
            embeddings=[EmbeddingVector(vector=d.embedding, ...) for d in raw.data],
            usage=EmbeddingUsage(prompt_tokens=raw.usage.prompt_tokens, ...),
        )
```

**跟 OpenAI Chat Provider 一样的模式：** `isinstance` 统一输入 → `_client.create()` → `build result`。你写 LLM Provider 时已经建立了这个肌肉记忆。

### Step 3: 验证

```bash
pytest tests/ -q
# 69 passed in 3.42s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/rag/base.py` | 最高 | RAG 模块的契约——和 LLM 的 BaseProvider 一样的职责 |
| `phoenix/rag/providers/openai.py` | 最高 | 同 OpenAI LLM Provider 模式，但输入输出更简单 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | `EmbeddingVector` 为什么要单独存 `dimension`？ | 不理解显式优于隐式的设计原则 |
| 2 | `embed()` 接受 `str | list[str]` 的设计原因？ | 不理解"批量"对 RAG 的意义（一次 embed 100 个文档） |
| 3 | Embedding 和 LLM 的模块结构为什么一样？ | 不理解设计模式复用 |

---

## Tech Lead Review

### 优点

- **Provider 模式成功复用。** `EmbeddingProvider` 和 `BaseProvider` 结构一致。新成员加入团队后，学会了 LLM Provider 的写法，直接就能写 Embedding Provider。
- **批量嵌入默认支持。** 接受 `list[str]` 不是 `str`，因为 RAG 场景永远在批量嵌入——一次处理 100 个文档块。每个文档单独调 API 会慢 100 倍。

### 容易踩的坑

1. **OpenAI 免费层有 RPM 限制。** `text-embedding-3-small` 每分钟 3000 个请求。处理 10000 个文档时很容易打满。需要加 rate limit——但不在这里加，在 Week 9 的上层服务里加。
2. **向量维度你改不了。** `text-embedding-3-small` 固定 1536 维，`text-embedding-3-large` 固定 3072 维。后面做 Vector Store 时，数据库的维度必须匹配。

---

## Git Commit

```bash
git add -A
git commit -m "feat: add RAG embedding module with OpenAI provider

- Create phoenix.rag module with EmbeddingProvider abstraction
- Implement OpenAIEmbeddingProvider (text-embedding-3-small/large)
- Support single and batch embedding with token usage tracking
- 6 tests, 69 total, 3.42s"
```

---

*11 结束。12 是文本切分 —— 如何把长文档切成可嵌入的小块。*
