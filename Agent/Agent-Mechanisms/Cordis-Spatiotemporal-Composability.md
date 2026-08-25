---
tags:
  - paper
  - programming-paradigm
  - dynamic-composition
  - effects
  - coeffects
  - plugin
  - agent-harness
  - cordis
source: https://github.com/cordiverse/paper (A Programming Paradigm for Spatiotemporal Composability)
created: 2026-08-25
rating: ⭐⭐⭐⭐⭐
---

# A Programming Paradigm for Spatiotemporal Composability（Cordis）

> 北京大学 + DeepSeek-AI（Yifan Shi, Wei Zhang, Tianyi Cui），88 页，⭐2.8k。
> **核心问题**：现代软件（插件系统、自演化 Agent harness）需要**动态组合**（运行时加载/卸载/重配组件），但缺乏形式化基础。
> **核心答案**：把经典的 **effect（效应）/ coeffect（协效应）** 概念从编译期静态分析**提升为运行时机制**，形式化出「可逆效应」与「反应式协效应」，统一为一种编程范式，并实现为 **Cordis** 元框架（Koishi 聊天机器人框架的底座，4000+ 社区插件）。

## 一句话核心

> 组件在运行时被装上/卸下时，**时间维**要能完全回滚它的副作用（可逆效应），**空间维**要能声明并响应式管理组件间依赖（反应式协效应）——Cordis 把这两个保证从"程序员自觉"变成"运行时结构保证"。

---

## 1. 提出动机（Motivation）

### 两个正交维度

| 维度 | 问题 | 静态场景等价物 | 动态场景难点 |
|---|---|---|---|
| **时间可组合性**（Temporal） | 组件卸载时，其对共享环境的修改必须**完全安全地回滚** | 词法作用域（RAII、bracket 模式） | 长生命周期、有状态效应，作用域**不受词法约束** |
| **空间可组合性**（Spatial） | 组件间依赖要能**声明、发现、解析** | 模块导入解析 | 依赖在运行时**出现、消失、换身份** |

### 三个动机案例

1. **插件系统（VSCode）**：
   - 时间缺陷：扩展宿主进程**无法卸载单个扩展**——top 100 扩展中 87 个含可执行代码，移除必须重启整个宿主；deactivate 钩子只在进程终止时调用，且把"清理"与"创建"分离（违反关注点局部性）
   - 空间缺陷：`extensionDependencies` 几乎没人用（top 100 只有 7 个声明），因为扩展 API 只暴露固定扩展点（commands/views），无结构化依赖契约（exports 是 untyped any）

2. **自演化 Agent harness**（论文明确点题，与你我工作直接相关）：
   - 未来 harness 会**持续生成并部署对自身组件的修改**，且少有人类监督
   - 无时间可组合性 → 每次自修改都强制重启，丢弃进程内累积状态；更糟的是**一个有缺陷的自修改可能禁用掉恢复所需的进程本身**
   - 无空间可组合性 → 每个模块必须用 ad hoc 方式自己检测依赖变化；naive 代码替换可能**静默破坏依赖者**或引入**循环依赖**

3. **粗粒度变通方案的代价**：OS 提供进程级时间可组合性、容器编排提供服务级空间可组合性——但每次重启丢弃缓存/连接/部分计算，重建需秒到分钟；容器级编排无法表达**共享地址空间内**的组件依赖。粒度不匹配 → 需要在组件自身级别管理效应和依赖。

### 与现有 effect/coeffect 系统的差距

- **Effect 系统**（monadic、algebraic effects）：形式化计算如何*修改*环境——但只在词法固定作用域内做**编译期**分析
- **Coeffect 系统**（comonadic、graded）：形式化计算如何*依赖*环境——但注解在**执行前**就被验证
- 动态组合需要：对**运行时到达/离开**的组件、**持续演化**的上下文保证这些性质 → 必须把效应和协效应**物化为运行时可直接操作的结构**

---

