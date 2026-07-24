# 23: AI 测试的 CI/CD 质量门

---

## Objective

| 项目 | 内容 |
|------|------|
| **今天完成什么** | 先理解 CI/CD 是什么、怎么做的，再理解 AI 测试如何嵌入 CI/CD |
| **代码量** | 0 行 |
| **核心产出** | CI/CD 基础认知 + AI 质量门分层策略 |

---

## Part 1：CI/CD 是什么

### 你现在的流程 vs CI/CD 流程

```
你现在的流程（手动）：
  开发写完代码 → 发邮件/IM 通知你 → 你拉代码 → 手动跑 pytest → 看结果 → 报告 bug
                                                              ↑
                                                         人手动触发

CI/CD 流程（自动）：
  开发写完代码 → git push → CI 自动触发 → 自动跑 pytest → 自动报告结果
                                    ↑                    ↑
                               代码推送触发           失败自动通知
```

**CI/CD 就是把"人手动做的事"变成"机器自动做的事"。** 你不是没做过 CI/CD——你每天手动跑 pytest 就是 CI 里"test"这一步。只是没有机器帮你自动触发。

### 核心概念

```
CI = Continuous Integration（持续集成）
     代码一提交，自动构建 + 自动测试
     目的：早发现 bug，不等人工提测

CD = Continuous Delivery / Deployment（持续交付/部署）
     测试通过后，自动部署到测试环境/生产环境
     目的：减少人工操作，加速发布
```

**CI 是你最该关心的部分——自动测试就在这里。CD 是运维的活。**

### Pipeline 长什么样

```
一次 git push 触发一个 pipeline（流水线），由若干个 stage（阶段）组成：

  git push
    │
    ▼
  Stage 1: Build        ← 安装依赖、编译
    │
    ▼
  Stage 2: Lint         ← 代码风格检查（ruff）
    │
    ▼
  Stage 3: Type Check   ← 类型检查（mypy）
    │
    ▼
  Stage 4: Unit Test    ← 单元测试（pytest）
    │
    ▼
  Stage 5: Integration  ← 集成测试
    │
    ▼
  Stage 6: Deploy       ← 部署（只有 main 分支才触发）

规则：
  - 每个 stage 串行执行（上个过了才走下个）
  - 任何一个 stage 失败 → 整个 pipeline 失败 → 通知对应的人
  - Stage 4 就是你的 pytest 用例——————————————————你最熟悉的
```

---

## Part 2：用什么工具

### 三类工具

| 工具 | 谁在用 | 特点 |
|------|--------|------|
| **GitHub Actions** | 中小公司、开源项目 | 和 GitHub 深度绑定，配置简单，免费额度够用 |
| **GitLab CI** | 中大型公司、自建 GitLab 的 | 功能强大，支持自托管 Runner |
| **Jenkins** | 传统企业、金融保险 | 最老牌，最灵活，但配置最复杂 |

**如果你是 QA，你不需要搭建这些——运维负责。你需要知道的是：怎么把你的测试用例配置进去。**

### 配置文件长什么样（以 GitHub Actions 为例）

```yaml
# .github/workflows/test.yml  ← 放在仓库的特定目录下

name: Run Tests                    # pipeline 名称

on:                                # 什么时候触发
  push:                            # 任意分支 push 时
  pull_request:                    # 有人发 PR 时
    branches: [main]               # PR 目标是 main 分支时

jobs:                              # 要执行什么
  test:                            # 一个叫 "test" 的 job
    runs-on: ubuntu-latest         # 运行在什么机器上
    steps:                         # 具体步骤
      - uses: actions/checkout@v4  # ① 拉代码
      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"   # ② 装 Python
      - name: Install deps
        run: pip install -e ".[dev]"  # ③ 装依赖
      - name: Run tests
        run: pytest tests/ -q       # ④ 跑测试 ← 你的用例在这一步
      - name: Upload results
        if: always()                # 即使失败也上传
        uses: actions/upload-artifact@v4
        with:
          name: test-results
          path: test-results.xml    # ⑤ 保存测试报告
```

**④ 就是你的 pytest。剩下的 ①②③⑤ 运维帮你配好，你只需要确保 `pytest tests/ -q` 这个命令是对的。**

---

## Part 3：测试怎么嵌入 CI

### 你作为 QA 要关心的事

