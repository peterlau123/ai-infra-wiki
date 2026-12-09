---
title: 首页
---

# 📚 AI Infra Wiki

[![build](https://img.shields.io/github/actions/workflow/status/peterlau123/ai-infra-wiki/ci.yml?branch=main&label=build&logo=github&logoColor=white)](https://github.com/peterlau123/ai-infra-wiki/actions/workflows/ci.yml)
[![deploy](https://img.shields.io/github/actions/workflow/status/peterlau123/ai-infra-wiki/pages.yml?branch=main&label=deploy&logo=githubactions&logoColor=white)](https://github.com/peterlau123/ai-infra-wiki/actions/workflows/pages.yml)
[![site](https://img.shields.io/website?url=https%3A%2F%2Fpeterlau123.github.io%2Fai-infra-wiki%2F&label=site&up_message=online&down_message=offline)](https://peterlau123.github.io/ai-infra-wiki/)
[![updated](https://img.shields.io/github/last-commit/peterlau123/ai-infra-wiki/main?label=updated)](https://github.com/peterlau123/ai-infra-wiki/commits/main)
![pages](https://img.shields.io/badge/%F0%9F%97%82%EF%B8%8F_%E7%AC%94%E8%AE%B0-{{ site.pages | where_exp: "p", "p.path contains '.md'" | size }}-blueviolet)

AI 基础设施知识库 — GPU 集群架构、网络拓扑、分布式训练/推理系统、论文笔记。

## 🗺️ 全站地图

```mermaid
graph LR
  W["📚 AI Infra Wiki"]
  W --> I["🏗️ AI Infra<br/>6 类工程对象"]
  W --> P["📄 论文库<br/>Papers/"]
  W --> A["🤖 Agent 机制"]
  W --> O["🧩 开源分析"]
  W --> S["🗂️ 全部笔记<br/>全量清单"]

  I --> I1["🧠 推理框架"]
  I --> I2["🏋️ 训练框架<br/>（保留）"]
  I --> I3["🌐 网络与通信"]
  I --> I4["⚡ Kernels"]
  I --> I5["🖥️ 硬件"]
  I --> I6["🤖 自动化<br/>Skills · RSI"]

  P --> P1["📡 通信 · 并行"]
  P --> P2["🚀 推理 · PD 分离"]
  P --> P3["🔬 Kernel · 解码"]
  P --> P4["🧬 模型 · 评测 · Roofline"]
```

## 🚪 入口

| 板块 | 内容 |
|------|------|
| 🏗️ [AI Infra 全景](AI-Cluster/AI-Cluster.md) | 6 类工程对象：推理框架 / 训练框架 / 网络通信 / Kernels / 硬件 / 自动化 |
| 🌐 [网络与组网](AI-Cluster/Network-Topology/RoCE-QoS-Chain.md) | RoCE QoS 链路、zCube/ATOP/CLOS 拓扑对比 |
| 📄 [论文总索引](AI-Cluster/Papers/LLM-Systems-Papers-MOC.md) | 全部论文笔记的汇总目录 |
| 🤖 [Agent 机制](Agent/Agent-Mechanisms/MOC.md) | Agent 框架、编排、多智能体机制 |
| 🧩 [开源项目分析](Opensources/Rewriting-World-in-Rust.md) | 7-Zip、Rust 重写、TileLang |
| 🗂️ **[全部笔记](笔记总览.md)** | **站点所有笔记 + 附件的完整清单（自动生成，无遗漏）** |

## 🧭 论文分类

| 领域 | 索引 |
|------|------|
| 🚀 推理 PD 分离 | [Papers-Inference-PD-MOC](AI-Cluster/Papers/Papers-Inference-PD-MOC.md) |
| ⚡ 算子 / Kernel | [Papers-Kernel-MOC](AI-Cluster/Papers/Papers-Kernel-MOC.md) |
| 🧬 模型 | [DeepSeek](AI-Cluster/Papers/Papers-Models-DeepSeek-MOC.md) · [MiniMax](AI-Cluster/Papers/Papers-Models-MiniMax-MOC.md) · [Qwen](AI-Cluster/Papers/Papers-Models-Qwen-MOC.md) |
| 📡 通信与并行 | [Papers-Communication-MOC](AI-Cluster/Papers/Papers-Communication-MOC.md) · [Papers-Training-MOC](AI-Cluster/Papers/Papers-Training-MOC.md) |
| 🎯 解码与投机 | [Papers-Decoding-MOC](AI-Cluster/Papers/Papers-Decoding-MOC.md) |
| 🧪 强化学习 | [Papers-RL-MOC](AI-Cluster/Papers/Papers-RL-MOC.md) |
| 🖥️ 硬件 | [Papers-GPU-Hopper-MOC](AI-Cluster/Papers/Papers-GPU-Hopper-MOC.md) |
| 📈 性能剖析 | [Papers-Profiling-Roofline-MOC](AI-Cluster/Papers/Papers-Profiling-Roofline-MOC.md) |
| ⏱️ 评测 | [Papers-Benchmark-MOC](AI-Cluster/Papers/Papers-Benchmark-MOC.md) |
| 🛠️ Agent 技能 | [Papers-Agentic-RL-MOC](AI-Cluster/Papers/Papers-Agentic-RL-MOC.md) |

## 🛠️ 使用说明

| 习惯 | 说明 |
|------|------|
| 🔗 双链 | 笔记用 `[[笔记名]]` 互链，网页端由脚本自动解析为站内链接 |
| 🏷️ 标签 | 四层命名空间，规范见下方链接 |
| 🔍 找东西 | 先看 🗺️ 全站地图 → 再进 🗂️ 全部笔记 兜底 |

笔记以 [Obsidian](https://obsidian.md/) 维护，双向链接 `[[笔记名]]` 在网页端由脚本自动解析为站内链接。
{%- assign spec = site.pages | where: "name", "标签规范.md" | first %}
{%- if spec %}
🏷️ 标签体系见 [标签规范](标签规范.md)。
{%- endif %}
