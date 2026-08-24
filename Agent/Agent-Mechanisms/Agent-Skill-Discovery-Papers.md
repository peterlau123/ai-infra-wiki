---
tags:
  - agent
  - skills
  - skill-discovery
  - self-evolving
  - llm-agent
  - paper
  - survey
created: 2026-08-20
source: arXiv（Voyager 2305.16291 / EvoSkill 2603.02766 / CoEvoSkills 2604.01687 / EXIF 2506.04287）
rating: ⭐⭐⭐⭐⭐
---

# Agent Skill 自动发现四篇论文要点

> 主题：**LLM Agent 如何自动发现/演化技能（skills）**——从 Voyager（2023 开山之作）到 2026 年的 EvoSkill / CoEvoSkills 的演进路线。
> 与已有笔记 [[Agent-Frameworks-Skills|Agent Skill 演化与评估综述]] 互补：本篇聚焦 4 篇代表论文的 motivation / mechanism / 效果。

## 演进总览

```mermaid
flowchart LR
    V["Voyager<br/>2023·Minecraft<br/>技能库+自动课程"] -->|"技能=代码"| E["EvoSkill<br/>2026·多Agent<br/>失败分析+帕累托前沿"]
    V -->|"技能=代码"| X["EXIF<br/>2025·双Agent<br/>探索优先+迭代反馈"]
    E -->|"去人类标注"| C["CoEvoSkills<br/>2026·COLM<br/>生成器+代理验证器协同演化"]
    X --> C
```

| 论文 | 年份 | 技能形态 | 核心创新 | 适用场景 |
|---|---|---|---|---|
| **Voyager** | 2023 | 可执行代码 | 自动课程 + 技能库 + 迭代提示 | 开放世界探索（Minecraft） |
| **EXIF** | 2025 | 训练数据 | 探索优先 + 双 Agent 迭代反馈 | 环境技能获取（Webshop/Crafter） |
| **EvoSkill** | 2026 | 技能文件夹 | 失败分析 + 帕累托前沿筛选 | 编码 Agent 领域适配 |
| **CoEvoSkills** | 2026 | 多文件技能包 | 生成器 + 代理验证器协同演化 | 无需真值标注的技能自演化 |

---

## 1. Voyager: An Open-Ended Embodied Agent with LLMs（2305.16291）

**作者**：NVIDIA + Caltech（Guanzhi Wang, Linxi "Jim" Fan, Anima Anandkumar 等）
**定位**：LLM 驱动的具身终身学习 Agent 开山之作，Minecraft 开放世界

### Motivation
- 经典 RL/IL 方法在开放世界难以系统性探索、可解释性差、泛化弱
- 现有 LLM Agent（ReAct/Reflexion/AutoGPT）**不是终身学习者**——无法跨长时间持续积累、更新、迁移知识
- 人类玩家是渐进式学习的：先学采木/做饭，再打怪/做钻石工具，且根据环境自适应

### Mechanism（三组件）

1. **自动课程（Automatic Curriculum）**——in-context 形式的 novelty search
   - GPT-4 基于"探索进度 + 当前状态 + 已完成/失败任务"持续提出新任务
   - 任务难度渐进（"不要太难，我可能还没资源"），底向上展开

2. **技能库（Skill Library）**——以**代码**为技能形态
   - 每个技能 = 一段可执行代码（如 `craftStoneShovel()`），可解释、可复用、可组合
   - 向量数据库存储：key = 技能描述的 GPT-3.5 embedding，value = 程序
   - 检索：新任务 → GPT-3.5 生成解题思路 + 环境反馈 → 检索 top-5 相关技能注入 prompt
   - **组合性**：复杂技能由简单技能合成 → 能力快速累积 + 缓解灾难性遗忘

3. **迭代提示机制（Iterative Prompting）**——三种反馈闭环
   - **环境反馈**：程序执行中间进度（"我还差 7 个铁锭"）
   - **执行错误**：解释器报错（"No item named acacia_axe"）
   - **自验证**：另一个 GPT-4 实例当 critic，检查任务是否成功 + 失败时给出改进建议（比 Reflexion 的 self-reflection 更全面：既查成功又反思错误）
   - 循环直到自验证通过 → 技能入库 → 课程提出下一个任务

### 效果
- **3.3×** 更多独特物品（160 次迭代发现 63 个物品）
- **2.3×** 更远探索距离
- 科技树里程碑解锁快 **15.3×**（vs 之前 SOTA）
- 技能库可迁移到**新世界**解决新任务（其他方法泛化失败）
- 消融：GPT-4 vs GPT-3.5 生成代码 → 5.7× 物品差异；三种反馈缺一不可

### 对 Agent Skill 体系的贡献（可借鉴）
- ✅ 技能以"可执行代码 + 向量检索"形式组织（Hermes skill 的雏形思想）
- ✅ 自动课程 = 任务难度自适应
- ✅ 组合技能库缓解灾难性遗忘

---

## 2. EXIF: Automated Skill Discovery for Language Agents（2506.04287）