```
运维负责：
  ✅ 装 Python/Runner/机器环境
  ✅ 配置触发规则（push/PR/tag）
  ✅ 配置通知（Slack/钉钉/邮件）
  ✅ 配置部署流程

你负责：
  ✅ 测试用例能正常跑（pytest 0 失败）
  ✅ 测试结果能看懂（失败信息够详细，不需要复现）
  ✅ 跑得够快（不要一条用例跑 30 分钟）
  ✅ 结果稳定（同样的代码每次跑结果一致）
```

### 测试结果怎么呈现

```
传统方式（你现在做的）：
  跑完 → 看终端输出 → 手动记录结果

CI 方式：
  跑完 → CI 系统自动收集 → 生成 Dashboard

  GitHub Actions 示例：
    ✅ 94 passed, 2 skipped in 45s
    ❌ 1 failed: test_return_policy.py::test_return_window

  PR 页面上会显示：
    ❌ CI / test (failure)     ← 红叉
    点击展开 → 看到具体哪条用例挂了 + 失败信息
```

---

## Part 4：AI 测试的特殊性

### 传统 CI vs AI CI

```
传统 CI：
  git push → lint → type check → unit test → build → deploy
  每一步都是二进制结果：pass/fail
  全部跑完 < 5 分钟

AI CI：
  git push → lint → type check → unit test → AI unit test → AI E2E test → build
                                                              ↑
                                                    这一步要调 LLM API，花钱，慢
```

**核心矛盾：AI 测试需要调 LLM API → 花钱 + 慢 → 不能像传统测试那样每次 commit 全跑。**

### 分层执行

```
Layer 1: 每次 commit（免费，<10s）
  ├─ chunker 切分正确性
  ├─ store 搜索结果正确性
  ├─ Agent 循环消息结构正确性
  └─ RecordingExecutor 记录正确性
  → 141 个单元测试（不调 API）

Layer 2: 每次 PR（mock LLM，<30s，免费）
  ├─ RAG 测试用例（harness，mock 回答）
  ├─ Agent 行为用例（mock tool_calls）
  └─ EvalJudge/Metrics 用例（mock judge 评分）
  → tests/portfolio/ 的 13 条用例

Layer 3: 每次 release（真实 LLM，~2min，<¥2）
  ├─ 5 条金丝雀 E2E 用例（真实 LLM + 真实 judge）
  ├─ faithfulness 回归检查
  └─ context_relevance 回归检查
```

### 为什么这样分（成本计算）

```
一次真实 LLM 调用 ≈ ¥0.01
一次真实 judge 评分 ≈ ¥0.02
一条 E2E 用例（LLM + judge）≈ ¥0.03

如果 50 条 E2E 每次 commit 跑：
  每天 10 次 commit × 50 条 × ¥0.03 = ¥15/天 = ¥450/月  ← 太贵

如果只跑 Layer 1-2（免费）+ Layer 3 只在 release 时跑：
  Layer 1-2: ¥0/天
  Layer 3: 每月 2 次 release × 5 条 × ¥0.03 = ¥0.3/月  ← 几乎免费
```

---

## Part 5：AI 质量门规则

### 三层决策

```
Layer 1 失败 → BLOCK PR（代码逻辑错误，零容忍）
Layer 2 失败 → BLOCK PR（mock 测试结果确定，无借口）
Layer 3 结果 → 不阻塞，生成报告
  faithfulness < 0.5  → BLOCK（LLM 在大量编造）
  相比上次下降 >20%  → BLOCK（大退步）
  其他              → WARNING（人工 review）
```

### 发布决策矩阵

```
所有 Layer 1 通过  ────────→ 可以合 PR
所有 Layer 2 通过  ────────→ 可以合 PR
Layer 3 全部通过   ────────→ 可以发布
Layer 3 WARNING   ────────→ 可以发布，但必须有 issue 跟踪
Layer 3 BLOCK     ────────→ 不能发布，必须修
Layer 3 趋势下降   ────────→ 不能发布，需要 review
```

**不是自动化判断"好/不好"——是自动化收集证据，人来做最终决策。**

---

## 你面试时怎么说

**Q: 你怎么设计 AI 系统的 CI/CD？**

> "分三层。第一二层每次 PR 跑，不调 API，免费，结果确定，直接阻塞不合的 PR。
> 第三层只在 release 前跑，调真实 LLM，用 LLM-as-Judge 打分。
> 第三层不阻塞——因为 LLM 有随机性——但有底线：低于 0.5 或比上次降 20% 直接拦。
> 这个分层把 AI 测试的成本从 ¥450/月压到 ¥0.3/月，同时没有牺牲质量保障。"

---

*23 结束。24 是最后一课 —— 模拟面试。*
