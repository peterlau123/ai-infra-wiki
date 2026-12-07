---
tags:
  - hermes-agent
  - kanban
  - architecture
  - agent-orchestration
  - source-analysis
created: 2026-08-13
source: NousResearch/hermes-agent (main branch, commit fa83af3f9)
---

# Hermes Kanban 实现机制分析

**源码版本**: hermes-agent main `fa83af3f9` | **核心代码量**: ~24,000 行 Python

## 一句话核心

> Hermes Kanban 是一套基于 SQLite 的 **Agent 任务编排看板**：上层用 LLM 做任务分解与路由，中层用看板状态机驱动调度，底层用确定性工具链执行，三者通过 Artifact（JSON 文件 / SQLite 行）解耦，实现多 Profile 协作、断点恢复、故障隔离。

## 架构总览

```
用户 / slash 命令 / 飞书消息
        │
        ▼
┌──────────────────────────────────┐
│  CLI 层 (kanban.py 3400行)       │  ← hermes kanban add/list/complete...
│  + Slash 命令 / Dashboard        │
├──────────────────────────────────┤
│  智能编排层                       │
│  ├─ decompose (468行)  任务分解  │  ← LLM 将 triage 任务拆为子任务图
│  ├─ specify (264行)    任务细化  │  ← LLM 收紧任务描述
│  └─ swarm (390行)      群体协作  │  ← 创建并行 worker + verifier + synthesizer
├──────────────────────────────────┤
│  数据层 (kanban_db.py 11338行)   │  ← SQLite WAL + CAS 并发控制
│  tasks / task_links / comments   │
│  / events / boards / subs        │
├──────────────────────────────────┤
│  调度层 (kanban_watchers.py 1547行)│  ← Gateway 内嵌 dispatcher 轮询
│  claim → spawn worker → monitor  │
│  → reclaim / complete / block    │
├──────────────────────────────────┤
│  执行层 (kanban_tools.py 2476行) │  ← Worker 进程内的 tool-call 接口
│  kanban_complete / block /       │
│  heartbeat / comment             │
├──────────────────────────────────┤
│  安全层 (kanban_stop.py 108行)   │  ← Worker 未调 terminal tool 就退出时注入 nudge
└──────────────────────────────────┘
```

## 核心数据模型

### 任务状态机

```
triage → todo → ready → running → review → done
                     │          │          │
                     │          └─ blocked │
                     │                │    │
                     │                └─→ triage (block loop breaker)
                     └─→ archived
```

| 状态 | 含义 | 进入条件 |
|---|---|---|
| `triage` | 刚创建，待 LLM 分解/细化 | 用户创建任务 |
| `todo` | 已细化，等待依赖满足 | decompose/specify 完成 |
| `ready` | 依赖已满足，可被 dispatcher 认领 | 父任务全部 done |
| `running` | Worker 正在执行 | dispatcher claim 成功 |
| `blocked` | 需要人工介入或依赖外部 | worker 调 `kanban_block` |
| `review` | 待审查 | worker 调 `kanban_complete` 带 review 标记 |
| `done` | 完成 | `kanban_complete` |
| `archived` | 归档 | 手动/自动 |

### Block 类型（区分"为什么卡住"）

| 类型 | 含义 | 路由 |
|---|---|---|
| `dependency` | 等另一个任务完成 | → `todo`（自动 gating） |
| `needs_input` | 需要人回答问题 | → `blocked`（人工） |
| `capability` | 能力边界（无法执行） | → `blocked`（人工） |
| `transient` | 临时故障，可重试 | → `blocked`（cron 可 unblock） |

> **Block loop breaker**：同一任务被 block→unblock→re-block 超过 `BLOCK_RECURRENCE_LIMIT`（默认 2）次后，直接升级到 `triage`，打破无限循环。

### SQLite 表结构

| 表 | 用途 |
|---|---|
| `tasks` | 核心任务表（id, title, body, status, assignee, tenant, workspace_kind, branch_name, claim_lock, claim_expires, worker_pid...） |
| `task_links` | 父子依赖关系（DAG） |
| `task_comments` | 结构化评论（Swarm blackboard 也用此表） |
| `task_events` | 生命周期事件流（claimed/completed/blocked/crashed...） |
| `kanban_notify_subs` | 通知订阅（platform/chat_id/thread_id → task_id） |

### 多 Board（项目隔离）

```
~/.hermes/
├── kanban.db              ← default board（向后兼容）
├── kanban/
│   ├── boards/
│   │   ├── default/       ← 同上
│   │   ├── project-a/     ← 独立 kanban.db
│   │   └── project-b/
│   ├── workspaces/       ← git worktree / scratch 目录
│   └── logs/             ← worker 运行日志
```

Board 解析优先级：`--board` 参数 > `HERMES_KANBAN_BOARD` 环境变量 > `kanban/current` 文件 > `default`

## 关键机制

### 1. 任务分解（Decompose）

**流程**：triage 任务 → LLM 分析 → 输出 JSON 任务图 → 原子写入子任务 + 父子链接 → root `triage→todo`

**LLM Prompt 设计要点**：
- 给 LLM 看可用 Profile 列表（名称+描述），让它选最匹配的 assignee
- 要求输出 DAG（`parents` 字段表达依赖，无依赖的并行执行）
- 限制 2-6 个子任务（避免过度拆分）
- 无效 assignee 自动回退到 `default_assignee`

**容错**：
- LLM 返回 `fanout=false` → 退化为 specify（单任务细化）
- JSON 解析失败 → 返回 `ok=False`，不抛异常
- 幂等键防止重复分解

