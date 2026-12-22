---
tags: [type/moc, domain/systems]
created: 2026-07-04
---

# 📄 LLM Systems Papers

论文知识库索引 —— 按领域分 5 组、15 个专题 MOC。

## 🗺️ 论文地图

```mermaid
graph LR
  P["📄 LLM Systems Papers"]
  P --> T["🏋️ Distributed Training"]
  P --> I["🚀 Inference Optimization"]
  P --> M["🧬 Model Architecture"]
  P --> E["📈 Performance Engineering"]
  P --> A["🤖 Agent & RL"]

  T --> T1["📡 Communication<br/>ZeRO · Megatron"]
  T --> T2["🧵 Parallelism<br/>ZeroBubble · CP · SP"]

  I --> I1["🚀 PD Separation<br/>DistServe · Splitwise"]
  I --> I2["🎯 Speculative Decoding<br/>Medusa · Eagle"]
  I --> I3["🧠 Memory / Kernel<br/>FlashAttention · FlashInfer"]

  M --> M1["🐋 DeepSeek<br/>V2/V3 · R1 · VL"]
  M --> M2["🐧 Qwen<br/>2.5-VL · Qwen3-VL"]
  M --> M3["🦉 MiniMax<br/>M3"]
  M --> M4["🔷 GLM<br/>GLM-5.3"]

  E --> E1["⏱️ Benchmarking<br/>SLO · Goodput"]
  E --> E2["📈 Roofline<br/>带宽建模"]
  E --> E3["🖥️ GPU<br/>H100 / H200"]

  A --> A1["🧪 RL<br/>GRPO · DistFlow"]
  A --> A2["🛠️ Agentic RL<br/>CUDA-Agent · AKO"]
```

## 🏋️ Distributed Training

### 📡 Communication
- [[Papers-Communication-MOC]] — ZeRO, Megatron-LM, FlashCommunication

### 🧵 Parallelism
- [[Papers-Training-MOC]] — ZeroBubble, Context Parallel, Sequence Parallel

## 🚀 Inference Optimization

### 🚀 PD Separation
- [[Papers-Inference-PD-MOC]] — DistServe, Splitwise, Mooncake, MemServe

### 🎯 Speculative Decoding
- [[Papers-Decoding-MOC]] — Medusa, Eagle, Suffix Decoding

### 🧠 Memory Optimization
- [[Papers-Kernel-MOC]] — FlashAttention, FlashInfer

## 🧬 Model Architecture

### 🐋 DeepSeek Series
- [[Papers-Models-DeepSeek-MOC]] — V2/V3, R1, VL, OCR

### 🐧 Qwen Series
- [[Papers-Models-Qwen-MOC]] — Qwen2.5-VL, Qwen3-VL, Omni

### 🦉 MiniMax Series
- [[Papers-Models-MiniMax-MOC]] — M3 模型结构与 MSA 稀疏注意力

### 🔷 GLM Series
- [[Papers-Models-GLM-MOC]] — GLM-5.3 网络结构、MLA/DSA 与 IndexShare 数据流

## 📈 Performance Engineering

### ⏱️ Benchmarking
- [[Papers-Benchmark-MOC]] — SLO, Goodput, Throughput

### 📈 Roofline Analysis
- [[Papers-Profiling-Roofline-MOC]] — LLM prediction, GPU ceiling

### 🖥️ GPU Architecture
- [[Papers-GPU-Hopper-MOC]] — H100/H200, Tensor Core

## 🤖 Agent & RL

### 🧪 Reinforcement Learning
- [[Papers-RL-MOC]] — GRPO, DistFlow, HybridFlow

### 🛠️ Agentic RL
- [[Papers-Agentic-RL-MOC]] — CUDA Agent, AKO

## 🔗 相关入口

| 入口 | 说明 |
|------|------|
| 🏗️ [[AI-Cluster/AI-Cluster\|AI Infra 首页]] | 按工程对象（6 类）浏览，而非按论文领域 |
| 🗂️ [[笔记总览]] | 站点全量清单，含 PDF / 图片 |
