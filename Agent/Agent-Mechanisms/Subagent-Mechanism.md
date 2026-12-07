---
tags: [type/source-analysis, domain/agent/claude-code, domain/agent, domain/agent/mechanism]
created: 2026-07-07
---

# 🧩 Subagent 机制

## 目录

- [[#📖 概述\|📖 概述]]
- [[#📋 类型定义\|📋 类型定义]]
- [[#🏗️ Subagent 构造方式\|🏗️ Subagent 构造方式]]
  - [[#🎯 方式一：运行时动态构造（Agent Tool）\|🎯 运行时动态构造]]
  - [[#📁 方式二：持久化定义（`.claude/agents/`）\|📁 持久化定义]]
  - [[#⚙️ 方式三：内置 Agent（编译在二进制中）\|⚙️ 内置 Agent]]
- [[#📊 构造 Subagent 的完整信息栈\|📊 构造信息栈]]
- [[#▶️ 执行流程\|▶️ 执行流程]]
- [[#📤 输出结构\|📤 输出结构]]
- [[#🔧 关键技术细节\|🔧 关键技术细节]]
  - [[#🔄 后台执行\|🔄 后台执行]]
  - [[#⛔ 深度限制\|⛔ 深度限制]]
  - [[#🛡️ 隔离执行\|🛡️ 隔离执行]]
  - [[#⚡ 进程模型：subagent "进程"到底是不是 OS 进程？\|⚡ 进程模型]]
  - [[#🤔 为什么用进程而不是线程？\|🤔 为什么用进程而不是线程？]]
  - [[#📨 消息通信 (SendMessage)\|📨 消息通信]]
  - [[#🔐 权限控制\|🔐 权限控制]]
  - [[#💾 持久化与恢复\|💾 持久化与恢复]]
  - [[#⏱️ Subagent 存活时间管理\|⏱️ 存活时间管理]]
- [[#🔗 工具链\|🔗 工具链]]
- [[#📅 版本演化关键节点\|📅 版本演化]]
- [[#🔗 相关链接\|🔗 相关链接]]
- [[#🤝 三机制关系：Subagent vs Dynamic Workflow vs Agent Teams\|🤝 三机制关系]]

---

## 📖 概述

Subagent 是 Claude Code 的核心并行执行机制。允许主 Agent 通过 `Agent` 工具将子任务委托给独立进程执行，支持前台同步和后台异步两种模式。

> 💡 **一句话**：派个手下帮你干活，干完汇报结果。

## 📋 类型定义

```typescript
interface AgentInput {
  description: string;        // 📝 任务的简短描述 (3-5词)
  prompt: string;             // 📄 完整的任务指令
  subagent_type?: string;     // 🏷️ 专用 agent 类型
  model?: "sonnet" | "opus" | "haiku" | "fable";  // 🤖 模型选择
  run_in_background?: boolean; // 🔄 后台运行
  name?: string;              // 📛 agent 命名（用于 SendMessage 寻址）
  team_name?: string;         // 👥 团队名（已弃用）
  mode?: "auto" | "plan" | "acceptEdits" | "bypassPermissions" | "default" | "dontAsk";  // 🔐 权限模式
  isolation?: "worktree";     // 🛡️ 隔离模式（git worktree）
}
```

## 🏗️ Subagent 构造方式

Subagent 有两种构造方式：运行时动态构造（Agent Tool）和持久化定义（`.claude/agents/`）。

### 🎯 方式一：运行时动态构造（Agent Tool）

这是 LLM **在推理过程中**动态创建 subagent 的方式，由 LLM 调用 `Agent` 工具并传入参数。

```typescript
// LLM 调用示例（Agent Tool）
Agent({
  description: "分析代码质量问题",  // 简短标识
  prompt: "请 review src/ 下的所有文件...",
  subagent_type: "code-reviewer",  // 引用预定义 agent
  model: "opus",
  run_in_background: true,
  isolation: "worktree"
})
```

执行时 Runtime 装配器完成以下步骤：

```
Agent(description, prompt, subagent_type?, ...)
       │
       ▼
┌───────────────────────────────────┐
│      Runtime 装配器                │
│                                   │
│ 1. 解析 subagent_type             │
│    ├─ built-in? (如 "explore")     │
│    ├─ .claude/agents/? 预定义      │
│    └─ plugin agent?               │
│                                   │
│ 2. 合并 frontmatter               │
│    system + skills + tools        │
│    + permissionMode + effort      │
│                                   │
│ 3. 继承父 session                 │
│    thinking 配置 + permission     │
│    + effort + API provider        │
│                                   │
│ 4. 安全检查                       │
│    ├─ 深度 5 级限制               │
│    ├─ disallowedTools 过滤        │
│    └─ auto mode 分类器评估        │
│                                   │
│ 5. 进程隔离                       │
│    ├─ worktree? (git 隔离)        │
│    └─ 独立进程 / tmux pane        │
└───────────────────────────────────┘
       │
       ▼
   运行中的 Subagent
```

### 📁 方式二：持久化定义（`.claude/agents/`）

预定义的 agent 模板，存储在文件系统中，通过 `subagent_type` 或 `--agent` 引用。

> 🗂️ `.claude/agents/` 目录结构：每个子目录是一个 agent，内含 `AGENT.md` 定义文件

```
.claude/agents/
  ├── my-custom-agent/           ← 子目录名 = agent 标识符
  │   └── AGENT.md               ← frontmatter 定义文件
  ├── code-reviewer/
  │   └── AGENT.md
  └── ...
```

**AGENT.md 完整 frontmatter 格式：**

```yaml
---
# === 元数据 ===
name: my-custom-agent
# display-name: "My Custom Agent"

# === 系统提示 ===
system: |
  你是专门负责 X 任务的专家。你需要...

# === 模型与努力程度 ===
# model: opus                    # 默认模型（Agent tool 可覆盖）
# effort: xhigh                  # effort 级别

# === 权限 ===
# permissionMode: auto           # auto | plan | acceptEdits | bypassPermissions

# === 工具控制 ===
tools:                           # 允许的工具列表
  - Read
  - Edit
  - Bash
  - Agent(code-reviewer)         # 允许调用特定类型 subagent
  - Agent(model:opus)            # 允许特定模型参数（v2.1.100+）

disallowedTools:                 # 禁止的工具
  - WebSearch
  - mcp__brave-search__*         # MCP 工具通配符
  - Agent(type:explore)          # 禁止调用特定类型

# === 技能注入 ===
# skills:
#   - code-review
#   - debugging

# === 关联配置 ===
# mcpServers:
#   - my-tools
# hooks:
#   - Stop
#   - SubagentStop
---
```

**引用持久化 agent 的方式：**

| 方式 | 命令 | 说明 |
|------|------|------|
| CLI 启动 | `claude --agent my-custom-agent` | 以该 agent 启动主会话 |
| Agent tool | `Agent(subagent_type: "my-custom-agent", prompt: "...")` | 动态引用 |
| settings.json | `{ "agent": "my-custom-agent" }` | 默认为该目录使用该 agent |

> subagent_type 匹配时忽略大小写和分隔符（v2.1.105+），如 `"Code Reviewer"` 匹配 `code-reviewer`

### ⚙️ 方式三：内置 Agent（编译在二进制中）

| Agent | 说明 |
|-------|------|
| `claude` | 🧑 默认通用 agent |
| `explore` | 🔍 探索 agent（模型上限 opus，v2.1.198） |

## 📊 构造 Subagent 的完整信息栈

| 层级 | 信息 | 来源 | 必填 |
|------|------|------|------|
| 📝 **任务定义** | `prompt` | Agent tool 参数 | ✅ |
| | `description` | Agent tool 参数 | ✅ |
| 🏷️ **身份** | `subagent_type` | Agent tool / AGENT.md name | 可选（默认通用） |
| | `name` | Agent tool 参数 | 可选（teams 时需要） |
| 🤖 **模型** | `model` | Agent tool / AGENT.md / 继承 | 可选 |
| 💬 **系统提示** | `system` | AGENT.md frontmatter | 可选 |
| 🔐 **权限** | `permissionMode` | AGENT.md / 继承 | 可选 |
| 🛠️ **工具控制** | `tools` / `disallowedTools` | AGENT.md frontmatter | 可选 |
| 🎯 **技能** | `skills` | AGENT.md frontmatter | 可选 |
| ⚡ **effort** | `effort` | AGENT.md / 继承 | 可选 |
| 🛡️ **隔离** | `isolation` | Agent tool 参数 | 可选 |
| 🔄 **运行模式** | `run_in_background` | Agent tool 参数 | 可选（默认 true） |

## ▶️ 执行流程

```
🧑 主 Agent ──Agent(description, prompt)──→ ⚙️ 运行时调度器
                                              │
                ┌─────────────────────────────┤
                │ 🔴 前台模式 (default)        │ 🟢 后台模式 (run_in_background=true)
                ▼                             ▼
        ⏳ 同步阻塞执行                  📤 返回 async_launched
        📦 返回完整结果                  📁 写入 outputFile
                                         🔔 通过回调通知完成
```

## 📤 输出结构

两种输出模式：

**🟢 前台完成 (completed):**
| 字段 | 说明 |
|------|------|
| 🆔 `agentId` | 唯一标识 |
| 📝 `content` | 文本输出 |
| 🤖 `resolvedModel` | 实际使用的模型 |
| 🔧 `totalToolUseCount` | 工具调用次数 |
| ⏱️ `totalDurationMs` | 耗时 |
| 💰 `totalTokens` | 总 token 数 |
| 📊 `usage` | 详细用量（输入/输出/cache/tier） |
| 📈 `toolStats` | 工具使用统计 |

**🟢 后台启动 (async_launched):**
| 字段 | 说明 |
|------|------|
| 🆔 `agentId` | 唯一标识 |
| `description` | 任务描述 |
| `outputFile` | 输出文件路径（主 agent 可读取） |
| `canReadOutputFile` | 主 agent 是否有读取权限 |

## 🔧 关键技术细节

### 🔄 后台执行
- **v2.1.198 起**: Subagent 默认后台运行，主 agent 持续工作
- 完成时通过回调通知主 agent
- 通知自动折叠为单行摘要

### ⛔ 深度限制
- 嵌套上限: **5 级**
- v2.1.167 前仅限后台 subagent，之后 foreground 也受限制

### 🛡️ 隔离执行
- `isolation: "worktree"` → 创建临时 git worktree
- 在独立副本中操作，不污染主工作区
- **背景 session 中的 worktree 限制**: v2.1.145 修复了背景 session 中 worktree 内文件编辑被阻止的问题

### ⚡ 进程模型：subagent "进程"到底是不是 OS 进程？

这取决于运行模式。关键结论：**后台 subagent = 真实 OS 进程，前台 subagent = 同一进程内的逻辑隔离（嵌套 LLM 调用）。**

#### 🟢 后台模式（v2.1.198 起默认 — 真正的 OS 进程）

```
主 claude.exe 进程
    │
    ├── daemon（守护进程）           ← 独立 OS 进程，有 PID
    │    │
    │    ├── worker（OS 进程）       ←── subagent A（真实 OS 进程）
    │    ├── worker（OS 进程）       ←── subagent B（真实 OS 进程）
    │    └── worker（OS 进程）       ←── subagent C（真实 OS 进程）
    │
    └── 主会话 UI + LLM 交互
```

**架构：**
```
┌────────────────────────────────────────────┐
│            claude.exe (主进程)               │
│                                            │
│  TUI / LLM API / 主会话上下文               │
│                                            │
│  Agent() 调用                              │
│       │                                    │
│       ▼                                    │
│  IPC / socket 通信                          │
└──────────┬─────────────────────────────────┘
           │
           ▼
┌────────────────────────────────────────────┐
│         claude daemon (守护进程)             │
│                                            │
│  worker pool 管理                          │
│  transcript 持久化                         │
│  socket auth 令牌管理                      │
└──────┬──────────────┬──────────────────────┘
       │              │
       ▼              ▼
┌────────────┐  ┌────────────┐
│ worker A   │  │ worker B   │
│ (OS 进程)  │  │ (OS 进程)  │
│            │  │            │
│ 独立 LLM   │  │ 独立 LLM   │
│ 上下文     │  │ 上下文     │
│ 工具执行   │  │ 工具执行   │
│ 文件系统   │  │ 文件系统   │
└────────────┘  └────────────┘
```

| 现象 | 来源 | 含义 |
|------|------|------|
| 🔐 daemon 有 PID，`daemon.lock` 含 PID | CHANGELOG | 守护进程是真实 OS 进程 |
| 💀 worker 可被 "daemon restart" 杀死 | CHANGELOG | worker 是可被信号终止的 OS 进程 |
| 🪟 Windows 上 background shells handed off | CHANGELOG | 进程句柄传递，不 kill |
| 🖥️ tmux pane = 独立子进程 | CHANGELOG | 每个 pane 是一个 OS 进程 |
| 🔥 pre-warmed background workers | CHANGELOG | 预创建进程池 |
| 🧹 `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP` | CHANGELOG | 按内存压力回收 OS 进程 |

#### 🔴 前台模式（v2.1.198 前默认 — 逻辑隔离，非 OS 进程）

```
同一个 claude.exe 进程
    │
    ├── 主 LLM 调用（API 请求/响应）
    ├── Agent() → 阻塞等待
    │    │
    │    └── 子 LLM 调用（同一进程内）
    │         在同一进程内完成推理
    │         不创建新的 OS 进程
    │
    └── 串行执行，主 agent 等待
```

前台 subagent **不是 OS 进程**。它只是同一个进程内的一次**嵌套 LLM API 调用**，上下文独立但进程共享。"进程"一词在此是 AI Agent 语境中的**抽象比喻**——指独立的对话上下文窗口。

#### 👥 Agent Teams（tmux 模式 — 真实 OS 进程）

```
Leader (claude.exe)
    │
    ├── sendMessage({to: "A"})
    │
    ▼
tmux pane 1: claude.exe (teammate A)  ←── 真实 OS 进程
tmux pane 2: claude.exe (teammate B)  ←── 真实 OS 进程
```

每个 teammate 运行在自己的 tmux pane 中，每个 pane 是一个独立的 `claude.exe` 进程。通过 socket/PIPE 通信。

#### 🛡️ isolation: "worktree"（正交的隔离层）

```
后台 subagent（真实 OS 进程）
    │
    ├── cwd = /tmp/claude-worktree-xxx/
    ├── git worktree add ...
    │
    └── 进程模型不变
        操作系统隔离 + git 工作目录隔离
```

进程隔离和 worktree 隔离是**正交的**：
- **后台 subagent** = OS 进程隔离 ✅
- **worktree** = 文件系统隔离（git worktree）+ 独立 cwd

#### 📊 总结

| Subagent 模式 | 真实 OS 进程？ | 实现机制 |
|---------------|---------------|----------|
| 🟢 **后台**（默认, v2.1.198+） | ✅ 是 | daemon 管理 worker 进程池 |
| 🔴 **前台**（旧模式） | ❌ 否 | 同一进程内嵌套 LLM 调用 |
| 👥 **Agent Teams** | ✅ 是 | tmux pane / 独立 claude.exe |
| 🛡️ **`isolation: "worktree"`** | 取决于后台/前台 | 附加 git worktree 隔离 |
| ☁️ **Remote (CCR)** | 云端独立 | 远程服务器上的独立容器 |

所以 "subagent 进程隔离" 的含义是：
> **宏观上**：后台 subagent 确实在**操作系统进程级别**隔离（各自独立进程、独立内存、独立 LLM 上下文）。
>


### 🤔 为什么用进程而不是线程？

这是一个常见的架构问题。答案是：**Node.js (V8) 是单线程事件循环模型 + Claude Code 需要进程级隔离。**

#### 🧵 Node.js 本质上是单线程的

Claude Code 基于 TypeScript/Node.js。V8 引擎运行在**单线程事件循环**上——无论多少个子 agent，同一个进程内的所有代码都跑在同一个线程里。虽然 Node.js 有 `worker_threads`，但进程和线程有本质区别：

| 特性 | Worker Threads | 独立进程 |
|------|---------------|---------|
| 内存空间 | **共享**（同一地址空间） | **隔离**（独立地址空间） |
| 崩溃影响 | ❌ 一个 worker 崩溃 → 整个进程挂 | ✅ 子进程崩溃不影响主进程 |
| 主进程退出后 | ❌ worker 随之消失 | ✅ daemon 继续管理 |
| 资源清理 | 手动，易泄漏 | OS 自动回收（文件句柄、内存、socket） |
| 当前工作目录 | 共享（互相踩踏） | 独立（各有各的 cwd） |

#### 🛡️ 原因 1：崩溃隔离（最关键）

subagent 执行的是**不可预知的 LLM 生成的代码**。模型可能产生无限循环、内存泄漏或异常系统调用：

```ascii
用线程：                         用进程：
┌── 主进程 ──┐                  ┌── 主进程 ──┐  ┌── worker 进程 ──┐
│ 线程 A     │                  │            │  │                │
│ 线程 B ──→ OOM                │            │  │ OOM → 被内核    │
│ 线程 C     │                  │  正常运行   │  │ 单独杀死        │
└── 全部被 kill ──┘             └────────────┘  └────────────────┘
                                    ✅ 不受影响
```

#### 🔄 原因 2：daemon 架构需要进程存活

线程**不能脱离所属进程存活**。用户关闭主窗口 → 进程退出 → 所有线程被 OS 强制回收。但进程可以被 daemon 独立管理：

```
用户按 Ctrl+C 退出主 claude.exe
    │
    ├── daemon（独立进程）：继续运行 ✅
    ├── worker A（独立进程）：继续执行 ✅
    │
    └── 线程：❌ 进程退出 → 线程全部消失
```

#### 🗂️ 原因 3：文件系统隔离（worktree）

使用 `isolation: "worktree"` 时，每个 subagent 有独立的 git worktree 和 cwd。线程共享 cwd——如果两个线程同时 `process.chdir()` 会互相踩踏。

#### 🔐 原因 4：安全隔离

进程有独立的：
- **文件描述符表**——一个 worker 打开的文件不会泄漏给其他 worker
- **环境变量**——可各自设置不同的 API key 或配置
- **安全令牌**——独立的 socket auth token

#### ⚡ 原因 5：真正并行

独立进程可以利用多核 CPU **完全并行地**执行：

```
核心 0: worker A ── LLM API 请求 ──→ 等待响应
核心 1: worker B ── LLM API 请求 ──→ 等待响应
核心 2: daemon ──→ 管理进程池、处理 IPC
```

#### 💡 一句话总结

> **线程 = 同一屋檐下分房住**（共享水电，一个着火全完蛋）
>
> **进程 = 独立别墅各过各的**（各走各的门，烧了也不影响邻居）
>
> Claude Code 选进程方案是因为 subagent 执行的是**不可信的 LLM 生成代码**，必须确保一个 subagent 崩溃不会影响整个系统。

> **微观上**：前台 subagent 只是同一进程中的**逻辑隔离**（独立的对话上下文窗口，不是 OS 进程）。

### 📨 消息通信 (SendMessage)
```typescript
// 向指定 agent 发送消息
SendMessage({to: string, message: string})
```
- 自动唤醒已停止的后台 agent
- 跨会话消息**不携带 user authority**（拒绝权限请求）
- v2.1.76 后: `resume` 参数移除，统一使用 `SendMessage`

### 🔐 权限控制
- `mode` 参数支持: `auto`, `plan`, `acceptEdits`, `bypassPermissions`, `default`, `dontAsk`
- 小 agent (< 3 个额外工具): 自动进入 `bypassPermissions` 模式
- 子 agent 继承父 session 的 thinking 配置

### 💾 持久化与恢复
- 会话保存到磁盘
- 支持 `--resume` 恢复
- 后台进程通过 daemon 机制存活（包括 Windows 句柄传递）

### ⏱️ Subagent 存活时间管理

主 Agent 通过 `Agent` 工具的 `run_in_background` 和 `isolation` 间接影响生命周期，但**没有直接的 timeout/TTL/max_turns 参数**。subagent 本质是**任务驱动的**——任务完成就结束。

#### ✅ 主 Agent 能控制的

| 🎮 控制手段 | 工具/方式 | 效果 |
|----------|-----------|------|
| 🏃 运行模式 | `run_in_background` | 决定进程模型 |
| 🛑 终止 | `TaskStop({task_id})` | 立即终止 subagent，级联终止其子 subagent |
| 📨 唤醒 | `SendMessage({to: name})` | 唤醒已停止的 subagent 继续工作 |

#### ❌ 主 Agent 不能控制的

- **timeout/TTL** — 没有硬性超时参数
- **max_turns** — 没有轮次上限
- **系统级回收** — daemon/OS 自主决定

#### 🔄 5 种存活场景

**📗 场景 1：后台 subagent — 正常运行**
```
Agent({prompt, run_in_background: true})
       │
       ▼
┌────────────────┐
│ daemon 分配     │
│ worker 进程     │
└────┬───────────┘
     │
     ▼ 执行任务...
     ├── 任务完成 ✔ → 通知主 agent → worker 回收
     ├── 遇到障碍 ❌ → "Needs attention"，等待处理
     └── 收到 TaskStop → 立即终止 → 清理 worktree/会话
```
存活时间 = **任务执行时间 + 结果通知时间**。无硬性上限。

**📘 场景 2：后台 subagent — 主进程退出后**
```
主 claude.exe 被关闭
    │
    ├── daemon 继续运行
    │    ├── subagent worker 继续执行（不受影响）
    │    └── 完成后保留在 "completed" 列表
    │
    └── 下次 `claude agents` 打开 → 可查看结果 / `--resume` 恢复
```
存活时间 = **不受主进程影响**。daemon 独立管理。

**📙 场景 3：前台 subagent（旧模式）**
```
Agent({run_in_background: false})
       │ 同一进程内阻塞等待
       ├── subagent 完成 → 返回结果
       └── 主 agent 被关闭 → subagent 随之终止
```
存活时间 = **与主进程绑定**。主进程退出，subagent 立即消失。

**📕 场景 4：Agent Teams（tmux 模式）**
```
Leader 进程退出
    ├── tmux pane 中的 teammate 继续运行
    ├── 可通过 `claude agents` 重新附加
    └── 未被杀死，除非显式 stop
```
存活时间 = **独立于 leader 进程**。

**📔 场景 5：subagent 嵌套 subagent**
```
subagent A
    ├── Agent({prompt}) → subagent B（后台）
    ├── A 完成 → B 继续运行（后台任务独立）
    └── A 被 stop → B 也被级联终止
```
存活时间 = **独立运行，但父 agent 被 stop 时会级联终止**。

#### 🗑️ 系统级回收机制

| 🗑️ 回收机制 | 触发条件 | 效果 |
|----------|----------|------|
| **30 天清理** | 会话 > 30 天不活跃 | 删除 transcript 历史 |
| **内存压力回收** | 系统内存不足 | 杀死 idle 后台 shell（可禁用） |
| **daemon 重启恢复** | daemon 崩溃/更新 | 自动恢复 worker，从断点继续 |
| **orphan 清理** | daemon 发现异常 | 清理 daemon.lock、socket auth token |
| **worktree 清理** | agent 完成/被杀 | 自动 `git worktree remove` |
| **Stop 持久化** | 用户从面板停止 | 标记为 stopped，重启后不复活 |
| **空闲面板隐藏** | 30 秒无活动 | 从 agent 面板折叠（非杀死） |

#### 🎮 用户可操作的寿命管理命令

| ⌨️ 命令/操作 | 效果 |
|-----------|------|
| `TaskStop({task_id})` | 停止指定 subagent |
| `claude stop` | 停止所有后台 agent |
| `claude agents` → 选择 → `x` | 从面板停止 |
| `←←` (背景化) | 主会话转入后台，subagent 继续运行 |
| `Esc Esc` | 取消空闲提示（不会停止后台 agent） |
| `Ctrl+C` / `Ctrl+X Ctrl+K` | 停止后台 agent |

#### 📊 总结

```
主 Agent 对 subagent 寿命的控制力
    │
    ├── 能控制的
    │   ├── run_in_background     → 决定进程模型（前台/后台）
    │   ├── TaskStop              → 随时终止
    │   └── SendMessage           → 唤醒/恢复
    │
    ├── 不能控制的
    │   ├── timeout/TTL           → 没有硬性超时参数
    │   ├── max_turns             → 没有轮次上限
    │   └── 系统级回收            → daemon/OS 自主决定
    │
    └── subagent 的默认寿命规则
        ├── 后台: 任务完成 → 结束；不被杀死 → 持续运行
        ├── 前台: 与主进程同生共死
        ├── teams: 独立于 leader
        └── 嵌套: 随父级联终止
```

> **核心结论**：主 Agent **不能直接设置 "存活时间"**，但可以通过 `run_in_background`、`TaskStop`、`SendMessage` 间接控制生命周期边界。subagent 本质是任务驱动的——任务多久完成就活多久。

## 🔗 工具链

Subagent 使用 **MDI (Model-Directed Invocation)**——LLM 决定何时调用 `Agent` 工具，运行时负责：
- 进程编排与调度
- 输出收集与汇总
- 错误处理与重试
- 权限管理

## 📅 版本演化关键节点

| 版本 | 变更 |
|------|------|
| v2.1.32 | Agent Teams research preview |
| v2.1.76 | 移除 `resume` 参数，统一 `SendMessage` |
| v2.1.100 | 移除 TeamCreate/TeamDelete，隐式团队；`Tool(param:value)` 语法 |
| v2.1.105 | subagent_type 大小写/分隔符不敏感匹配 |
| v2.1.145 | 修复 worktree 隔离限制 |
| v2.1.148 | agent frontmatter 支持 `effort`、`hooks`、`mcpServers` |
| v2.1.150 | 结构化输出修复 |
| v2.1.154 | Dynamic Workflow 引入 |
| v2.1.167 | foreground 深度限制 5 级 |
| v2.1.198 | 默认后台运行；agent frontmatter `mcpServers` 加载 |
| v2.1.x | 持续修复: API 错误报告、面板显示、深度追踪、权限继承等 |

## 🤝 三机制关系：Subagent vs Dynamic Workflow vs Agent Teams

> 🍳 **一句话比喻**
>
> | 机制 | 比喻 | 说明 |
> |------|------|------|
> | **Subagent** | 🏠 **家庭厨房** | 老板直接吩咐帮手"去把葱切了" — 一对一指令，单向委派 |
> | **Dynamic Workflow** | 🏭 **中央厨房流水线** | 经理设计好 SOP 流程卡，每个站点按流程自动执行 — 脚本编排 |
> | **Agent Teams** | 👨‍👩‍👧‍👦 **餐厅后厨团队** | 厨师长、配菜员、炒锅师傅各司其职，互相喊话配合 — 双向通信 |

### 底层关系

三者底层调用的是**同一个** `Agent` 工具，只是 API 形态不同：

```ascii
Subagent 的 Agent() 工具（基础 API）
    │
    ├── Agent Teams = Agent() + name 参数
    │   （多了一个名字，队友之间可以互相 SendMessage）
    │
    └── Dynamic Workflow = agent() DSL
        （封装简化，去掉了 description/subagent_type，加了 schema 输出校验）
```

### API 参数对比

| 参数 | Subagent `Agent()` | Agent Teams `Agent()` | Dynamic Workflow `agent()` |
|------|:---:|:---:|:---:|
| `prompt` | ✅ 必需 | ✅ 必需 | ✅ 必需 |
| `description` | ✅ 必需 | ✅ 必需 | ❌ |
| `name` | ❌ 可选 | ✅ **必需** | ❌ |
| `subagent_type` | ✅ 支持 | ✅ 支持 | ❌ |
| `model` | ✅ 支持 | ✅ 支持 | ✅ 支持 |
| `isolation` | ✅ 支持 | ❌ | ✅ 支持 |
| `schema` | ❌ | ❌ | ✅ **JSON Schema 校验** |
| `run_in_background` | ✅ 支持 | ❌ 默认后台 | ❌ 始终后台 |

### 选择指南

| 场景 | 用哪个 | 原因 |
|------|--------|------|
| 🏠 简单的"派个人干活"，单向委派 | **Subagent** | 最轻量，参数最全 |
| 🏭 复杂多步骤编排（10-200 agent） | **Dynamic Workflow** | phase/parallel/pipeline 编排 + schema 校验 |
| 👨‍👩‍👧‍👦 agent 之间需要双向对话 | **Agent Teams** | SendMessage 双向通信，可寻址命名 |
| 📦 引用持久化定义好的 agent | **Subagent / Agent Teams** | 两者都支持 `subagent_type` |

## 🔗 相关链接

- [[Dynamic-Workflow-Mechanism]] - 大规模编排
- [[Agent-Teams-Mechanism]] - 多 agent 协作
- [[MOC]] - 返回索引
