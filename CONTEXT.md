# Project Phoenix Context

## 项目定位

企业级 AI 工程平台，用于 AI Engineer 面试 Portfolio。

## 技术选型

- Python 3.12+
- Pydantic v2 (配置/数据模型)
- httpx (async HTTP)
- pytest + pytest-asyncio (测试)
- ruff (lint/format)
- mypy (type check)
- Docker + docker-compose
- GitHub Actions (CI/CD)

## 架构

```
phoenix/
├── config/     # 配置管理 (pydantic-settings)
├── llm/        # 多 Provider LLM 抽象层
├── rag/        # RAG 引擎
├── agent/      # Agent 框架
├── eval/       # 评估框架
└── apps/       # 应用层 (code review, test gen)
```

## 12 周路线图

- Week 1-4: LLM 抽象层 + RAG → AI Application Engineer
- Week 5-8: Agent + Evaluation → AI Engineer
- Week 9-12: 生产化 + 平台化 → Senior AI QA / Platform Engineer

## 开发环境

- 目录: /Users/nancy/Documents/project/project-phoenix
- Python: 3.12+
- 虚拟环境: .venv/