**作者**：KAIST AI（Yongjin Yang, Kimin Lee 等）
**定位**：探索优先 + 迭代反馈的自动技能发现（2025）

### Motivation
- 训练 LLM Agent 获取技能需要数据，但：
  - 人工收集轨迹成本高
  - **proposal-first 方法**（LLM 直接提出任务）有两个缺陷：①LLM 不了解环境，可能提出**不可行任务**；②不了解 Agent 当前能力，生成数据**与学习需求错位**（Agent 已经会做的任务没学习信号）

### Mechanism（双 Agent：Alice 探索 + Bob 训练）

1. **探索优先策略（exploration-first）**
   - Alice 无目标地探索环境（给 persona/模糊目标约束避免随机），收集可行轨迹
   - 从轨迹**回溯生成指令**（instruction from trajectory）→ 形成环境可证伪的技能数据集
   - 与 proposal-first 相反：先探索后提任务，保证任务可行且环境 grounded

2. **迭代反馈闭环**
   - 数据集 SFT 微调 Bob
   - 评估 Bob 表现 → Alice 分析失败 → 生成反馈 F
   - 下一轮 Alice 的探索**条件化于反馈**（针对 Bob 缺失技能定向探索）→ 新数据集 → 再训练 Bob

3. **自我演化潜力**：Alice 与 Bob 用**同一模型**也显著提升 → 单模型自进化系统

### 效果
- **Webshop**：reward 从 **2.0 → 52.0**（训练迭代中持续提升）
- **Crafter**：达到与 GPT-4o（Alice）相当的性能
- 全程无人工干预

### 特点对比
| | EXIF | 其他 |
|---|---|---|
| 任务生成 | **探索后**（先环境后任务） | 探索前（proposal-first，易不可行） |
| 数据对齐 | 反馈驱动的**能力感知** | 静态、与能力脱节 |
| 训练方式 | SFT 微调 | in-context |

---

## 3. EvoSkill: Automated Skill Discovery for Multi-Agent Systems（2603.02766）

**作者**：Sentient + Virginia Tech（Salaheddin Alzubi 等）
**定位**：编码 Agent（Claude Code/Codex）的自我演化技能框架（2026）

### Motivation
- 编码 Agent 通用但**缺领域专长**；技能多数人工编写，规模化困难
- 现有演化方法（AlphaEvolve/GEPA）优化**低层 artifact**（prompt/代码），与特定模型+任务强耦合，不可迁移
- → 需要**技能抽象层面**的自动发现与优化

### Mechanism（三 Agent 协作）

1. **Executor Agent (A)**：当前 agent program 治理下执行任务（初始无技能）
2. **Proposer Agent (P)**：分析执行轨迹 + 预测答案 + **ground-truth 答案** → 根因诊断 → 提出"新建技能"或"修改技能"的高层建议；维护**反馈历史 H**（防重复提议 + 累积经验）
3. **Skill-Builder Agent (S)**：把提议物化为**技能文件夹**（SKILL.md 指令 + 触发元数据 + helper 脚本），有 meta-skill 引导编写规范
   - 只有 S 有技能目录写权限

**核心机制：帕累托前沿筛选（Pareto frontier）**
- 维护 top-k 个 agent program 的前沿 G
- 每轮：round-robin 选父 program → 训练批执行 → 失败集 F → Proposer 提议 → Skill-Builder 构建候选 → **held-out 验证集评估** → 只有超过前沿最弱者才入选
- 模型全程冻结，只有技能仓库 + 元数据演化

### 效果
- **OfficeQA**（美国财政部数据推理）：60.6% → **67.9%**（+7.3%）
- **SealQA**（带噪检索 QA）：26.6% → **38.7%**（+12.1%）
- **零样本迁移**：SealQA 演化技能直接迁移到 BrowseComp，+5.3% —— 证明技能级优化产生跨任务可迁移能力

### 关键设计
- ✅ 技能 = 结构化文件夹（SKILL.md + 脚本 + 触发元数据）—— 与 Anthropic Agent Skills 规范一致
- ✅ ground-truth 用于**根因诊断**（类似监督学习的错误分析），但不写入技能本身
- ✅ 帕累托前沿 = 只在验证集上变好才保留（防止盲目累积）

---

## 4. CoEvoSkills: Self-Evolving Agent Skills via Co-Evolutionary Verification（2604.01687）

**作者**：UIC + MBZUAI + McGill 等（Hanrong Zhang, Philip S. Yu 等），COLM 2026
**定位**：生成器 + 验证器**协同演化**的自演化技能框架（2026）

### Motivation
- 技能（skill）≠ 工具（tool）：技能是**多文件结构化包**（工作流指令 + 可执行脚本 + 领域参考），工具是单函数
- 人工编写技能**劳动密集 + 质量不均**（SkillsBench 显示人类技能在某些领域甚至降级——"人机认知错位"：人类直觉的工作流不一定匹配 LLM 的处理方式）
- 现有自演化方法（工具级）无法生成多文件技能包；EvoSkill 依赖 ground-truth 答案做失败诊断，现实世界不可得
- → 需要**无真值标注**的自演化多文件技能框架

