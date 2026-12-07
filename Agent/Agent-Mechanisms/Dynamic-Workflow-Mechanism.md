---
tags: [type/source-analysis, domain/agent/claude-code, domain/agent/workflow, entity/ultracode, domain/agent/mechanism, domain/compiler]
created: 2026-07-07
---

# 🏭 Dynamic Workflow (Ultracode) 机制

## 目录

- [[#📖 概述\|📖 概述]]
- [[#🔀 Workflow 的本质：有向无环图（DAG）\|🔀 Workflow 的本质：DAG]]
- [[#📋 类型定义\|📋 类型定义]]
- [[#📜 工作流脚本 DSL\|📜 工作流脚本 DSL]]
  - [[#📄 元数据声明\|📄 元数据声明]]
  - [[#🔧 核心 API\|🔧 核心 API]]
  - [[#⚙️ agent() 参数\|⚙️ agent() 参数]]
- [[#▶️ 执行流程\|▶️ 执行流程]]
- [[#🔧 关键技术细节\|🔧 关键技术细节]]
  - [[#📜 脚本执行模型\|📜 脚本执行模型]]
  - [[#♻️ 恢复机制 (resumeFromRunId)\|♻️ 恢复机制]]
  - [[#📐 结构化输出 (schema)\|📐 结构化输出]]
  - [[#☁️ 远程执行\|☁️ 远程执行]]
  - [[#📦 Workflow 注册\|📦 Workflow 注册]]
  - [[#📊 进度可视化\|📊 进度可视化]]
- [[#🎯 适用场景：什么时候用 Dynamic Workflow？\|🎯 适用场景]]
  - [[#🌲 决策树\|🌲 决策树]]
  - [[#💡 三句话总结\|💡 三句话总结]]
- [[#📅 版本演化关键节点\|📅 版本演化]]
- [[#🔗 相关链接\|🔗 相关链接]]
- [[#🤝 三机制关系：Dynamic Workflow vs Subagent vs Agent Teams\|🤝 三机制关系]]

---

## 📖 概述

Dynamic Workflow 是 Claude Code v2.1.154 引入的大规模编排机制。允许用户编写 JavaScript DSL 脚本，让 Claude 在后台跨 **tens to hundreds** 个子 agent 编排执行复杂任务。

> 💡 **一句话**：建一条自动化流水线，几十个工位同时开工。
>
> 🔑 触发关键词: v2.1.154 为 `workflow`，v2.1.148+ 重命名为 `ultracode`（紫色高亮）

## 🔀 Workflow 的本质：有向无环图（DAG）

Dynamic Workflow 的本质是将 agent 作为**节点**，依赖关系作为**边**，构成一个**带阶段（phase）的有向无环图**。

```
Phase 1: 分析
    │
    ├── agent("分析模块A")
    ├── agent("分析模块B")      ← 并行执行，无互相依赖
    └── agent("分析模块C")
    │
Phase 2: 决策（依赖 Phase 1 所有输出）
    │
    └── agent("生成汇总报告")
    │
Phase 3: 实施（依赖决策结果）
    │
    ├── agent("修改A")
    └── agent("修改B")          ← 再次并行
```

在 DSL 中的表达：

```javascript
export const meta = {
  name: "code-review-workflow",
  phases: ["analysis", "decision", "implementation"]
};

// Phase 1 - 并行分析
phase("analysis", () => {
  parallel([
    agent({ prompt: "分析模块A...", schema: analysisSchema }),
    agent({ prompt: "分析模块B...", schema: analysisSchema }),
    agent({ prompt: "分析模块C...", schema: analysisSchema })
  ]);
});

// Phase 2 - 汇总决策（依赖 phase 1 结果）
phase("decision", () => {
  agent({ prompt: "基于分析结果生成修改方案..." });
});

// Phase 3 - 并行实施
phase("implementation", () => {
  parallel([
    agent({ prompt: "修改A...", isolation: "worktree" }),
    agent({ prompt: "修改B...", isolation: "worktree" })
  ]);
});
```

### 关键节点都是 agent，边是数据流

| 🧩 概念 | Workflow DSL 表达 | 说明 |
|------|-------------------|------|
| 🟢 **节点** | `agent(...)` | 每个节点是一个独立 agent 执行单元 |
| 🔀 **并行边** | `parallel([...])` | 多个 agent 同时执行，无数据依赖 |
| ➡️ **串行边** | `pipeline([...])` | agent 输出传递给下一个 agent |
| 🚧 **阶段屏障** | `phase("name", () => ...)` | 前序 phase 所有 agent 完成后才进入下一阶段 |

> 但有隐含限制：workflow 的图结构是**分阶段的 DAG**（每阶段内可任意 parallel，阶段间串行），不是任意拓扑的图。agent 之间的**数据流**通过 pipeline 串行传递，parallel 无依赖并发，phase 形成阶段屏障。

## 📋 类型定义

```typescript
interface WorkflowInput {
  script?: string;           // 自包含的工作流脚本
  name?: string;             // 预定义工作流名（内置或 .claude/workflows/）
  args?: { [key: string]: unknown };  // 传入脚本的参数
  scriptPath?: string;       // 磁盘上的脚本文件路径（优先于 script 和 name）
  resumeFromRunId?: string;  // 从之前的 run 恢复
}
```

输出:
```typescript
interface WorkflowOutput {
  status: "async_launched" | "remote_launched";
  taskId: string;              // 注册的后台任务 ID
  taskType: "local_workflow" | "remote_agent";
  workflowName?: string;
  runId?: string;              // 用于 resumeFromRunId
  transcriptDir?: string;      // 子 agent 转录目录
  scriptPath?: string;         // 持久化脚本路径（可修改后重提交）
  sessionUrl?: string;         // remote_launched 时的 CCR URL
  error?: string;              // 语法检查失败时
}
```

## 📜 工作流脚本 DSL

### 📄 元数据声明

```javascript
export const meta = {
  name: "my-workflow",
  description: "描述工作流功能",
  phases: ["phase1", "phase2"]  // 阶段定义
};
```

### 🔧 核心 API

| 🔧 函数 | 作用 |
|------|------|
| `🧑‍💻 agent({prompt, schema?, model?, isolation?, ...})` | 派发一个子 agent 执行任务 |
| `🔀 parallel([...tasks])` | 并行执行多个 agent |
| `➡️ pipeline([...steps])` | 串行流水线（上一步输出传入下一步） |
| `🚧 phase("name", () => { ... })` | 阶段分组，用于进度显示 |

### ⚙️ agent() 参数

```javascript
// 结构化输出
agent({
  prompt: "分析代码库...",
  schema: {                        // JSON Schema 验证输出
    type: "object",
    properties: { result: { type: "string" } }
  }
})

// 隔离执行
agent({
  prompt: "执行有风险的操作...",
  isolation: "worktree"           // 在 git worktree 中隔离执行
})

// 模型指定
agent({
  prompt: "...",
  model: "sonnet"                 // 覆盖模型选择
})
```

## ▶️ 执行流程

```
Main Agent ──"ultracode" trigger──→ Workflow 工具
                                         │
                                   解析脚本 meta
                                   语法检查 (失败返回 error)
                                         │
                                    ┌────┴────┐
                                    │         │
                                phase()    agent()/parallel()/pipeline()
                                    │         │
                                    ▼         ▼
                             Workflow Runtime (后台任务)
                                    │
                               ┌────┼────┐
                               │    │    │
                          agent() parallel() agent()
                           │       │       │
                           ▼       ▼       ▼
                         Transcripts → outputFile
```

## 🔧 关键技术细节

### 📜 脚本执行模型

1. **脚本注入**: 通过 `script` 字符串参数或 `scriptPath` 文件路径提供
2. **语法检查**: 执行前验证 JavaScript 语法和 DSL API 使用
3. **持久化**: 每个 Workflow 调用将脚本持久化到 session 目录，返回 `scriptPath`
4. **迭代开发**: 用户可以通过 `Edit`/`Write` 修改脚本文件，用 `scriptPath` 重新提交（无需重发完整脚本）

### ♻️ 恢复机制 (resumeFromRunId)

- 已完成的 `agent()` 调用（prompt 和 opts 未变）→ 缓存命中，跳过重跑
- 仅编辑过或新增的调用 → 重新执行
- 恢复前需先用 `TaskStop` 停止之前的 run

### 📐 结构化输出 (schema)

- `agent({schema})` 使用 JSON Schema 验证 agent 输出
- 验证失败自动重试，**5 次后 abort**（v2.1.159 修复）
- v2.1.150: 修复了一次成功的 `StructuredOutput` 调用后模型无限重调的问题

### ☁️ 远程执行

- `remote: true` → 通过 CCR (Claude Code Remote) 在云端执行
- 返回 `sessionUrl` 用于查看远程会话

### 📦 Workflow 注册

| 来源 | 路径 | 优先级 |
|------|------|--------|
| ⚙️ 内置工作流 | 编译进二进制 | 🟢 低 |
| 👤 用户工作流 | `.claude/workflows/<name>.js` | 🟡 中 |
| 🎯 动态脚本 | `Workflow({script})` 参数 | 🔴 高 |
| 📂 项目工作流 | 最近的 `.claude/workflows/` | 🟣 最高 |

### 📊 进度可视化

- `WorkflowOutput.transcriptDir`: 子 agent 转录目录
- `phase()`: 按阶段显示进度
- `/workflows`: 查看所有运行（v2.1.144+ 支持直接打开）

## 🎯 适用场景：什么时候用 Dynamic Workflow？

### ✅ 适合的场景

| 场景 | 为什么用 Workflow | 推荐 agent 数量 |
|------|-------------------|----------------|
| **大规模代码审查** | 几十个文件各自 review → 汇总 | 20-50 |
| **多维度研究** | 搜索不同方向 → 汇总 → 交叉验证 → 写报告 | 10-30 |
| **复杂重构** | 分析依赖 → 规划步骤 → 分批修改 → 验证 | 10-100+ |
| **批量测试生成** | 对每个函数/模块生成测试 → 汇总覆盖率 | 50-200 |
| **文档生成** | 并行分析源码 → 各模块文档 → 合编成册 | 10-50 |
| **多语言翻译** | 分语言并行翻译 → 术语检查 → 格式化 | 10-20 |
| **数据处理 Pipeline** | 提取 → 清洗 → 转换 → 加载（每步可并行） | 随数据量伸缩 |
| **安全审计** | 并行扫描不同维度 → 聚合分析 → 生成报告 | 5-30 |

### 🌲 决策树

```
任务需要分解成多个子任务？
    │
    ├── NO → 直接对话，不需要 agent 机制
    │
    ├── 1-3 个子任务 → Subagent（Agent tool）
    │   示例: "分析错误日志" + "提出修复方案"
    │
    ├── 4-10 个子任务，无复杂依赖 → Subagent + 手动协调
    │   示例: review 5 个文件，各自独立
    │
    ├── 10+ 子任务，需要分批分阶段 → Dynamic Workflow
    │   示例: 先分析全部 → 汇总 = 分批分类 → 实施修改
    │
    ├── 需要 agent 间双向对话/协商 → Agent Teams
    │   示例: "架构师"和"开发者"讨论 API 设计
    │
    └── 子任务数量不确定，CI/CD 类 → Cron / Background Job
        示例: 每天凌晨跑测试 + 发报告
```

### 📋 具体例子对比

```typescript
// 用 Subagent（简单委托）：1-3 个子任务
Agent({
  description: "修复这个bug",
  prompt: "在 src/ 中找到并修复内存泄漏..."
});

// 用 Workflow（大规模编排）：10+ 子任务，分阶段
// 先并行扫描 → 汇总分析 → 并行修复
phase("scan", () => parallel([
  agent({ prompt: "扫描依赖漏洞..." }),
  agent({ prompt: "扫描代码注入..." }),
  agent({ prompt: "扫描密钥泄露..." }),
]));
phase("analyze", () => agent({
  prompt: "汇总所有扫描结果，标记严重等级..."
}));
phase("report", () => agent({
  prompt: "生成安全审计报告..."
}));

// 用 Agent Teams（协同对话）：需要 agent 之间来回沟通
Agent({ name: "architect", prompt: "设计新 API 方案..." });
// 另一个 agent 可以 sendMessage 给 architect
```

### 💡 三句话总结

| 机制 | 💡 一句话 |
|------|--------|
| 🧩 **Subagent** | 派个手下干活 |
| 🏭 **Dynamic Workflow** | 建一条自动化流水线，几十个工位同时开工 |
| 👥 **Agent Teams** | 组个专家小组，让他们反复讨论 |

> **Workflow 的核心价值**在于**阶段化的并行-串行编排**。当你的任务可以拆成"先并行做A，汇总后再并行做B"这种模式时，就是使用 Dynamic Workflow 的最佳信号。

## 📅 版本演化关键节点

| 版本 | 变更 |
|------|------|
| v2.1.154 | 引入 dynamic workflows（关键词 `workflow`） |
| v2.1.148+ | 关键词重命名 `ultracode`，紫色高亮 |
| v2.1.159 | 修复 `agent({schema})` 5 次 abort |
| v2.1.150 | 修复结构化输出无限重调 |
| v2.1.145 | 修复 worktree 隔离限制 |
| 持续 | 进度面板修复、恢复机制完善 |

$DYN_SECTION


## 🤝 三机制关系：Dynamic Workflow vs Subagent vs Agent Teams

> 🍳 **一句话比喻**
>
> | 机制 | 比喻 | 说明 |
> |------|------|------|
> | **Dynamic Workflow** | 🏭 **中央厨房流水线** | 经理设计好 SOP 流程卡，每个站点按流程自动执行 — 脚本编排 |
> | **Subagent** | 🏠 **家庭厨房** | 老板直接吩咐帮手"去把葱切了" — 一对一指令 |
> | **Agent Teams** | 👨‍👩‍👧‍👦 **餐厅后厨团队** | 厨师长、配菜员、炒锅师傅各司其职，互相喊话配合 — 双向通信 |

### 底层关系

`agent()` 不是一个新的工具，而是对 `Agent()` 的封装：

```ascii
Subagent 的 Agent() 工具（基础 API）
    │
    ├── Agent Teams = Agent() + name
    │
    └── Dynamic Workflow = agent() DSL  ← 你在这里
        agent() 本质还是调 Agent()，但做了简化：
        - 去掉了 description（由脚本上下文推断）
        - 去掉了 subagent_type（不引用持久化定义）
        - 去掉了 run_in_background（始终后台，不需要配置）
        - 加了 schema（JSON Schema 输出验证——独有特性）
```

### `agent()` → `Agent()` 映射

```javascript
// Subagent / Agent Teams 中这样写
Agent({
  prompt: "分析代码库...",
  description: "...",           // ✅ 必需
  model: "sonnet",
  isolation: "worktree"
})

// Dynamic Workflow 中这样写 — 底层调的是同一个东西
agent({
  prompt: "分析代码库...",
  // ↑ 没有 description — 脚本本身就是描述
  model: "sonnet",
  isolation: "worktree",
  schema: { ... }               // ✅ 独有：输出校验
})
```

### API 参数对比

| 参数 | Dynamic Workflow `agent()` | Subagent `Agent()` | Agent Teams `Agent()` |
|------|:---:|:---:|:---:|
| `prompt` | ✅ 必需 | ✅ 必需 | ✅ 必需 |
| `schema` | ✅ **JSON Schema 校验** | ❌ | ❌ |
| `model` | ✅ 支持 | ✅ 支持 | ✅ 支持 |
| `isolation` | ✅ 支持 | ✅ 支持 | ❌ |
| `description` | ❌ | ✅ 必需 | ✅ 必需 |
| `subagent_type` | ❌ | ✅ 支持 | ✅ 支持 |
| `name` | ❌ | ❌ 可选 | ✅ **必需** |
| `run_in_background` | ❌ 始终后台 | ✅ 支持 | ❌ 默认后台 |

### 选择指南

| 场景 | 用哪个 | 原因 |
|------|--------|------|
| 🏭 复杂多步骤编排（10-200 agent） | **Dynamic Workflow** | phase/parallel/pipeline + schema 校验 |
| 🏠 简单的"派个人干活" | **Subagent** | 参数最全，灵活性最高 |
| 👨‍👩‍👧‍👦 agent 之间需要双向对话 | **Agent Teams** | SendMessage 双向通信 |

## 🔗 相关链接

- [[Subagent-Mechanism]] - 基础子 agent 机制
- [[Agent-Teams-Mechanism]] - 多 agent 协作
- [[MOC]] - 返回索引
