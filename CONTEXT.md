# Project Phoenix Context

## 项目定位

企业级 AI 工程平台，用于 AI Engineer 面试 Portfolio。

## 技术选型

- Python 3.12+ (brew install python@3.12)
- Pydantic v2 (配置/数据模型)
- httpx (async HTTP)
- pytest + pytest-asyncio (测试)
- ruff (lint/format)
- mypy (type check)

## 当前架构

```
phoenix/
├── config/settings.py           # 配置管理 (pydantic-settings)
├── llm/
│   ├── types.py                 # LLMRequest, LLMResponse, Message, StreamChunk...
│   ├── base.py                  # Provider 抽象 + sync/async retry
│   ├── errors.py                # PhoenixError 统一异常
│   ├── registry.py              # create_provider() 工厂
│   ├── cost.py                  # 成本计算 + CostTracker + estimate_tokens
│   ├── facade.py                # LLM 门面 (from phoenix import LLM)
│   └── providers/
│       ├── openai.py            # OpenAI + Async + Streaming
│       └── anthropic.py         # Anthropic + Async + Streaming
├── rag/
│   ├── types.py                 # EmbeddingVector, EmbeddingResult
│   ├── base.py                  # EmbeddingProvider 抽象
│   ├── chunker.py               # 文本切分 (fixed/sentence/recursive)
│   └── providers/
│       └── openai.py            # OpenAI embedding
├── agent/
├── eval/
└── apps/

tests/
├── test_openai_provider.py
├── test_anthropic_provider.py
├── test_registry.py
├── test_retry.py
├── test_streaming.py
├── test_cost.py
├── test_embedding.py
└── test_chunker.py

examples/
└── demo.py                      # 5 个可运行 Demo
```

## 当前进度

```
Week 1 (完成)
01  项目初始化 + Settings + 类型系统        ✅
02  BaseProvider + OpenAI Provider         ✅
03  Anthropic Provider + Registry 工厂     ✅
04  单元测试专题 (Mock SDK)                ✅
05  错误处理 + 指数退避重试                ✅
06  Token 计数 + 成本追踪                  ✅
07  LLM Facade + Demo (Week 1 收尾)       ✅

Week 2 (完成)
08  Streaming 支持                         ✅
09  Async 异步改造                         ✅
10  SDK 异常统一 + 配置化 Retry            ✅

Week 3 (进行中)
11  Embedding (文本 → 向量)               ✅
12  Chunking (文本切分)                    ✅
13  Vector Store (向量存储 + 相似搜索)     ← 下一步
14  RAG Pipeline (检索 → 增强 → 生成)
```

## 测试：79 passed, ~19s

## 当前 Provider 配置

- deepseek: 默认 Provider（用户购买了 token）
- openai: Settings 已配置
- anthropic: 代码完备，API key 未配置

## 开发环境

- 目录: /Users/nancy/Documents/project/project-phoenix
- Python: 3.12+ (/opt/homebrew/bin/python3.12)
- 虚拟环境: .venv/
- 激活: source .venv/bin/activate

## 课程文件

bootcamp/ 目录，序号命名：
- 01~07: Week 1
- 08~10: Week 2
- 11~12: Week 3 (进行中)
- qa-log.md: 所有 Q&A 记录

## 用户偏好

- DeepSeek 为主要 provider
- 教材风格: 15% 理论 + 85% 实践，不教基础 Python/Git/pytest
- 每课格式: Objective → Architecture → Implementation → Tech Lead Review → AI QA → Interview → Git Commit
- 每次新对话开始前先读 qa-log.md 了解近期学习脉络
