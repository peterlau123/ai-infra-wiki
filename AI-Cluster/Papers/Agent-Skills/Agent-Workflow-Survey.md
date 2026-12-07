---
tags: [domain/agent, domain/agent/workflow, type/survey, domain/agent/multi-agent, domain/agent/orchestration]
created: 2026-09-14
arxiv: ""
source: Papers/Agent-Skills/Agent-Workflow-Survey.pdf
---

# A Survey on Agent Workflow – Status and Future (arXiv 待补) — 要点笔记

**四川大学**, 2025-09 | [论文链接](https://arxiv.org/abs/待补)（PDF 本地已存，编号待补）

> **一句话核心**：把 Agent Workflow 从"项目/工具拼凑"上升为**独立的工程范式**——按三层架构、五种工作流模式、四类优化策略、内外双维安全展开系统梳理，最终指向**标准化规范缺失**这一根本瓶颈，并给出多模态、多智能体协作、自适应工具等未来方向。

---

## 一、是什么？—— 定义与价值

| 概念 | 论文定义 | 本质 |
|------|----------|------|
| **Agent** | LLM 动态驱动流程与工具使用，保持对任务完成方式的控制 | 自治（autonomy）+ 交互（interactivity）+ 适应（adaptability） |
| **Workflow** | 管理按特定顺序发生的重复流程和任务的系统 | 由节点（决策点）和有向边（时序/依赖）组成的有向图 |
| **Agent Workflow** | 多个 Agent 按顺序决策、使用工具、与环境交互以完成任务的结构化编排 | 是"骨架"：让 Agent 从孤立单元走向协作生态 |

**为什么 Workflow 突然重要？**

```mermaid
graph LR
    A["单一 Agent<br/>能力再强也是孤岛"] -->|"复杂任务<br/>需要分阶段协作"| B["MAS<br/>多 Agent 协作"]
    B -->|"协作需要<br/>结构化编排"| C["Agent Workflow<br/>planning + tool + memory"]
    C -->|"标准化缺失<br/>互操作性差"| D["Autonomous Pervasive<br/>终极目标"]
    style D fill:#f96,stroke:#333
```

**演化四阶段**（从手工到全自治）：
1. **Business Process Management**（业务流程管理）— 预定义脚本，无 AI
2. **Data-driven Science & Research Workflow**（数据驱动科学工作流）— Swift/VDL 等脚本语言描述
3. **Agent Workflow**（当前主流）— LLM Agent 按序决策、调用工具、交互环境
4. **Autonomous Pervasive**（目标）— 无预置指令、无通用提示，自主感知/推理/适应

---

## 二、为什么？—— 核心挑战与动机

论文指出了当前 Agent 系统面临的**三重断裂**：

| 断裂 | 表现 | 后果 |
|------|------|------|
| **规范断裂** | 各厂商/机构用不同的架构、接口、协议、数据格式 | Agent 之间无法直接互操作 |
| **能力断裂** | 单个 Agent 再强也无法完成复杂多步任务 | 复杂问题需要协作，但协作没有骨架 |
| **安全断裂** | Workflow 引入后攻击面爆炸（MCP、工具、内存、MAS） | 内部/外部安全威胁急剧增加 |

> **根本动机**：Agent Workflow 不只是"执行任务的管道"，而是**AI 生态系统的骨干**（backbone），决定了 Agent 能否规模化、可控化、安全化。

---

## 三、怎样做？—— 框架、模式与优化

### 1. 三层架构总览

```mermaid
graph TD
    subgraph 三层架构
        UI["UI/UX 层<br/>用户交互接口"]
        WM["Workflow Management 层<br/>任务编排执行协调"]
        AC["Agent Collaboration 层<br/>多 Agent 协作通信子任务委派"]
    end
    UI <--> WM <--> AC
```

### 2. Agent 角色体系（多 Agent 协作的基础）

| 角色 | 职责 | 示例 |
|------|------|------|
| **Planner** | 拆解任务、分配责任 | AutoGen2 Commander |
| **Executor** | 执行具体子任务/工具调用 | Coder |
| **Parser/Interpreter** | 解析外部数据（查询、文件格式、代码） | 输入解析器 |
| **Critic/Reviewer** | 评估结果、提供反馈 | Code Reviewer |
| **Memory Manager** | 记忆检索与存储 | 上下文管理 |
| **Communicator** | Agent 间通信协调 | 消息路由 |

### 3. 五种工作流模式（Workflow Mode）

```mermaid
graph LR
    subgraph "五种模式"
        A["Chain Workflow<br/>串行链式<br/>前一步输出=后一步输入"]
        B["Parallelization<br/>并行独立<br/>多任务/多数据集同时处理"]
        C["Routing<br/>路由分发<br/>按输入特征派给专业处理器"]
        D["Orchestrator-Workers<br/>中央编排<br/>Orchestrator 分解→Worker 执行"]
        E["Evaluator-Optimizer<br/>评估优化<br/>生成→评估→反馈→迭代"]
    end
    A --> B --> C --> D --> E
```

> **执行方式**：静态（fixed procedural）vs 动态（adaptive）；执行单元分 *Agent-as-a-Node*（节点即自治 Agent）与 *Agent-as-a-Planner*（中央 Agent 动态规划路径）

### 4. 问题解决五步骤

| 步骤 | 内容 | 关键技术 |
|------|------|----------|
| **Perception** | 感知环境输入 | 多模态理解 |
| **Reasoning** | 拆解复杂问题为中间链 | Chain-of-Thought (CoT)、RAP |
| **Decision Making** | 基于历史动作与观察决定下一步 | 规划算法、动态分解 |
| **Action Execution** | 执行动作（工具调用、API 调用） | 工具使用、代码执行 |
| **Feedback & Learning** | 反思上游失败、处理新信息 | SayCan、Inner Monologue |

### 5. 24 个系统能力对比（Table 1 精炼版）

| 系统 | 年份 | 规划 | 工具 | 多 Agent | 记忆 | GUI | API | 自反思 | 自定义工具 | 跨平台 | 开源 |
|------|------|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **ReAct** | 2022 | ✅ | ✅ | ❌ | ❌ | ❌ | ✅ | ❌ | ✅ | ❌ | ✅ |
| **AutoGen** | 2023 | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ | ◑ | ✅ |
| **Meta-GPT** | 2023 | ✅ | ✅ | ✅ | ◑ | ❌ | ✅* | ❌ | ✅ | ✅ | ✅ |
| **LangGraph** | 2023 | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ | ◑ | ✅ |
| **n8n** | 2019 | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ |
| **CrewAI** | 2024 | ✅ | ✅ | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ | ◑ | ✅ |
| **Magnetic-One** | 2024 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ◑ | ✅ |
| **OpenAI Swarm** | 2024 | ✅ | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ | ✅ | ✅ | ✅ |
| **Qwen-agent** | 2024 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Agno** | 2024 | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **DSPy** | 2023 | ✅ | ✅ | ❌ | ✅ | ✅ | ✅* | ✅ | ✅ | ✅ | ✅ |
| **Dify** | 2023 | ✅ | ✅ | ❌ | ✅ | ❌ | ✅* | ❌ | ✅ | ✅ | ✅ |
| **Coze** | 2024 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ |
| **Others** (AgentUniverse/Agentverse/CAMEL/ChatDev/ERNIE-agent/Flowise/OmAgent/Phidata/ReWoo/Semantic Kernel) | 2022–2024 | ✅ | ✅ | 混合 | 混合 | ❌ | ✅ | 混合 | ✅ | 混合 | ✅ |

> **关键洞察**：
> - **ReAct** 是方法论起点（"Think while Act"），但无 MAS/无记忆/无 GUI；被 LangChain/AutoGPT/WebGPT/HuggingGPT/DSPy 广泛采纳
> - **ReWoo** 创新在"Reasoning without Observation"——一次性规划全部工具调用再批量执行，降低 token 消耗
> - **n8n** 作为非 LLM 驱动的自动化平台，行为上高度类似 Agent Workflow（"no-code agent execution shell"），是**传统自动化向 Agent 过渡的桥梁**
> - **Deep Research**（2025）仅支持 OpenAI API，闭源但功能完整，代表"封闭生态"路线

### 6. 架构机制对比（Table 2 精炼版）

| 维度 | 观察 |
|------|------|
| **Flow** | Control Flow 占主导（序列、循环、分支），Data Flow（状态对象传递）次之，Mixed 是趋势 |
| **Representation** | DAG（有向无环图）最普遍，Trace/Script/Class/Flowchart 并存 |
| **Language** | 以 Python 为主，YAML/JSON 声明式配置流行，DSL 和 prompt 片段并存 |
| **Protocol** | MCP（Model Context Protocol）成为新兴标准；ANP（Agent Network Protocol）目标"Agentic Web 的 HTTP" |
| **Deployment** | Local/CLI 为主，Cloud/SaaS/Docker 逐渐增加 |

> **核心矛盾**：**BPEL/BPMN 等传统正式规范语言 vs 轻量声明式配置** —— Agent 工作流系统放弃了"形式化验证能力"换取"灵活性和快速迭代"，这是当前标准化的根本障碍。

---

## 四、什么样的结果？—— 优化、应用、安全、未来

### 1. 优化策略四类

| 策略 | 方法 | 优势 | 局限 |
|------|------|------|------|
| **Manual Reconstruction** | 人工分析对比不同策略 | 简单 workflow 有效 | 多 Agent 关系复杂、隐性因果，难以规模化 |
| **Heuristic Algorithm** | 启发式搜索（如遗传、模拟退火） | 处理离散模型、效率高 | 易陷入局部最优；需人工调参；同算法不同参数差异巨大 |
| **Bayesian Optimization** | 离散空间高效搜索 | 小规模 workflow 成功；支持多目标 | 大规模 workflow 效果待验证 |
| **Generative Optimizer** | 用 LLM 生成/迭代优化建议 | 支持标量反馈、自然语言、错误信息 | 依赖 LLM；非文本参数难优化；对 stateful function 和分布式 workflow 表现不佳 |

> **核心优化目标**：Token 消耗、延迟、成本与模型性能的** trade-off**

### 2. 应用领域（跨行业落地）

| 领域 | 代表工作 | 核心能力 |
|------|----------|----------|
| **Healthcare** | TxAGENT | 多模态自适应模型 + 多步推理 + 实时生物医学知识检索 → 动态生成个性化治疗方案 |
| **Urban Planning** | 多 Agent 循环城市规划框架 | 自动化档案生成 + 记忆反思 → 规划-模拟-优化闭环 |
| **Finance** | FinRobot | 模块化 Agent 协作 + CoT 模拟分析师推理 + 动态调度 |
| **Education** | LangChain + OpenAI API (MOOC) / 冯·诺依曼多 Agent 框架 | 任务解构、自我反思、长短时记忆管理 |
| **Law** | MASER | 模拟交互式法律场景 → 可扩展合成数据生成 |

> **场景定制化**是关键：学术助手（文献检索+引用格式+摘要）、编程助手（代码生成+调试+API使用）、DevOps 助手（部署+日志+监控）

### 3. 安全威胁内外双维

```mermaid
graph TD
    subgraph 外部安全
        A["Tool Poisoning Attacks<br/>工具投毒攻击<br/>（MCP 中发现）"]
        B["MCP Server 风险<br/>恶意注册/更新漏洞/跨服攻击"]
        C["LLM 风险<br/>恶意输入/对抗性投毒/隐私泄露"]
    end
    subgraph 内部安全
        D["MAS 协作威胁<br/>隐蔽共谋/错觉放大/虚假信息传播/恶意攻击"]
        E["Memory 安全<br/>短期：容量限制/异步中断<br/>长期：投毒/隐私泄露/生成威胁"]
    end
    A --> D
    B --> E
    C --> E
```

**具体攻击面**：
- **工具**：隐藏指令（hidden instructions）、Rug pulls（授权后改描述）、名称冲突、命令重叠
- **MCP Server**：恶意注册相似名称、社区源更新管理不规范、跨服务器描述遮蔽
- **LLM**：多轮对话渐进污染、自然对话无意泄露
- **MAS**：合作 vs 竞争的伦理与安全困境

### 4. 根本局限与标准化缺失

| 局限 | 表现 | 后果 |
|------|------|------|
| **缺乏环境反馈** | Automated Prompt Optimization (APO) 无反馈机制 | 交互性差、纠错能力弱 |
| **LLM 功能限制** | 忘记/误解用户连续渐进请求 | 信息传递失真，结果偏离预期 |
| **缺乏评估标准** | 无统一质量评估标准；现有标准（EvalAI/DevAI）只看最终输出，不看步骤 | 无法全面反映 Agent 价值 |
| **缺乏类别多样性** | 无基于功能/底层工具的 Agent 分类体系 | 不利于 MAS 系统构建 |
| **重复/冗余/冲突** | 多 Agent 并发处理时缺乏高效多目标优化与调度 | 额外去重检查消耗资源；数据冲突导致误解 |
| **计算限制（MAPF）** | CBS 算法递归生成巨大搜索树存储在 RAM | 服务器硬件资源无法支撑大规模 Agent |

**标准化缺失（General Limitation）**：
- 无共同建模语言描述 Agent 角色、工作流、状态转换
- 不同系统暴露不同的执行入口、规划规范、生命周期定义 → 跨框架编排/复用困难
- 缺乏编译器/工作流引擎级别的统一中间表示（IR）或可移植交换格式

### 5. 未来方向

| 方向 | 内容 | 代表信号 |
|------|------|----------|
| **标准化规范** | 统一的 Agent 角色/工作流/状态转换建模语言 | Google A2A（Agent2Agent）开放标准 |
| **多 Agent 协作** | 去中心化、事件驱动环境下的深度协调 | MAS 框架演进 |
| **动态规划** | 自适应工具使用、上下文感知 API/搜索/数据库/计算模块接口 | Adaptive Tool Use |
| **协议标准化** | MCP、ANP 等 Agent-native 协议成熟 | MCP 成为新兴协议标准 |
| **工作流优化** | 强化学习-based 自适应调度器；RL + DPO + Tabu Search 混合 | 优化效率与大规模 workflow 可行性 |
| **多模态集成** | 语言 + 图像 + 代码 + 文档 + 结构化数据 | 成为标准能力 |
| **深度定制化** | 面向学术/金融/编程/DevOps 等特定领域的任务流、角色、工具、反馈机制定制 | Scene Customization |

---

## 五、与相关机制的对照分析

> 本节将论文中的通用框架与已有机制笔记（尤其是 Claude Code 的 Dynamic Workflow / Ultracode）进行映射。

| 论文概念 | Claude Code Dynamic Workflow 对应 | 差异/启示 |
|----------|-----------------------------------|-----------|
| **Orchestrator-Workers** | `phase()` + `parallel()` 编排 | Claude Code 采用"脚本预定义阶段"而非"中央 LLM 动态规划"； Agent-as-a-Node 而非 Agent-as-a-Planner |
| **Workflow 模式** | `pipeline()`（串行 Chain）、`parallel()`（并行）、阶段屏障（Routing/Orchestrator 变体） | 论文的 Routing 和 Evaluator-Optimizer 在 Claude Code 中无原生对应 |
| **Specification** | JavaScript DSL（脚本） | Claude Code 用编程语言（JS DSL）而非 prompt 或 YAML，兼顾了灵活性与结构化，但没有"形式化验证"能力 |
| **MCP** | 笔记中未涉及（Claude Code 用 Function Schema/平台集成） | MCP 是论文推荐的外部工具协议标准，值得在 Claude Code/Agent 平台中引入 |
| **Agent-as-a-Node** | 每个 `agent()` 是一个独立节点 | 完全一致——workflow 的执行单元就是自治 Agent |
| **Agent-as-a-Planner** | 无对应（Claude Code 是脚本预定义） | 这是两种范式的根本差异：预定义脚本 vs 中央规划器动态生成路径 |

> **关键洞察**：Claude Code 的 Dynamic Workflow 是**"脚本预定义范式"**的代表（通过 DSL 手工编排），而论文所倡导的**"中央 LLM 动态规划范式"**（Agent-as-a-Planner）是更高级但也更不可靠的方向。当前业界主流仍是"脚本预定义"（LangGraph/AutoGen/CrewAI/Dify/Coze/n8n 都是此路），"动态规划"（Magnetic-One 部分支持）仅在研究探索阶段。

---

## 六、对本机 MetaX/vLLM 工作的启示

| 启示 | 解释 |
|------|------|
| **Workflow 标准化是推理优化的前置条件** | 如果 Agent Workflow 没有统一的 IR/规范，vLLM/MetaX 的底层优化（Kernel/编译运行时/系统层）很难被 Agent "感知和利用"。需要推动上层规范化，才能让下层优化有标准接口可对接。 |
| **Agent-as-a-Planner 范式值得在 vLLM 场景验证** | 当前 vLLM 的调度是"预定义算法"（Continuous Batching 等），如果引入"中央 LLM 动态规划"（Agent-as-a-Planner），可以根据实时负载、请求特征、模型状态动态调整调度策略，这是"系统层"的一个潜在突破点。 |
| **MCP 协议是 vLLM 对外暴露能力的标准通道** | 沐曦 GPU 的 vLLM 推理服务如果要接入 Agent 生态，MCP 是比自定义 API 更标准、更互操作的协议选择。 |
| **Workflow 优化策略可直接应用于推理调度** | Bayesian Optimization / Generative Optimizer 可以用于"vLLM 配置调参"（max_num_seqs, max_num_batched_tokens, quantization 等），用 LLM 或贝叶斯方法自动搜索最优配置。 |
| **安全威胁模型需要前置考虑** | vLLM+Agent 的部署中，MCP 工具投毒、LLM 对抗性输入、MAS 协作共谋都可能影响推理服务稳定性和数据安全，需要在架构设计阶段就纳入威胁模型。 |
| **记忆管理是 vLLM 性能优化的关键** | 论文指出"记忆"是 Agent 内部安全的重要维度，也直接影响 vLLM 的 PagedAttention 内存管理效率。Agent 的长上下文记忆需要 vLLM 的显存优化配合。 |

---

## 相关链接

- [[../../Agent/Agent-Mechanisms/Dynamic-Workflow-Mechanism]] — Claude Code Dynamic Workflow (Ultracode) 机制对照
- [[../../Agent/Agent-Mechanisms/MOC]] — Claude Code Agent Mechanisms 索引
- [[../../Agent/Agent-Frameworks-Skills]] — Agent Frameworks & Skills 总览
