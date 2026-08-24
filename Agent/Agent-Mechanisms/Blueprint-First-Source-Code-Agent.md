---
tags: [agent-mechanism, deterministic-workflow, source-code-agent, paper]
created: 2026-08-24
paper: "Blueprint First, Model Second: A Framework for Deterministic LLM Workflow"
arxiv: "2508.02721"
authors: "Libin Qiu, Yuhang Ye et al. (Alibaba Group)"
---

# 🗺️ Blueprint First, Model Second：确定性 LLM 工作流框架

> 📄 arXiv: [2508.02721](https://arxiv.org/abs/2508.02721) · 阿里巴巴 · 12 页
> 📎 PDF: [[../../../AI-Cluster/Papers/Workflow/Blueprint-First-Source-Code-Agent.pdf|本地 PDF]]

**TL;DR**：把"流程逻辑"从 LLM 手里拿走，写进**源代码级 Execution Blueprint**，由确定性引擎执行；LLM 只在蓝图指定节点被当作**有边界的工具**调用，永远无权决定工作流走向。

---

## 🎯 是什么？

一句话：**"LLM + code tools" → "code + LLM tool" 的主从关系反转。**

```mermaid
flowchart LR
    subgraph 传统Agent["传统 Agent（ReAct/ATLAS）"]
        A1[LLM 是决策者] --> A2["每步重新生成<br/>路径不可预测"]
    end
    subgraph SCA["Source Code Agent"]
        B1[专家编写<br/>Execution Blueprint<br/>（源代码）] --> B2[确定性引擎执行]
        B2 --> B3{"到决策点？"}
        B3 -- "代码可判" --> B4[代码分支<br/>100% 确定]
        B3 -- "需智能" --> B5[LLM 处理有界子任务<br/>输出经 schema 校验]
        B5 --> B2
    end
```

---

## ❓ 为什么？（Motivation）

LLM Agent 的**不确定性**三大来源，使其无法进入安全关键生产环境：

| 来源 | 表现 | 示例 |
|------|------|------|
| 语义歧义 | 同一句指令多种解读 | "检查退款资格" 各执行各异 |
| 概率决策 | 每一步都是采样 | 路径无法保证复现 |
| 误差累积 | 多步任务中漂移放大 | 第 2 步小错 → 级联失败 |

> 🔧 代价是真实存在的：阿里 Java OOM 诊断上线前，**每季度约 6 起**对生产司机执行 jmap 堆转储的事故。

---

## 🏗️ 怎样做？（框架架构）

### 五层架构

```mermaid
flowchart TB
    U[User-Defined Configuration<br/>可视化定义工作流/数据源/LLM约束] --> SDK[Componentized Agent SDK<br/>Knowledge-Base API · LLM API · MCP API]
    SDK --> CL[Control Layer<br/>会话管理 · 请求校验 · 历史维护 · SSE 流式返回]
    CL --> EX[Source Code Executor<br/>多语言运行时 · 资源治理 · 遥测 · 错误重试]
    EX --> SB[Sandbox Runtime<br/>隔离执行 · 依赖管理 · 网络/系统调用限制]
    SB -.->|LLM 仅作为工具| M[(LLM)]
    SB -.-> T[(MCP Tools)]
    SB -.-> K[(Knowledge Base)]
```

### 核心机制

**1. Execution Blueprint = 源代码（Python/Node/Java）**

```python
# 关键分支：代码决定路径，LLM 不参与路由
if jstat_result.old_gen_usage > 0.9:
    heap_dump = execute_tool("jmap", pid=process_id)
    prompt = build_heap_analysis_prompt(heap_dump)   # LLM 只做分内事
    analysis = run_llm(session_id, prompt)
else:
    prompt = build_gc_analysis_prompt(jstat_result)
    analysis = run_llm(session_id, prompt)
```

**2. 显式状态 + 程序化约束（消除违规的关键）**

```python
# "不重复餐厅"：prompt 说了不算，set-membership check 说了算
used_restaurants = set()
def select_restaurant(city, cuisine):
    candidates = search_restaurants(city, cuisine)
    available = [r for r in candidates if r.id not in used_restaurants]
    if not available: raise NoValidOptionError()
    selected = llm_choose(available)          # LLM 只在合法集合内挑
    used_restaurants.add(selected.id)
    return selected
```

**3. 前置/后置条件（precondition/postcondition）守门**

```python
@precondition(lambda ctx: not ctx["lb_api"].is_in_pool(ctx["target_host"]))
def jmap_heap_dump(ctx):
    ...  # 机器已摘流才允许堆转储 —— 上线后事故 6/季 → 0
```

**4. 组合工具（Composite Tools）降决策点**
- 传统：`check_stock() → get_price() → apply_discount()`（3 次 LLM 决策）
- SCA：`process_return_request(item_id, user_id)` 单次调用
- 零售案例：工具调用 **11 → 2 次（-81.8%）**

**5. 降低编写门槛**
- NL 描述 → LLM 生成 scaffold 代码
- Few-shot 案例库（IT 运维/客服等模板）
- 实测：HR 请假流 87 行 / 崩溃分诊 290 行 / Java OOM 332 行；**53 个工作流 90% 在 5 轮人机对话内收敛**

---

## 📊 什么样的结果？

### 主结果：TravelPlanner（1000 任务，Claude-Sonnet-4）

| 方法 | Final Pass↑ | Commonsense Micro↑ | Commonsense Macro↑ | Steps↓ |
|------|:---:|:---:|:---:|:---:|
| ReAct | 10.40 | 75.26 | 16.50 | 14.0±0.8 |
| ReAct+Reflexion | 9.13 | 71.84 | 13.67 | 16.1±0.9 |
| PMC | 12.12 | 73.89 | 15.59 | – |
| ATLAS（SOTA） | 18.00 | 78.88 | 31.00 | – |
| **SCA** | **35.56** | **92.71** | **54.44** | **10.2±0.7** |

**约束违规 11 vs ATLAS 275（-96.0%）**；4 类约束**零违规**（重复餐厅/最少住宿/信息不全/超出现居城市）。

### 关键归因实验（Table II 消融）

给基线注入**相同约束知识**（system prompt），SCA 仍领先最好基线 **+12.7 分**（McNemar p<0.01）：

> 💡 **"知道规则" ≠ "结构上无法违反规则"** —— 优势来自确定性执行，而非更丰富的约束描述。

### 复杂度与可扩展性

```mermaid
xychart-beta
    title "任务越复杂，SCA 优势越大（vs ATLAS）"
    x-axis ["3天行程", "5天行程", "7天行程"]
    bar ["52.1 vs 22.3 (+133.6%)"]
    bar ["38.7 vs 15.2 (+154.6%)"]
    bar ["24.6 vs 7.8 (+215.4%)"]
```

跨模型泛化：GPT-5.2 / Claude-Sonnet-4 / Gemini-2.5-Pro 全部受益（+5.0 ~ +18.5 分）。

### 生产部署（两个真实事故诊断流）

| 指标 | Java OOM | Android 崩溃分诊 |
|------|:---:|:---:|
| 吞吐量 | ~40 集群/周 | ~800 集群/天 |
| MTTR（预警→草稿工单） | 30 min → **5 min** | 4 h → **8 min** |
| 每事故 LLM 调用 | 2 | 2 |
| 不安全操作 | 6/季 → **0** | — |
| 误报率 | — | 30% → **8%** |
| 草稿直接采纳 | ~60% | 正确路由 ~85% |

> 🔍 可调试性红利：结构假设破裂时，引擎在**具名节点**停机并给出局部化违规——自由 Agent 只会"自信地给错答案"。

---

## ⚖️ 适用边界（论文自己承认的）

| 适合 | 不适合 |
|------|--------|
| 流程稳定、约束密集（运维诊断/合规审计/安全关键） | 开放式、快速演化的 ad-hoc 问题 |
| ALFWorld 类固定动作模板（97.0% 一次通过） | ScienceWorld 中需要**发现**的任务族（植物生长/遗传学，双方都会失败） |

> 📌 论文核心主张：**收益与"流程良定义程度"成正比**。

---

## 🔗 与相关机制/概念对照

| 对照对象 | 关系 |
|----------|------|
| [[Dynamic-Workflow-Mechanism\|Claude Code Ultracode]] | 同为代码 DSL 编排 DAG，但 Ultracode 由**主 Agent 运行时生成**，节点仍是自由 agent；SCA 蓝图是**专家预编写**、节点是 LLM 有界调用 |
| CodeAct | 互补非竞争：CodeAct 改进"单个动作如何表达"（执行层），SCA 固定"控制流"（编排层）——可组合：蓝图管路径 + CodeAct 处理节点内开放合成 |
| Plan-and-Solve | 计划仍是 LLM 生成（继承不确定性）；SCA 计划是专家编码的确定性控制流 |
| ReAct / Reflexion / ATLAS | 均依赖 prompt 约束遵循 → 概率性违规；SCA 用 `raise ValidationError()` 级代码检查 → 不可绕过 |
| Chain-of-Code / Logic-LM | 用代码做**推理步骤**分解/验证；SCA 把代码延伸到**整个工作流** |

---

## 💡 对我们的启示

1. **Hermes/pi 侧**：pi 的 agent-harness 天然是"代码编排 + 节点 LLM"的形态（TS DSL）；SCA 验证了这条路线的生产价值——可把论文的 precondition/postcondition/composite-tool 三件套作为 harness 增强点。
2. **评估方法论**：Table II 的约束注入消融是回答"架构贡献还是知识贡献"的标准做法，做我们 vLLM/算子相关报告时可借鉴。
3. **落地排序**：优先在"流程良定义"场景（如 GPU 诊断 runbook、vLLM 适配 swai_ut 流水线）做 blueprint 化试点——这正是用户场景匹配的目标品类。

## 🔗 相关链接

- [[MOC|Agent Mechanisms MOC]]
- [[Dynamic-Workflow-Mechanism]]
- [[Subagent-Mechanism]]
- [[Agent-Teams-Mechanism]]
