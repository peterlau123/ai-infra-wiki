---
tags: [type/moc, domain/infra]
created: 2026-07-04
updated: 2026-12-30
---

# 🏗️ AI Infra

AI 基础设施知识库。本页按**工程对象**分 6 类；论文阅读笔记仍按领域归档在 `Papers/` 下，每类给出「论文层」入口。

## 🧭 分类总览

```mermaid
graph TD
  R["🏗️ AI Infra"]
  R --> A["🧠 1 Inference Framework"]
  R --> B["💪 2 Training Framework<br/>暂保留"]
  R --> C["🌐 3 Network and Communication"]
  R --> D["⚡ 4 Kernels"]
  R --> E["🔌 5 Hardware"]
  R --> F["🤖 6 Automation"]

  A --> A1["✅ Mooncake-Store-Mechanism<br/>✅ NV 推理交流会<br/>📄 PD 分离 · 投机解码 · 评测"]
  A --> A2["✅ SGLang 上下文并行(CP/DCP)<br/>⬜ SGLang 其他 · vLLM · DeepInfer"]

  B --> B1["🟡 仅论文层：Training / RL MOC"]

  C --> C1["✅ zCube · ATOP · CLOS 对比"]
  C --> C2["✅ RoCE-QoS-Chain<br/>✅ NCCL 集合通信原语<br/>✅ 训练流量模型"]

  D --> D1["✅ FlashAttention · FlashInfer · cuTile"]

  E --> E1["✅ Hopper · Attention-CoDesign · Roofline"]
  E --> E2["⬜ 光互连 / OCS / CPO"]

  F --> F1["✅ Skills · Workflow · Agentic RL"]
  F --> F2["🟡 RSI (论文层)"]
```

图例：✅ 已有笔记 · 🟡 部分 / 论文层已有 · ⬜ 待补 · 📄 论文索引