### Mechanism（协同演化）

```
┌─────────────┐   候选技能     ┌──────────────────┐
│ Skill       │──────────────▶│ Surrogate        │
│ Generator   │  执行+输出产物  │ Verifier         │
│ （生成器）    │◀──────────────│ （代理验证器）     │
└─────────────┘   结构化失败诊断 └──────────────────┘
       ▲                                  │
       │      generate-verify-refine 循环  │ 测试通过
       └──────────────────────────────────┘
                    ▼
         Ground-truth Oracle（隐藏测试）
         只返回 通过/失败 不透明信号
```

1. **Skill Generator**：迭代生成/精修多文件技能包，维护持久会话上下文累积反馈
2. **Surrogate Verifier（代理验证器）**：
   - 与生成器**信息隔离**（不继承生成器偏见）的独立 LLM 会话
   - 从任务指令 + 可观测输入 + 生成产物**合成测试断言** → 提供密集可行动反馈（无真值标注）
3. **协同演化循环**：generate → verify → refine 迭代
   - 代理测试通过 → **ground-truth oracle** 在全新环境重跑，只返回不透明 pass/fail
   - oracle 失败 → 新一轮协同演化，验证器**升级测试**（test escalation）
   - oracle 通过 → 部署最终技能到目标 Agent（Claude Code/Codex）

### 效果（SkillsBench）
- 最高 **71.1% pass rate**（vs 无技能基线 +40.5pp），超越全部 5 个基线（人类技能 75%→?、Anthropic naive skill-creator 等）
- **跨模型迁移**：单前端 LLM 演化的技能迁移到 5 家公司 6 个 LLM，增益 ~35-44pp
- 5 轮演化内超越人工策划技能
- 关键洞察：①**Agent 自造技能 > 人类技能**（捕获 agent 实际需要的推理模式与工具策略）②自演化技能**跨模型族可移植**（编码可复用任务结构而非模型特定产物）

### 与 EvoSkill 对比

| 维度 | EvoSkill | CoEvoSkills |
|---|---|---|
| 反馈来源 | ground-truth 答案（根因诊断） | **无真值**：Surrogate Verifier 合成测试 |
| 选择机制 | 帕累托前沿（held-out 验证） | oracle pass/fail + 测试升级 |
| 技能形态 | 技能文件夹 | 多文件技能包 |
| 关键差异 | 需标注 | **无需标注，真实可用** |

---

## 四篇论文横向对比与启示

### 演进主线
```
技能 = 代码（Voyager 2023）
  → 技能 = 训练数据（EXIF 2025）
  → 技能 = 文件夹/多文件包（EvoSkill/CoEvoSkills 2026）
反馈：环境信号（Voyager）→ 双Agent反馈（EXIF）→ 真值标注（EvoSkill）→ 无标注代理验证（CoEvoSkills）
```

### 共同核心（self-evolving skill 的配方）
1. **迭代闭环**：执行 → 失败分析 → 技能更新 → 验证 → 循环
2. **验证门控**：只在验证集/代理测试通过时接受（防止盲目演化）——Voyager 自验证、EvoSkill 帕累托、CoEvoSkills oracle
3. **模型冻结**：只演化外部技能 artifact，不改权重
4. **可迁移**：技能作为独立产物跨任务/跨模型/跨环境复用

### 对本机 Hermes / Agent 工作的启示
- ✅ **Hermes skill 体系**正处于 Voyager→EvoSkill 的中间态：SKILL.md 手工编写 + 人工验证。可借鉴"失败驱动自动生成 + 验证门控"闭环升级为自演化
- ✅ **Curator 的 consolidate 机制** = 简化版技能演化（合并重叠 skill），可扩展为"基于使用失败自动修正"
- ✅ **CoEvoSkills 的无标注验证**最有工程价值：Hermes 可以用"另一个 LLM 会话当 verifier"给自建 skill 把关，不需要真值
- ✅ 技能组合性（Voyager）与多文件结构（CoEvoSkills）—— Hermes skill 的 references/ + SKILL.md 结构已经符合
- ⚠️ 注意 EvoSkill 的教训：ground-truth 依赖在真实场景不可得 → 优先采用代理验证器路线

## 相关链接

- Voyager: https://arxiv.org/abs/2305.16291 | 代码 https://github.com/MineDojo/Voyager
- EXIF: https://arxiv.org/abs/2506.04287
- EvoSkill: https://arxiv.org/abs/2603.02766 | 代码 https://github.com/sentient-agi/EvoSkill
- CoEvoSkills: https://arxiv.org/abs/2604.01687 | 代码 https://github.com/Zhang-Henry/CoEvoSkills
- [[Agent-Frameworks-Skills|Agent Skill 演化与评估综述]]
- [[Hermes-Kanban-Mechanism|Hermes Kanban 机制]]
