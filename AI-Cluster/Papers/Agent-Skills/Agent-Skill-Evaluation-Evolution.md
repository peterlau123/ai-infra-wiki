---
tags: [paper, agent, skills, evaluation, evolution, survey, llm-agent]
arxiv: 2606.11435
source: Papers/Agent-Skills/Agent-Skill-Evaluation-Evolution.pdf
created: 2026-08-04
---

# Agent Skill Evaluation and Evolution (arXiv 2606.11435) — 要点笔记

**Rutgers + UNC Charlotte**, 2026-06 | [论文链接](https://arxiv.org/abs/2606.11435) | [项目页](https://github.com/Cassie07/AgentSkill_Survey) | Agent skill 演化与评估的综述：从「孤立造 skill」到「评估驱动的自动演化」。

---

## 一句话核心

Skill 库规模化后，手工打磨不可行 → 领域正在转向**评估驱动的自动 skill 演化**。本文给出四大演化范式分类（执行反馈 / 轨迹蒸馏 / 压缩增强 / 强化学习）+ 六类 skill 基准评测的结构性分析，指出三大缺口与开放方向。

## Skill 的形式化定义

$$\mathcal{S} = (C,\ \pi,\ T,\ \mathcal{R})$$

| 元素 | 含义 |
|---|---|
| $C$ (condition) | 观测×目标 → skill 相关性判定 |
| $\pi$ (policy) | 执行过程编码 |
| $T$ (termination) | 何时算执行完成 |
| $\mathcal{R}$ (interface) | 与其他 skill 的组合接口 |

## 四大演化范式（按学习信号的来源与粒度）

```mermaid
flowchart LR
    subgraph 信号粒度
        A1[单次运行<br>step级] --> A2[多次运行<br>序列级] --> A3[库级<br>结构] --> A4[任务级<br>奖励]
    end
    E1[执行反馈<br>Execution Feedback] --- A1
    E2[轨迹蒸馏<br>Trajectory Distillation] --- A2
    E3[压缩与增强<br>Compression & Augmentation] --- A3
    E4[强化学习<br>Reinforcement Learning] --- A4
```

| 范式 | 代表工作 | 机制 | 关键洞察 |
|---|---|---|---|
| **执行反馈** | SkillForge, CoEvoSkills, Skills-Coach, Ctx2Skill, AutoSkill, SkillClaw, EmbodiSkill | 执行 → 观察失败 → 重写 skill | **失败诊断与重写生成分离**（SkillForge/CoEvoSkills）比直接吃原始 trace（AutoSkill/SkillClaw）跨任务效果更好 |
| **轨迹蒸馏** | SPARK, Trace2Skill, Memento-Skills, XSkill | 多轨迹提取可复用模式，打补丁合并 | 在线验证轨迹；XSkill 扩展到视觉模态 |
| **压缩与增强** | SkillNet, SkillX, SkillReducer, SkillFoundry | 库级去重/合并/拆分/裁剪 | SkillReducer 把演化当「内容清理」，减 token 开销；未来应结合检索频率、运行时失败率做在线决策 |
| **强化学习** | D2Skill, SkillRL, SkillOS, Skill1 | GRPO 式任务级奖励 | D2Skill：带/不带 skill 两次 rollout 的成功率差作奖励；Skill1 统一 skill 搜索/选择/求解/演化；**风险：任务级奖励混淆了 skill 质量与 agent 能力** |

## 六类 Skill 基准评测

| 类别 | 基准 | 规模 | 要点 |
|---|---|---|---|
| **Utility** | SkillsBench | 86 tasks / 7,308 轨迹 / 7 配置 | 11 个专业域，curated skill 平均 **+16%** 通过率（SWE +4.5pp ~ 医疗 +51.9pp）；SkillCraft：长程组合工具用，可缓存为 skill |
| **Generation** | SkillLearnBench | 20 tasks / 100 实例 | 15 子域，3 级评估（skill 质量 / 轨迹对齐 / 任务结果）；外部执行反馈防错误累积 |
| **Retrieval & Routing** | SRA-Bench, SkillRouter, AgentSkillOS | 5,400 实例 / ~80K skills / 30 tasks | SkillRouter：只用名字+描述 routing 精度掉 **31-44%**；AgentSkillOS：200~200K skill 规模下多 skill 编排 >> 单 skill |
| **Safety & Security** | SkillTester, SkillGuardBench, SKILL-INJECT | 581 packages / 202 注入对 | SkillGuardBench 3 类攻击模式：**hidden override / disguised transfer / remote bootstrap**；SKILL-INJECT 测运行时注入 |
| **Software Engineering** | SWE-Skills-Bench | 49 skills / 565 实例 | 固定 commit 真实 GitHub 仓库，可复现；缺工业级私有工作流 |
| **Real-world** | WildClawBench, SkillForge benchmark | 60 tasks / 3,737 tasks | OpenClaw 活环境 + Docker 隔离判分；社区驱动提交 |

## 三个结构性缺口

1. **覆盖失衡**：utility/safety 覆盖 11 专业域 + 581 可审计包，generation 只有 15 子域 20 任务
2. **无纵向评估**：没有 benchmark 跟踪 skill 多轮反馈后的持续改进（都是单快照）
3. **指标太粗**：以 pass/fail 二元为主，忽略 token 成本、延迟、错误类型

## Skill 安全（三类投毒源）

| 投毒源 | 机制 |
|---|---|
| 直接指令投毒 | 恶意指令嵌入 skill 本体 |
| Prompt 注入 | 良性 skill 拉取不可信外部内容 |
| 失控自我演化 | 无监管更新悄悄剥离安全约束 |

防御：作者信誉系统 + 细粒度权限边界 + 敏感操作前用户显式确认；医疗/金融等高危域必须人工监督。

## 未来方向

- **多模态 skill**：桌面/网页/具身/医疗图像 —— 文本中心的过程包不适配，XSkill 是雏形
- **轨迹利用**：按批次蒸馏（而非单条）+ 连续演化（skill 作为演进记忆）+ 质量/多样性/难度显式策展
- **演化-评估一体化**：SkillOS（冻结执行器 + 可训练 skill curator，评估内嵌训练循环）、SkillsVote（百万级语料生命周期治理，evidence-gated 更新，**不更新模型也能提升冻结 agent**）
- **Living skill library**：版本化 + 依赖图（局部更新自动测下游影响）、复合奖励（延迟/token/泛化）、跨域 curator 泛化

## 对本机 Hermes skill 系统的启示

- 当前 Hermes 的 skill 管理（手动 `skill_manage` + curator 后台维护）正对应「**压缩增强**」与「**执行反馈**」范式 —— 可对照 SkillReducer（token 效率裁剪）与 CoEvoSkills（验证器给根因反馈）改进 curator
- **评估空白**：本机 skills 无纵向评测，可借鉴 SkillsBench 思路对常用 skills 建通过率基线
- **安全提醒**：SKILL-INJECT/SkillGuardBench 表明 skill 是攻击面 —— 装第三方 skill（如最近装的 ponytail/mattpocock）应做包级审计（对应 SkillGuardBench 的 581 包审计协议）
- 可参考 SkillOS/SkillsVote 设计「评估内嵌演化」：让 curator 用历史执行结果做 evidence-gated 更新，而不是凭空优化

## 局限

- 方法/基准更新快，覆盖不全；各系统用不同基座模型，无统一实证对比；低估工业界未公开实践