| # | 分类 | 一句话 |
|---|------|--------|
| 1 | [🧠 Inference Framework](#1--inference-framework) | 推理引擎（SGLang / vLLM / DeepInfer）与推理机制 |
| 2 | [💪 Training Framework](#2--training-framework) | 训练框架（**暂保留**，暂无资料） |
| 3 | [🌐 Network and Communication](#3--network-and-communication) | 拓扑、链路协议、集合通信、流量模型 |
| 4 | [⚡ Kernels](#4--kernels) | Attention / GEMM / 算子 DSL 与推理 Kernel |
| 5 | [🔌 Hardware](#5--hardware) | GPU 架构、软硬件协同、性能剖析、光互连 |
| 6 | [🤖 Automation](#6--automation) | Skills、Agent 机制、Agentic RL、RSI |
| 📎 | [附录](#附录) | 论文总索引 / 模型结构 / 行业洞察 / 站点清单 |

## 1. 🧠 Inference Framework

推理引擎与服务系统：源码 / 机制 / 调度视角为主，论文层单独索引。

| 层级 | 条目 | 状态 |
|------|------|------|
| 框架 | SGLang — RadixAttention / 调度 / PD 分离 | 🟡 部分（见下行） |
| 框架 | [[SGLang-Context-Parallelism]] — 上下文并行（`--attention-context-parallel-size` / `--dcp-size`） | ✅ |
| 框架 | vLLM — PagedAttention / V1 引擎 / KV 传输 | ⬜ 待补 |
| 框架 | DeepInfer | ⬜ 待补 |
| 机制 | [[Mooncake-Store-Mechanism]] — KV Cache 池化存储（源码分析） | ✅ |
| 优化 | 投机解码 → [[Papers-Decoding-MOC]]（Medusa / Eagle-Speculative） | ✅ |
| 评测 | → [[Papers-Benchmark-MOC]]（SLO / Goodput / MoE 推理） | ✅ |
| 论文 | → [[Papers-Inference-PD-MOC]]（DistServe / Splitwise / Tutti / Punica / Mooncake） | ✅ |
| 纪要 | [[NV-inference-tech-exchange-20260730]] — NVIDIA 推理技术交流 | ✅ |

## 2. 💪 Training Framework

> **本类暂保留，暂无自有资料。** 框架层笔记待补（Megatron-LM / DeepSpeed / FSDP / veRL）；目前只有论文层内容。

| 层级 | 条目 | 状态 |
|------|------|------|
| 框架 | Megatron-LM / DeepSpeed / FSDP / veRL 源码与机制 | ⬜ 待补 |
| 论文 | → [[Papers-Training-MOC]]（ZeroBubble / ContextParallel / Sequence-Parallelism） | 🟡 论文层 |
| 论文 | → [[Papers-RL-MOC]]（GRPO / DistFlow / HybridFlow） | 🟡 论文层 |

## 3. 🌐 Network and Communication

| 层级 | 条目 | 状态 |
|------|------|------|
| 拓扑 | [[zCube-Topology]] — SIGCOMM 2025 高性价比拓扑 | ✅ |
| 拓扑 | [[ATOP-System]] — 自动拓扑优化流水线 | ✅ |
| 对比 | [[CLOS-vs-zCube-Comparison]] — CLOS vs zCube | ✅ |
| 链路/协议 | [[RoCE-QoS-Chain]] — DSCP → TC → PFC 全链路与排查 | ✅ |
| 通信原语 | [[NCCL-Communication-Primitives]] — AllReduce / AllGather / ReduceScatter / Broadcast（含原理图） | ✅ |
| 流量模型 | [[LLM-Training-Traffic-Patterns]] — LLM 训练流量特征 | ✅ |
| 论文 | → [[Papers-Communication-MOC]]（Megatron-LM / ZeRO-DeepSpeed / ZeroBubble / FlashCommunicationV2） | ✅ |
| 图示 | ![[CLOSE.png]] ![[zCube.png]] | ✅ |

## 4. ⚡ Kernels

| 层级 | 条目 | 状态 |
|------|------|------|
| 论文 | → [[Papers-Kernel-MOC]]（FlashAttention v1/v2/v3、FlashInfer、cuTile-Rust） | ✅ |
| 机制 | [[FlashInfer]] — 推理 Kernel 库机制 | ✅ |
| 工具链 | [[TileLang-Introduction]] — TileLang DSL | ✅ |
| 待补 | Triton / CUTLASS / CuTe DSL / DeepGEMM | ⬜ 待补 |

## 5. 🔌 Hardware

| 层级 | 条目 | 状态 |
|------|------|------|
| GPU 架构 | [[Hopper-Architecture]] · → [[Papers-GPU-Hopper-MOC]] | ✅ |
| 软硬件协同 | [[Attention-CoDesign-NVIDIA]] — Attention 软硬件协同设计 | ✅ |
| 性能剖析 | → [[Papers-Profiling-Roofline-MOC]]（Roofline / 带宽建模） | ✅ |
| 光互连 | 光互连与光交换（OCS / CPO） | ⬜ 待补 |

## 6. 🤖 Automation

Skills 体系、Agent 机制、Agentic RL 与 RSI（Recursive Self-Improvement）。

| 层级 | 条目 | 状态 |
|------|------|------|
| Skills | [[Agent-Frameworks-Skills]] — Agent 框架与 Skills 综述 | ✅ |
| Skills 演化 | [[Agent-Skill-Evaluation-Evolution]] — Skill 评测与演化 | ✅ |
| 工作流 | [[Agent-Workflow-Survey]] — Agent Workflow 综述 | ✅ |
| 机制 | → [[Agent-Mechanisms/MOC]] — Subagent / Teams / Dynamic Workflow / Kanban | ✅ |
| Agentic RL | → [[Papers-Agentic-RL-MOC]]（CUDA-Agent / Kernel-Mafia / AKO） | ✅ |
| RSI | [[RSInfer]] — 递归自我改进（RSI）可热更新推理基础设施 | 🟡 论文层 |

## 附录

| 内容 | 入口 |
|------|------|
| 📄 全部论文总索引 | [[LLM-Systems-Papers-MOC]] |
| 🧬 模型结构（DeepSeek / Qwen / MiniMax） | [[Papers-Models-DeepSeek-MOC]] · [[Papers-Models-Qwen-MOC]] · [[Papers-Models-MiniMax-MOC]] |
| 🏭 行业洞察 | [[梁文锋投资者交流会-要点]] |
| 🗂️ 站点全量清单 | [[笔记总览]] |
