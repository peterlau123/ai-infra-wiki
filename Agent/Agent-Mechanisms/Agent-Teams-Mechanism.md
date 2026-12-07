---
tags: [type/source-analysis, domain/agent/claude-code, domain/agent/multi-agent]
created: 2026-07-07
---

# Agent Teams 机制

## 目录

- [[#📖 概述\|📖 概述]]
- [[#🏗️ 架构演进\|🏗️ 架构演进]]
- [[#📋 类型定义\|📋 类型定义]]
- [[#🏗️ 构造方式\|🏗️ 构造方式]]
- [[#⚙️ 工作机制\|⚙️ 工作机制]]
  - [[#⚡ 进程模型\|⚡ 进程模型]]
  - [[#📨 通信协议：SendMessage\|📨 通信协议]]
  - [[#🔄 生命周期\|🔄 生命周期]]
  - [[#🔍 团队发现与注册\|🔍 团队发现与注册]]
  - [[#🚨 故障处理\|🚨 故障处理]]
- [[#🔐 权限与配置继承\|🔐 权限与配置继承]]
- [[#🔧 关键技术细节\|🔧 关键技术细节]]
  - [[#📛 命名与寻址\|📛 命名与寻址]]
  - [[#跨会话通信\|跨会话通信与安全]]
  - [[#🖥️ TUI 集成\|🖥️ TUI 集成]]
  - [[#💾 内存管理\|💾 内存管理]]
- [[#🎯 适用场景\|🎯 适用场景]]
  - [[#✅ 用 Agent Teams 的好例子\|✅ 好例子]]
  - [[#❌ 不该用 Agent Teams 的场景\|❌ 不该用]]
  - [[#🌲 决策指南\|🌲 决策指南]]
- [[#📊 与 Subagent / Workflow 的对比\|📊 三机制对比]]
- [[#📅 版本演化关键节点\|📅 版本演化]]
- [[#🔗 相关链接\|🔗 相关链接]]
- [[#🤝 三机制关系：Agent Teams vs Subagent vs Dynamic Workflow\|🤝 三机制关系]]

---

## 📖 概述

Agent Teams 是 Claude Code 的多 agent 协作框架。v2.1.32 作为 research preview 引入，允许在同一个会话中创建多个命名 agent（teammates），通过 `SendMessage` 进行进程间通信协作。

> ⚠️ **实验功能**: 需要设置环境变量 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`
> 💸 标记为 "token-intensive feature"— 比 subagent 消耗更多 token，因为每个 teammate 需要独立维护对话状态

## 🏗️ 架构演进

```
v2.1.32: ─────── TeamCreate/TeamDelete 工具
  (research        手动创建/删除团队
   preview)
         │
         ▼
v2.1.33+: ─────── 修复: 队友 API 错误时报告 "failed"
                    SendMessage 唤醒卡住的 teammate
         │
         ▼
v2.1.100+: ─────── 移除 TeamCreate/TeamDelete
                   每个会话一个隐式团队
                   直接 Agent(name) 创建 teammate
         │
         ▼
v2.1.198+: ─────── 稳定运行
                    修复: tmux 继承 --effort、权限继承、内存泄漏等
```

## 📋 类型定义

```typescript
// Agent 工具扩展 - 通过 name 参数创建 teammate
interface AgentInput {
  description: string;        // 任务描述
  prompt: string;             // 完整任务指令
  name?: string;              // ← teammate 名字（可寻址标识）
  subagent_type?: string;     // 可引用预定义 agent 模板
  model?: "sonnet" | "opus" | "haiku" | "fable";
  run_in_background?: boolean;
  mode?: "auto" | "plan" | "acceptEdits" | "bypassPermissions" | "default" | "dontAsk";
  isolation?: "worktree";
  team_name?: string;         // 已弃用，被忽略
}

// 跨 agent 通信
// SendMessage({to: string, message: string})
// 自动恢复已停止的 agent，发送新任务指令
```

## 🏗️ 构造方式

### 🎯 从主会话创建 teammate

```typescript
// Claude（主 agent）通过 Agent tool 创建 teammate
Agent({
  name: "backend-dev",                    // ← 关键：name 使其可寻址
  description: "开发后端 API",
  prompt: `你是后端开发专家。请实现用户管理 API：
  - POST /users
  - GET /users/:id
  - PUT /users/:id
  使用 Express + TypeScript。`,
  mode: "auto"                            // 继承 leader 权限模式
});

// 创建后，主 agent 可以随时和它通信
SendMessage({to: "backend-dev", message: "请添加输入验证中间件"});
```

### 📛 命名规则

- `name` 在团队内**必须唯一**
- 重复 name 时 `SendMessage` 检测冲突并报错，要求重定向
- 非 ASCII 字符（中文/日文等）曾导致 API 调用失败（已修复）
- 建议使用 kebab-case 英文名: `"code-reviewer"`, `"api-dev"`, `"test-writer"`

### 📁 从预定义 agent 创建

```typescript
// 引用 .claude/agents/ 中定义好的 agent
Agent({
  name: "reviewer",
  subagent_type: "code-reviewer",   // 从 AGENT.md 加载 system + tools + skills
  prompt: "请 review 当前 PR..."
});
```

Agent 定义中的 `tools`, `disallowedTools`, `skills`, `permissionMode`, `effort`, `model` 等 frontmatter 全部合并到 teammate 中。

## ⚙️ 工作机制

### 👥 隐式团队 (Implicit Team)

```
每个 Claude Code 会话 = 1 个隐式团队
    │
    ├── Leader (主 agent - 会话发起者)
    ├── Teammate-A (通过 Agent{name:"A"} 创建)
    ├── Teammate-B (通过 Agent{name:"B"} 创建)
    └── ...
    
通信方式:
  SendMessage({to: "A", message: "..."})  → 唤醒 A 执行新任务
  SendMessage({to: "B", message: "..."})  → 唤醒 B 执行新任务
```

### ⚡ 进程模型

| 后端 | 平台 | 实现细节 |
|------|------|----------|
| **原生进程** | macOS/Linux | 直接 fork/exec |
| **tmux** | macOS/Linux | 独立 tmux pane，通过 socket/PIPE 通信（默认） |
| **iTerm2 split-pane** | macOS | 原生分屏 pane（需 `teammateMode: "iterm2"`） |
| **Windows 原生** | Windows | 独立进程 + 句柄传递 |

> teammate 启动流程：每次 spawn 检查 tmux → 检查 iTerm2 → 回退原生进程

### 📨 通信协议：SendMessage

SendMessage 是 Agent Teams 的核心通信原语，工作机制如下：

```
主 Agent（Leader）                    Teammate "backend-dev"
      │                                      │
      │  Agent({name:"backend-dev", ...})     │
      ├──────────────────────────────────────→│  创建 teammate
      │                                      │  (后台独立进程启动)
      │                                      │
      │  SendMessage({to:"backend-dev",       │
      │    message: "添加输入验证"})           │
      ├──────────────────────────────────────→│  唤醒 + 发送新任务
      │                                      │  (自动恢复已停止的)
      │                                      │
      │                                      ├── 执行任务...
      │                                      │
      │  SendMessage({to:"backend-dev",       │
      │    message: "加单元测试"})            │
      ├──────────────────────────────────────→│  再次发送指令
      │                                      │
      │  teammate 报告 "failed"               │
      │←──────────────────────────────────────┤  (API 错误/工具失败)
      │                                      │
      │  SendMessage({to:"backend-dev",       │
      │    message: "重试，注意..."})          │
      ├──────────────────────────────────────→│  唤醒 + 重试
      │                                      │
```

**通信特性：**

| 特性 | 说明 |
|------|------|
| **自动恢复** | 发送给已停止的 teammate 自动唤醒（v2.1.76+） |
| **消息路由** | 通过 `name` 精确寻址，冲突检测防误路由 |
| **背压通知** | teammate 处理完消息后 leader 收到结果通知 |
| **上下文保持** | teammate 保留之前的对话历史和状态 |
| **跨会话安全** | 跨会话消息无 user authority，拒绝权限请求 |
| **cwd 保留** | v2.1.153+ 恢复时保留 spawn 时的 cwd |

### 🔍 团队发现与注册

```
隐式团队注册表（进程内维护）
    │
    ├── "backend-dev"  → PID: 12345, tmux pane: 3
    ├── "test-writer"  → PID: 12350, tmux pane: 4
    ├── "architect"    → PID: 12355, tmux pane: 5
    │
    └── 每个条目含:
        ├── name（唯一标识）
        ├── PID / tmux pane ID
        ├── socket/pipe 句柄
        ├── spawn cwd
        ├── model / effort / mode
        └── 当前状态（running / waiting / completed）
```

- teammate 创建时自动注册到隐式团队
- `SendMessage({to: name})` 查表找到对应进程
- agent 面板（`claude agents` / 内置 panel）实时显示所有 teammate 状态
- 团队仅在当前会话生命周期内存在

### 🚨 故障处理

```
teammate 故障场景
    │
    ├── API 错误（rate limit / server error / timeout）
    │   └── 报告 "failed" 给 leader ← 主 agent 决定重试/忽略
    │
    ├── 进程崩溃
    │   ├── daemon 自动检测
    │   └── 标记为 "failed"，不影响其他 teammate
    │
    ├── 卡住（stuck）
    │   └── SendMessage({to: name}) 发送新消息 → 唤醒重试
    │
    ├── teammate 死亡
    │   └── 报告 "failed"，leader 可通过 SendMessage 唤醒
    │       （唤醒时 teammate 会被重新 spawn）
    │
    └── 嵌套 teammate 的级联故障
        └── teammate 创建的 subagent 在 teammate 完成时会被 kill
            （v2.1.259 修复：保证级联 kill）
```

### 🔄 生命周期

```
创建: Agent{name, prompt, ...} 
  → 后台启动（tmux pane / 独立进程）
  → 注册到隐式团队
  → 返回 "async_launched"
  
运行: 独立执行任务
  → 持续可以接收 SendMessage
  → 在 agent 面板显示实时状态
  
通信: SendMessage({to: name})
  → 查表寻址
  → 唤醒 teammate（自动恢复已停止的）  
  → 发送新任务指令
  → teammate 执行并响应
  
故障: 见上述故障处理
  
完成: teammate 任务结束
  → 保持在 "completed" 列表
  → 可通过 SendMessage 唤醒继续工作
  
清理: 会话结束 / 显式 stop
  → 关闭 tmux pane / 终止进程
  → 清理 worktree（如有）
```

## 🔐 权限与配置继承

### 🔗 继承链

```
Leader (主会话)
  │
  ├── permission mode ──→ Teammate 继承
  ├── effort 级别 ──→ Teammate 继承 (tmux: v2.1.100+)
  ├── API provider  ──→ Teammate 继承 (Bedrock/Vertex/Foundry)
  ├── thinking 配置 ──→ Teammate 继承
  └── model 选择 ──→ Teammate 可覆盖 (CLAUDE_CODE_SUBAGENT_MODEL)
```

### 🎯 模式匹配

```typescript
// 权限规则支持参数匹配
Agent(model:opus)     // 阻止 Opus 模型的 teammate
Agent(type:*)         // 通配符匹配所有类型
mcp__server__tool     // MCP 工具匹配
```

## 🔧 关键技术细节

### 📛 命名与寻址
- `name` 在团队内必须唯一
- 重用 name 时 `SendMessage` 检测冲突并要求重定向
- 非 ASCII name 曾导致 API 调用失败（v2.1.xx 修复）

### 跨会话通信
- 从其他 Claude 会话发送的消息不携带 user authority
- 自动模式会阻止 relayed 权限请求
- v2.1.x 持续加固安全性

### 💾 内存管理
- 已完成的 teammate 任务会被垃圾回收（v2.1.xx 修复泄漏）
- agent 面板显示管理

### 🖥️ TUI 集成
- agent 面板: 查看所有 teammate 状态
- 支持 `f` 键过滤（agent 详情视图）
- 键盘导航: 方向键展开/折叠

## 📅 版本演化关键节点

| 版本 | 变更 |
|------|------|
| v2.1.32 | research preview 引入，需 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` |
| v2.1.33 | 修复: API 错误报告 "failed"，SendMessage 唤醒卡住 teammate |
| v2.1.100+ | 移除 TeamCreate/TeamDelete，隐式团队模型 |
| v2.1.100+ | 修复 tmux 继承 `--effort` |
| v2.1.198 | 环境变量传播到 teammate（Bedrock/Vertex/Foundry） |
| 持续 | 修复: 内存泄漏、非 ASCII name、权限继承、TUI 渲染 |

## 🎯 适用场景

### ✅ 用 Agent Teams 的好例子

#### 🏛️ 1. 架构设计讨论

```typescript
// 创建两个不同角色的 teammate，让他们讨论出方案
Agent({
  name: "architect",
  prompt: `你是系统架构师。分析当前代码库后，
  提出重构方案。重点关注：模块边界、接口设计、数据流。`
});

Agent({
  name: "security-expert",
  prompt: `你是安全专家。在架构师提出方案后，
  审核其安全性。检查：认证、授权、数据加密、注入防护。`
});

// 主 agent 协调讨论
SendMessage({to: "architect", message: "请给出方案后 @security-expert 审核"});
```

| 优势 | 说明 |
|------|------|
| 不同角色有独立的 system prompt | 架构师 vs 安全专家 各自专注 |
| 可以来回审查、反驳、修改 | 模拟真实团队讨论 |
| 主 agent 作为协调者 | 控制流程、最终决策 |

#### 👨‍💻 2. 编码 + 测试并行

```typescript
Agent({
  name: "backend-dev",
  prompt: "实现 /api/users CRUD 接口，Express + Prisma"
});

Agent({
  name: "frontend-dev",
  prompt: "实现用户管理页面，React + React Query"
});

Agent({
  name: "test-writer",
  prompt: "为 backend 和 frontend 的代码编写单元测试和集成测试"
});

// 协作模式
SendMessage({to: "backend-dev", message: "API 设计好之后通知 test-writer"});
```

| 优势 | 说明 |
|------|------|
| 前后端并行开发 | 各自独立进程，互不阻塞 |
| 测试编写者可以 review API | 跨 team 通信验证接口 |
| 无 worktree 冲突 | 共享同一个工作目录（需注意文件冲突） |

#### 📡 3. 长周期主动监控

```typescript
Agent({
  name: "monitor",
  prompt: "持续监控构建状态和测试结果。发现问题立即报告。"
});
// monitor 可以持续运行，通过 SendMessage 报告状态
SendMessage({to: "monitor", message: "检查当前 CI 状态"});
```

### ❌ 不该用 Agent Teams 的场景

| 场景 | 为什么不行 | 该用什么 |
|------|-----------|----------|
| **10+ 个 agent 并行执行** | 资源消耗太大，管理开销 > 收益 | Dynamic Workflow |
| **无状态的一次性任务** | 不需要命名、不需要双向通信 | Subagent |
| **简单的文件修改** | 单个 agent 就能完成 | 直接对话 |
| **需要精确编排的阶段化任务** | Teams 不是 DAG，没有 phase 概念 | Dynamic Workflow |
| **CI/CD 定期任务** | Teams 需要常驻主会话 | Cron / ScheduleWakeup |

### 🌲 决策指南

```
需要一个命名、可寻址、持续存在的 agent？
    │
    ├── NO
    │   └── 需要几个子任务？
    │       ├── 1-3 个 → Subagent
    │       └── 10+ 个，有阶段依赖 → Dynamic Workflow
    │
    └── YES
        ├── 需要 agent 之间来回讨论/协商？
        │   ├── YES → Agent Teams
        │   └── NO → Subagent（命名即可，但不需要双向通信）
        │
        ├── 需要 agent 长期存活、随时接收指令？
        │   ├── YES → Agent Teams
        │   └── NO → Subagent + SendMessage（单向委派就够了）
        │
        └── 需要不同 agent 有不同角色/权限/工具集？
            ├── YES → Agent Teams
            └── NO → Subagent（统一继承父 session）
```

## 📊 与 Subagent / Workflow 的对比

| 特性 | 🧩 Subagent | 🏭 Dynamic Workflow | 👥 Agent Teams |
|------|----------|------------------|-------------|
| 🎯 目标 | 独立子任务 | 大规模阶段化编排 | 多 agent 协作 |
| 📨 通信 | 单向委托 | pipeline 数据流 | 双向 SendMessage |
| 👥 团队概念 | 无 | 无 | 隐式团队 |
| 📛 命名 | name 可选 | 无 | name 必需（可寻址） |
| 🔄 持久通信 | 有限的 | 无（一次性） | 支持跨消息、跨进程 |
| 🛡️ 角色隔离 | 共享父 session | 各自独立 prompt | 独立 system prompt |
| 🚧 阶段控制 | 无 | phase/parallel/pipeline | 无 |
| 👤 agent 数量 | 1-5 | 10-200 | 2-10 |
| 💰 Token 消耗 | 🟢 低 | 🟡 中 | 🔴 高（token-intensive） |
| 📊 状态 | ✅ 稳定 | ✅ 稳定 | 🔬 Research preview |

$TEAM_SECTION


## 🤝 三机制关系：Agent Teams vs Subagent vs Dynamic Workflow

> 🍳 **一句话比喻**
>
> | 机制 | 比喻 | 说明 |
> |------|------|------|
> | **Agent Teams** | 👨‍👩‍👧‍👦 **餐厅后厨团队** | 厨师长、配菜员、炒锅师傅各司其职，互相喊话配合 — 双向通信 |
> | **Subagent** | 🏠 **家庭厨房** | 老板直接吩咐帮手"去把葱切了" — 一对一指令 |
> | **Dynamic Workflow** | 🏭 **中央厨房流水线** | 经理设计好 SOP 流程卡，每个站点按流程自动执行 — 脚本编排 |

### 底层关系

**Agent Teams 和 Subagent 用的是同一个 `Agent()` 工具**，唯一的区别是多了 `name`：

```ascii
Subagent 的 Agent() 工具（基础 API）
    │
    ├── Agent Teams = Agent() + name  ← 你在这里
    │   │   Agent({...}) 的参数完全一致
    │   │   唯一区别：多了 name = "xxx"
    │   │   有了 name 才能被 SendMessage({to: "xxx"}) 找到
    │   │
    │   └── 所以 Agent Teams 也支持 subagent_type 引用持久化 AGENT.md
    │
    └── Dynamic Workflow = agent() DSL
        （封装简化，加了 schema）
```

### API 参数对比

| 参数 | Agent Teams `Agent()` | Subagent `Agent()` | Dynamic Workflow `agent()` |
|------|:---:|:---:|:---:|
| `prompt` | ✅ 必需 | ✅ 必需 | ✅ 必需 |
| `name` | ✅ **必需** | ❌ 可选 | ❌ |
| `description` | ✅ 必需 | ✅ 必需 | ❌ |
| `subagent_type` | ✅ 支持 | ✅ 支持 | ❌ |
| `model` | ✅ 支持 | ✅ 支持 | ✅ 支持 |
| `run_in_background` | ❌ 默认后台 | ✅ 支持 | ❌ 始终后台 |
| `isolation` | ❌ | ✅ 支持 | ✅ 支持 |
| `schema` | ❌ | ❌ | ✅ **JSON Schema 校验** |

> 💡 **关键**：Agent Teams 的 `Agent()` 调用和 Subagent 完全一样（参数、行为、底层实现），只是多了一个 `name` 让 teammate 之间可以 `SendMessage({to: name})`。如果去掉 `name`，Agent Teams 就退化成了 Subagent。

### 选择指南

| 场景 | 用哪个 | 原因 |
|------|--------|------|
| 👨‍👩‍👧‍👦 agent 之间需要双向对话 | **Agent Teams** | SendMessage 双向通信，可寻址命名 |
| 🏠 简单的"派个人干活" | **Subagent** | 最轻量，参数最全 |
| 🏭 复杂多步骤编排（10-200 agent） | **Dynamic Workflow** | phase/parallel/pipeline + schema 校验 |

## 🔗 相关链接

- [[Subagent-Mechanism]] - 基础子 agent 机制
- [[Dynamic-Workflow-Mechanism]] - 大规模编排
- [[MOC]] - 返回索引