## 2. 核心机制（Mechanism）

### 2.1 可逆效应（Revertible Effects）—— 时间可组合性

**核心思想**：每个效应是一个**带显式逆的上下文变换**：

```
effect: Γ → Γ × (Γ → Γ)
        变换函数  +  显式逆（undo 函数）
```

- 应用效应得到修改后的上下文 + 一个逆；把逆交还运行时 → 效应可追踪
- **扭复合幺半群**（twisted composition monoid）：`(f₁,g₁)∘(f₂,g₂) ≔ (f₁∘f₂, g₂∘g₁)`——正变换顺序复合，逆**反向累积**（后进先出回滚，类似栈）
- **效应上下文** `∂Γ ≔ Γ × (Γ→Γ)`：当前状态 + **累加器**（所有已执行效应的逆的复合）→ 恢复上下文到初始状态的函数
- 组件卸载 → 应用累加器 → **环境完整恢复到组合前状态**（结构性保证，不靠程序员自觉）

### 2.2 反应式协效应（Reactive Coeffects）—— 空间可组合性

**核心思想**：组件声明它需要的协效应**规格**，上下文每次变化都**通知**组件，按规格分类：

| 通知类型 | 含义 |
|---|---|
| **activating**（激活） | 依赖变得可用 → 组件激活 |
| **deactivating**（停用） | 依赖消失 → 组件停用 |
| **neutral**（中性） | 与组件无关的变化 → 忽略 |

- **协效应隔离**（isolation）：变化的只是声明键的解析结果
- **协效应拦截**（interception）：变化的如何使用绑定
- 一个依赖不可用的组件**保持不激活但不报错**，直到依赖出现

### 2.3 统一上下文范式（The Context Paradigm）

- 把效应上下文和协效应上下文统一为**单一 context 类型**
- 协效应上的**观察等价**（observational equivalence）为效应提供**独立性**（independence）——一个效应是否独立于其他组件，由协效应等价判定
- 构成一个**完整的编程范式**（区别于函数式/命令式/面向对象）

### 2.4 动态组合演算（Calculus of Dynamic Composition）

- 把两种机制结合为 **component** 概念 + **fiber**（组件生命周期实例）
- 操作语义覆盖：**withdrawal（撤出）/ iteration（迭代）/ asynchrony（异步）/ failure（失败）**
- 元理论（metatheory）保证：**preservation（保持）/ temporal composability / spatial composability / progress / confluence（合流）**
- **关键定理**：把 Cordis 应用当作"静态组装"来推理是合法的——orchestrator 添加→移除→替换→回滚后，系统到达的状态 = 一开始就写成最终组合的状态（**quiescent state 推理**）

### 2.5 Cordis 实现（三层）

```
┌─────────────────────────────────────────┐
│ 应用框架层：Koishi（聊天机器人框架）      │  ← 领域词汇
│  4000+ 社区插件验证                      │
├─────────────────────────────────────────┤
│ 组件加载器：声明式配置 + HMR              │  ← 配置树 + 热模块替换
│  (配置树/group/include 嵌套)             │
├─────────────────────────────────────────┤
│ 核心库：ctx.effect / ctx.get / ctx.set   │  ← 效应追踪 + 协效应解析
│  (所有上下文变更走 ctx.effect 单一入口)    │
└─────────────────────────────────────────┘
```

- **ctx.effect**：唯一上下文变更原语——协效应供给、组件实例化等一切操作都归约为它 → 任何操作自动追踪、卸载时自动回收
- **ctx[key] 属性访问**：TypeScript Proxy 实现协效应像原生属性一样访问
- **HMR**：开发时保存即热重载，保留缓存状态和存活连接
- **配置树**：声明式配置是系统加载的权威记录；group/include 让嵌套树保持在演算内

---

## 3. 效果（效果验证：Koishi 案例）