### 2. Swarm 协作（群体智能）

**拓扑结构**：
```
planning root (立即 done)
    ├─ worker-1 (ready, 并行)
    ├─ worker-2 (ready, 并行)
    └─ worker-N (ready, 并行)
         │
         └─ verifier (todo, 等所有 worker done)
              │
              └─ synthesizer (todo, 等 verifier pass)
```

**共享黑板**：用 `task_comments` 表存储结构化 JSON（前缀 `[swarm:blackboard]`），worker 之间通过 root 任务的评论交换信息。不需要额外服务。

**关键设计**：
- Root 立即标记 `done`，但其子任务成为可执行的入口
- Verifier 带 `requesting-code-review` skill，检查所有 worker 产出
- Synthesizer 带 `humanizer` skill，做最终整合
- 幂等：如果 root 已存在（通过 idempotency_key），从 blackboard 恢复拓扑

### 3. Dispatcher 调度循环

Gateway 内嵌的 dispatcher 轮询流程：

```
每个 tick:
  1. 检查 estop（hermes pause 急停）
  2. 获取 singleton lock（防多进程重复调度）
  3. release_stale_claims（清理超时的 claim_lock）
  4. recompute_ready（检查 todo 任务是否依赖已满足 → ready）
  5. auto_decompose（将 triage 任务交给 LLM 分解，每 tick 最多 3 个）
  6. claim & dispatch（CAS 认领 ready 任务 → spawn worker 进程）
  7. monitor（worker 崩溃/超时 → reclaim 或 give_up）
```

**并发控制**：
- SQLite WAL 模式 + `BEGIN IMMEDIATE` 写事务
- `claim_lock` CAS：`UPDATE tasks SET claim_lock=? WHERE id=? AND claim_lock IS NULL`
- 多个 dispatcher 竞争同一任务时，只有一个 `rowcount=1`，其余得到 0 直接跳过

### 4. Worker 执行与安全

**Worker 生命周期**：
1. Dispatcher spawn 子进程，注入 `HERMES_KANBAN_TASK`、`HERMES_KANBAN_RUN_ID`、`HERMES_KANBAN_DB` 等环境变量
2. Worker 进程内通过 `kanban_tools.py` 注册的 tool-call 接口操作看板
3. Worker 必须以 `kanban_complete` 或 `kanban_block` 结束（terminal tool）

**安全机制**：

| 机制 | 说明 |
|---|---|
| **Task 所有权** | Worker 只能操作自己的 task_id，跨任务操作被拒绝 |
| **Delegate child 隔离** | `delegate_task` 子代理不能执行任何 kanban 变更操作 |
| **Kanban stop nudge** | Worker 未调 terminal tool 就退出时，注入最多 2 次 nudge 提示，防止"说了要做但没做" |
| **Redaction** | 任务内容写入前经过 `redact_sensitive_text` 脱敏 |
| **Secret scope** | 敏感字段不进入 kanban 数据库 |

### 5. 通知系统

**事件驱动**：`task_events` 表记录每个生命周期事件，notifier watcher 轮询后推送到飞书/Telegram/Discord。

**订阅模型**：`kanban_notify_subs` 记录 `(platform, chat_id, thread_id) → task_id` 映射，只在任务到达 `done`/`archived` 时清除订阅。

**防死信**：连续发送失败 12 次（~60s）后自动清除订阅，避免对已失效的 chat 无限重试。

### 6. 配置驱动部署

三层配置：

| 层 | 文件 | 内容 |
|---|---|---|
| 集群配置 | `cluster_config.yaml` | 模型路径、镜像、SSH 凭证 |
| 测试配置 | `test_config.yaml` | TP/EP、ISL/OSL、并发度 |
| 节点拓扑 | `nodes.csv` | 角色、IP、实例编号 |

> 注：此配置体系来自评测流水线论文，kanban 本身的配置在 `config.yaml` 的 `kanban:` 段下。

## 与论文工作的映射

| 论文概念 | Hermes Kanban 对应 |
|---|---|
| Agent-脚本分层 | LLM decompose/specify（Agent 层）+ SCI CLI / kanban_tools（脚本层） |
| Artifact 状态链 | task_events + JSON 字段（status, claim_lock, worker_pid） |
| 阶段独立执行 | 每个 task 独立可 claim/complete/block，不依赖前置阶段在线 |
| 配置驱动 | YAML config + CSV board 拓扑 |
| 故障隔离 | block_kind 分类 + loop breaker + stale claim 清理 |

## 设计启示

1. **SQLite 够用**：WAL + CAS 在单机多进程场景下足以支撑 Agent 调度，不需要 Redis/RabbitMQ
2. **LLM 做编排不做执行**：分解/路由交给 LLM，执行交给确定性工具——兼顾灵活性和可靠性
3. **Block 分类是关键创新**：区分 4 种 block 原因，自动路由 vs 人工介入 vs 重试，避免"一个 blocked 列堵死整条流水线"
4. **Swarm blackboard 模式**：用 task_comments 当共享黑板，零额外服务，所有已有工具（dashboard/notifier/CLI）自动兼容
5. **Worker 安全边界清晰**：环境变量标识身份 + tool 层所有权校验 + delegate child 隔离，三层防护

## 相关链接

- 源码: `/data/lx/ai-engineer/hermes-agent/`
- 设计文档: `docs/hermes-kanban-v1-spec.pdf`（仓库内）
- [[Agent-Frameworks-Skills\|Agent 框架与技能]]
- [[Pi-to-Pi-Mechanism\|Pi-to-Pi 对等通信机制]]
