---
tags: [type/moc, domain/agent/claude-code, domain/agent/mechanism]
created: 2026-07-07
---

# 🧩 Claude Code Agent Mechanisms - Map of Content

📖 分析基于 `@anthropic-ai/claude-code` v2.1.175 的 SDK 类型定义 (`sdk-tools.d.ts`) 和 CHANGELOG.md（4700+ 行版本记录）。

> ⚙️ 核心引擎为原生编译二进制 (PE32+)，源码不可直接阅读，以下分析通过类型接口 + 版本变更日志重建架构。

---

## Mechanism Notes

| 机制 | 核心工具 | 文件 | 引入版本 |
|------|----------|------|----------|
| 🧩 **Subagent** | `Agent` tool, `SendMessage` | [[Subagent-Mechanism]] | 早期内置 |
| 🏭 **Dynamic Workflow (Ultracode)** | `Workflow` tool, DSL | [[Dynamic-Workflow-Mechanism]] | v2.1.154 |
| 👥 **Agent Teams** | `Agent(name)`, implicit team | [[Agent-Teams-Mechanism]] | v2.1.32 (research preview) |
| 🧬 **Skill 自动发现/演化** | Voyager/EXIF/EvoSkill/CoEvoSkills | [[Agent-Skill-Discovery-Papers]] | 论文综述 |
| 🔄 **时空可组合性（Cordis）** | revertible effects + reactive coeffects | [[Cordis-Spatiotemporal-Composability]] | 北大+DeepSeek 论文 |

---

## 📚 相关论文笔记（外部机制研究）

| 论文 | 核心思想 | 对照机制 |
|------|----------|----------|
| [A Survey on Agent Workflow](Agent-Workflow-Survey.md) | Agent Workflow 三层架构、五种工作流模式、四类优化策略、内外双维安全、标准化缺失 | [[Dynamic-Workflow-Mechanism]]（预定义脚本范式 vs 动态规划范式） |

---

## Architecture Overview

```
                    Claude Code Runtime (Native Binary)
                                │
          ┌─────────────────────┼─────────────────────┐
          ▼                     ▼                     ▼
   ┌──────────┐        ┌──────────────┐      ┌──────────────┐
   │ Subagent │        │   Workflow   │      │  Agent Teams │
   │          │        │  (Ultracode) │      │              │
   │ Agent()  │        │ Workflow()   │      │  Agent(name) │
   │ SendMsg  │        │ agent/paral  │      │  SendMessage │
   │          │        │ pipeline/    │      │  跨进程通信  │
   │ 独立任务  │        │ phase DSL    │      │  协作团队    │
   └──────────┘        └──────────────┘      └──────────────┘
        │                    │                      │
        └────────────────────┴──────────────────────┘
                           │
                    ┌──────┴──────┐
                    │   Runtime   │
                    │  Scheduler  │
                    └─────────────┘
```

### 三者区别

| 维度 | 🧩 Subagent | 🏭 Dynamic Workflow | 👥 Agent Teams |
|------|----------|-----------------|-------------|
| 用途 | 独立子任务 | 大规模编排 (tens to hundreds) | 多 agent 协作 (小组) |
| DSL | 无 | agent/parallel/pipeline/phase | 无 |
| 通信 | SendMessage | 自动管道 (pipeline) | SendMessage (跨进程/socket) |
| 隔离 | 可选 worktree | 可选 worktree | 独立进程/会话 |
| 恢复 | 自动背景恢复 | resumeFromRunId + 脚本缓存 | SendMessage 唤醒 |
| 状态 | 稳定 | 稳定 | Research preview |

---

## 跨框架机制：Hermes Kanban

| 机制 | 核心 | 文件 | 分析基础 |
|------|------|------|----------|
| 📋 **Hermes Kanban** | SQLite 看板 + LLM 任务分解 + Swarm 协作 | [[Hermes-Kanban-Mechanism]] | NousResearch/hermes-agent main `fa83af3f9` |

> Hermes Kanban 与 Claude Code 的 Agent 机制思路不同：Claude Code 用原生 SDK 类型定义驱动（编译二进制），Hermes 用 Python 实现 + SQLite 状态机驱动。两者都实现了"Agent 编排 + 确定性执行"的分层，但 Hermes 的看板模型天然支持持久化、断点恢复和多 Profile 协作。

---

## Cross-References

- [[../../AI-Cluster/Papers/Papers-Agentic-RL-MOC|Agent RL Papers]]
- [[../../AI-Cluster/AI-Cluster|AI Cluster Home]]

---

## 跨框架机制：Pi Agent

| 机制 | 核心工具 | 文件 | 特点 |
|------|----------|------|------|
| 🔁 **Pi-to-Pi（对等通信）** | `coms_*` / `coms_net_*` | [[Pi-to-Pi-Mechanism]] | 两个对等 agent 双向直聊，无 orchestrator（Unix socket / HTTP-SSE hub） |
