# 12: 文本切分 Chunking

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 实现文本切分器，将长文档智能拆成适合 embedding 的小块 |
| **预计耗时** | ~1.5h |
| **最终产出** | `chunker.split(long_text)` — 三种策略，带重叠 |

---

## Architecture

### 为什么需要切分

```
文档（10000 字）
    │  embedding model
    ▼
[0.012, ..., 0.045]   ← 一个向量？不行。

原因：
1. Embedding 模型有最大输入限制（8192 token）
2. 10000 字的文档一个向量无法精确表达——"退货政策"和"包邮政策"被平均成一个模糊点
3. 用户问"怎么退货"，你需要的只是"退货政策"那一段，不是整本书
```

**所以要把文档切成小块，每个小块独立 embedding。**

### 三种策略

```
fixed:    |=====|=====|=====|  ← 固定字数切，简单粗暴
          重叠: |===↓==|===↓=|  ← overlap 保证跨边界信息不丢失

sentence: 第一句。|第二句？|第三句！|  ← 在标点处切，再合并到 chunk_size

recursive: \n\n → \n → 。 → . → 空格 → 字符  ← 从大到小尝试分隔符
```

**Recursive 是默认策略——因为混合内容（中英文、代码块、表格）不可能用一种分隔符搞定。**

### 重叠的意义

```
无重叠：chunk 1: "...可以 7 天无理由退货"  chunk 2: "退款在 3 个工作日内到账"
有重叠：chunk 1: "...可以 7 天无理由退货"  chunk 2: "无理由退货。退款在 3 个工作日内到账"
                                              ↑
                                         重叠部分保证了上下文连续性
```

用户问"退货后多久退款"，无重叠的 chunk 2 从"退款在 3 天"开始，丢失了"退货"这个关键上下文。有重叠就保留了。

---

## Implementation

### 文件变更清单

| 文件 | 操作 | 原因 |
|------|------|------|
| `phoenix/rag/chunker.py` | 新增 | 三种切分策略 + 句子合并 |
| `tests/test_chunker.py` | 新增 | 10 个测试 |

### Step 1: Recursive 策略（默认）

```python
def _recursive_split(self, text):
    # 1. 段落级：按双换行切
    paragraphs = text.split("\n\n")

    # 2. 行级：长段落按单换行切
    if len(para) > self.chunk_size:
        para.split("\n")

    # 3. 句子级：长行按标点切
    if len(line) > self.chunk_size:
        _split_by_sentences(line)

    # 4. 合并：小句拼成 chunk_size 大小的块
    _merge_sentences(sentences)
```

**四层降级：段落→行→句子→强制切分。** 每层只处理"当前粒度下还太长"的内容，短的一律不拆。

### Step 2: Fixed 策略 + 防止无限循环

```python
def _fixed_split(self, text):
    start = 0
    while start < len(text):
        end = min(start + self.chunk_size, len(text))
        chunks.append(text[start:end].strip())
        next_start = end - self.overlap
        if next_start <= start:   # ← 防无限循环
            break
        start = next_start
```

**这是今天实际 debug 得到的教训：** 当剩余文本不到 `chunk_size - overlap` 时，`start = end - overlap` 会让 `start` 不再前进。必须加 `next_start <= start → break`。

### Step 3: 验证

```bash
pytest tests/ -q
# 79 passed in 19.49s
```

---

## 今日核心文件

| 文件 | 权重 | 为什么 |
|------|------|--------|
| `phoenix/rag/chunker.py` | 最高 | RAG 里唯一的切分逻辑——选错策略直接影响检索质量 |

**必须能回答的 3 个问题：**

| # | 问题 | 答不出来说明 |
|---|------|------------|
| 1 | 为什么要把长文档切成小块？ | 不理解 embedding 的输入限制和检索精度 |
| 2 | overlap 解决什么问题？ | 不理解上下文丢失 |
| 3 | recursive 策略的降级顺序（\n\n → \n → 。→ 强制）为什么这样排？ | 不理解"尽量保持语义完整"的切分原则 |

---

## Tech Lead Review

### 优点

- **三层降级切分合理。** 不会对短文本过度切割——如果一句话就 50 字且不超过 chunk_size，它不会被拆开。保持语义完整性优先。
- **_merge_sentences 做了"填满 chunk_size"。** 不是"每个句子一个 chunk"——那样很多 chunk 只有 10 个字。而是把小句合并填到接近 chunk_size，减少总 chunk 数，节省 embedding 调用数。

### 容易踩的坑

1. **chunk_size 不能凭空选。** 太小（<100）→ 语义碎片化，太大（>1000）→ 超出 embedding 模型的注意力窗口。500 是经过大量实践验证的平衡值。
2. **overlap 不能当 back button。** 今天修的无限循环 bug 本质就是 overlap 让 start 指针倒车了。overlap 的正确实现是"前进量 = chunk_size - overlap"，而不是用 overlap 去减。

### 本期 Debug 记录

**Bug:** `_fixed_split` 在 overlap > 剩余长度时导致无限循环。
**根因:** `start = end - overlap` 把 start 推回到之前的位置。
**修复:** `next_start <= start → break`。
**教训:** overlap 的边界条件要先手算一轮验证，不要写完就跑。

---

## Git Commit

```bash
git add -A
git commit -m "feat: add text chunker with fixed, sentence, and recursive strategies

- Implement recursive split with paragraph→line→sentence fallback
- Support overlap for context continuity across chunk boundaries
- Fix infinite loop in _fixed_split when overlap exceeds remaining text
- 10 tests, 79 total, 19.49s"
```

---

*12 结束。13 是 Vector Store —— 把切好的文本块存进向量数据库，实现相似度搜索。*
