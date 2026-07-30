---
tags: [paper, communication, memory-optimization, distributed-training]
arxiv: 1910.02054
source: Papers/Communication/ZeRO.pdf
created: 2026-07-04
---

# ZeRO: Zero Redundancy Optimizer

## 核心论点

通过消除数据并行和模型并行中的内存冗余，在不牺牲计算效率的前提下训练万亿参数模型。

## 设计方案

### ZeRO-DP 三阶段

| 阶段 | 分区对象 | 内存减少 | 通信开销 |
|------|----------|----------|----------|
| P_os | Optimizer states | 4x | 0 (无增加) |
| P_os+g | + Gradients | 8x | 基线 (2Ψ) |
| P_os+g+p | + Parameters | Nd× | 1.5x (3Ψ) |

**关键洞察**: 模型状态并非始终需要 - 参数仅在对应 layer 的 forward/backward 时需要。

### ZeRO-R 残余状态优化
- **P_a**: 分区 activation checkpointing
- **C_B**: 固定大小缓冲区
- **M_D**: 内存碎片整理

## 主要结果

| 指标 | 数值 |
|------|------|
| 最大模型 | 170B 参数 @ 400 V100 |
| 吞吐量 | 15 PFLOPs (>30% peak) |
| 相比 Megatron | 10x speedup @ 大模型 |
| Turing-NLG | 17B, 41.4 TFlops/GPU |

## 关键洞察

1. **时间局部性** - 参数/梯度/优化器状态并非同时需要
2. **超线性加速** - GPU 增加 → 每 GPU 内存减少 → 更大 batch → 更高算术强度
3. **MP activation 复制可移除** - 减少 MP degree 数量的 activation 内存

## 相关论文

- [[Megatron-LM]] - 模型并行基线
- [[DeepSeekV3]] - FP8 + ZeRO 实践