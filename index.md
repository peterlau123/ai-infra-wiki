---
title: 首页
---

# AI Infra Wiki

AI 基础设施知识库 — GPU 集群架构、网络拓扑、分布式训练/推理系统、论文笔记。

## 入口

| 板块 | 内容 |
|------|------|
| [AI Infra 全景](AI-Cluster/AI-Cluster.md) | GPU 集群架构、网络拓扑、推理机制、行业洞察 |
| [网络与组网](AI-Cluster/Network-Topology/RoCE-QoS-Chain.md) | RoCE QoS 链路、zCube/ATOP/CLOS 拓扑对比 |
| [论文总索引](AI-Cluster/Papers/LLM-Systems-Papers-MOC.md) | 全部论文笔记的汇总目录 |
| [Agent 机制](Agent/Agent-Mechanisms/MOC.md) | Agent 框架、编排、多智能体机制 |
| [开源项目分析](Opensources/Rewriting-World-in-Rust.md) | 7-Zip、Rust 重写、TileLang |
| **[全部笔记](笔记总览.md)** | **站点所有笔记 + 附件的完整清单（自动生成，无遗漏）** |

## 论文分类

| 领域 | 索引 |
|------|------|
| 推理 PD 分离 | [Papers-Inference-PD-MOC](AI-Cluster/Papers/Papers-Inference-PD-MOC.md) |
| 算子 / Kernel | [Papers-Kernel-MOC](AI-Cluster/Papers/Papers-Kernel-MOC.md) |
| 模型 | [DeepSeek](AI-Cluster/Papers/Papers-Models-DeepSeek-MOC.md) · [MiniMax](AI-Cluster/Papers/Papers-Models-MiniMax-MOC.md) · [Qwen](AI-Cluster/Papers/Papers-Models-Qwen-MOC.md) |
| 通信与并行 | [Papers-Communication-MOC](AI-Cluster/Papers/Papers-Communication-MOC.md) · [Papers-Training-MOC](AI-Cluster/Papers/Papers-Training-MOC.md) |
| 解码与投机 | [Papers-Decoding-MOC](AI-Cluster/Papers/Papers-Decoding-MOC.md) |
| 强化学习 | [Papers-RL-MOC](AI-Cluster/Papers/Papers-RL-MOC.md) |
| 硬件 | [Papers-GPU-Hopper-MOC](AI-Cluster/Papers/Papers-GPU-Hopper-MOC.md) |
| 性能剖析 | [Papers-Profiling-Roofline-MOC](AI-Cluster/Papers/Papers-Profiling-Roofline-MOC.md) |
| 评测 | [Papers-Benchmark-MOC](AI-Cluster/Papers/Papers-Benchmark-MOC.md) |
| Agent 技能 | [Papers-Agentic-RL-MOC](AI-Cluster/Papers/Papers-Agentic-RL-MOC.md) |

## 关于本 wiki

笔记以 [Obsidian](https://obsidian.md/) 维护，双向链接 `[[笔记名]]` 在网页端由脚本自动解析为站内链接。
{%- assign spec = site.pages | where: "name", "标签规范.md" | first %}
{%- if spec %}
标签体系见 [标签规范](标签规范.md)。
{%- endif %}