| 验证点 | 结果 |
|---|---|
| **表达力** | 单一元框架原语足以承载完整生产系统（Koishi 每个功能都是 context 原语上的插件，Koishi 本身只贡献聊天机器人领域词汇） |
| **通用性** | 同一模型在完全不同的运行时重现（Koishi web console 是第二个独立 Cordis 应用，组合浏览器原语） |
| **时间可组合性落地** | orchestrator 从控制台禁用插件 → 效应原地撤出；HMR 保存即重载且保留缓存/连接；**无经验作者也能获得有序清理，无需写 uninstall 路径**（关注点局部性由抽象一次性支付） |
| **空间可组合性落地** | IM 适配器/数据库驱动/功能插件构成真实依赖拓扑；运行时切换存储后端 → **只重新激活依赖被改变的组件**；依赖不可用则保持不激活不报错 |
| **开放生态** | 插件与依赖通常由不同作者编写，仅协调于连接它们的协效应 → 反应式协效应在独立贡献者生态中保持组装一致 |
| **局限（threats to validity）** | 单一生态、单一宿主语言；观察性证据而非对照实验；量化抽象开销是未来工作 |

---

## 4. 与 Agent / Hermes 工作的关联（启示）

这篇论文的 **1.2.2 节明确以自演化 Agent harness 为动机案例**——与你当前的工作线直接相关：

### 对 Hermes 的启示

1. **Hermes 的 skill/插件体系**本质是"组件动态组合"：
   - 装 skill = 加载组件（有副作用：改 system prompt、加工具）
   - 卸载 skill（curator archive）= 应完全回滚其副作用——当前 Hermes 卸载后 system prompt 变化会残留吗？Cordis 的"逆追踪"思想可参考
2. **Kanban 多 worker 协作** = 空间可组合性：worker 依赖的 profile/skill 出现、消失、换版本——反应式协效应（依赖不可用则停用不报错）比当前"spawn 失败即 block"更优雅
3. **自演化 skill**（上篇 [[Agent-Skill-Discovery-Papers]] 的方向）需要时间可组合性：自修改失败时**回滚到前一版本**是结构保证而非靠 checkpoint 自觉
4. **context 范式**：Hermes 的 session context 管理（compaction/branch）是"上下文类型"的朴素实现——Cordis 的统一 context + 观察等价提供了形式化基础

### 论文的讨论部分（§6）要点

- **系统边界**：acquisition（边界内，被追踪）vs emission（跨界，不被追踪）的区分
- **服务复用**：exclusive binding（切换服务瞬间扰动所有消费者）vs **service broker**（中介吸收扰动，更新 provider 不触发消费者重载）——跨进程也可用（RPC 保持接口，异步契约）
- **访问控制**：依赖声明 + 拦截约束组件可访问性；沙箱需外部机制
- **循环依赖与粒度**、**依赖类型与版本化**、**与语言/OS 协同设计**——均列为开放问题

---

## 5. 论文位置

| 维度 | 定位 |
|---|---|
| 理论贡献 | effect/coeffect 从静态类型系统 → 运行时机制（首次） |
| 工程贡献 | Cordis 元框架（v4）+ Koishi 生产验证（4000+ 插件） |
| 学科位置 | 编程语言理论（类型论/范畴论）+ 软件工程（动态组合） |
| 与既有工作的关系 | 扩展 effect/coeffect 系统（§7.1）、对比 OSGi 等动态组件平台（§7.3-7.4） |

## 相关链接

- 仓库: https://github.com/cordiverse/paper （paper.pdf 88 页）
- 框架: https://github.com/cordiverse/cordis（Koishi 的底座）
- 案例: https://koishi.chat（4000+ 插件聊天机器人框架）
- [[Agent-Skill-Discovery-Papers|Agent Skill 自动发现论文]]（自演化技能的方向）
- [[Hermes-Kanban-Mechanism|Hermes Kanban 机制]]（多组件协作）
- [[FlashInfer-Paper|FlashInfer 论文笔记]]（另一篇北大系论文）
