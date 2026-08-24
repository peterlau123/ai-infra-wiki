---
tags: [index, moc, claude-code, agent-mechanisms]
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

## 📚 相关论文笔记（外部机制研究）

| 论文 | 核心思想 | 对照机制 |
|------|----------|----------|
| 🗺️ [Blueprint First, Model Second (arXiv 2508.02721)](Blueprint-First-Source-Code-Agent.md) | 工作流逻辑写成源代码蓝图，LLM 只在有界节点被调用 | 对照 Ultracode：同为代码 DSL 编排，但 SCA 蓝图是专家预编写、LLM 永不决策路径 |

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

## Cross-References

- [[../../AI-Cluster/Papers/Papers-Agentic-RL-MOC|Agent RL Papers]]
- [[../../AI-Cluster/AI-Cluster|AI Cluster Home]]
