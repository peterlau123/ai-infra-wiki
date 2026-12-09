---
tags: [type/moc]
---

# AI Infra

AI 基础设施知识库：训练集群架构、网络拓扑、推理机制与论文笔记

## Network Topology

- [[zCube-Topology]] - SIGCOMM 2025高性价比拓扑
- [[ATOP-System]] - 自动拓扑优化流水线
- [[CLOS-vs-zCube-Comparison]] - 拓扑对比分析
- [[RoCE-QoS-Chain]] - RoCE QoS 链路：DSCP → TC → PFC 与排查

## Training

- [[LLM-Training-Traffic-Patterns]]

## Inference

- [[Inference/Attention-CoDesign-NVIDIA]] - NVIDIA 注意力机制软硬件协同设计（GQA/Hsz/KV state/并行四指南）

## Papers Library

See [[Papers/LLM-Systems-Papers-MOC]] for full index.

### Core Systems
- [[Papers/Papers-Communication-MOC]] - ZeRO, FlashCommunication
- [[Papers/Papers-Training-MOC]] - ZeroBubble, Context Parallel
- [[Papers/Papers-Kernel-MOC]] - FlashAttention series
- [[Papers/Papers-Inference-PD-MOC]] - PD Separation (DistServe, Mooncake)
- [[Papers/Papers-Decoding-MOC]] - Speculative decoding

### Models
- [[Papers/Papers-Models-DeepSeek-MOC]] - DeepSeek V2/V3, R1
- [[Papers/Papers-Models-Qwen-MOC]] - Qwen-VL, Omni

### Performance
- [[Papers/Papers-Benchmark-MOC]] - SLO, Goodput
- [[Papers/Papers-Profiling-Roofline-MOC]] - Roofline analysis
- [[Papers/Papers-GPU-Hopper-MOC]] - H100/H200

### RL & Agents
- [[Papers/Papers-RL-MOC]] - GRPO, DistFlow
- [[Papers/Papers-Agentic-RL-MOC]] - CUDA Agent, Kernel Mafia

## References

- `_attachments/CLOSE.png` - CLOS拓扑图
- `_attachments/zCube.png` - zCube拓扑图