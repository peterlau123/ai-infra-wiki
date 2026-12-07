---
tags: [type/paper, domain/kernel, domain/attention]
arxiv: 2205.14135
source: Papers/Kernel/flashattention-1.pdf
created: 2026-07-04
---

# FlashAttention: IO-Aware Exact Attention

## 核心论点

**注意力计算瓶颈是内存访问而非 FLOPs**。通过 IO-aware 的 tiling 策略，将 HBM 访问从 Θ(Nd + N²) 降至 Θ(N²d²/M)，实现快速且内存高效的精确注意力。

## 设计方案

### 1. Tiling
- 将 Q, K, V 分块到 SRAM
- 增量计算部分注意力结果
- 通过跟踪 softmax 统计量（max + sum）正确合并

### 2. Recomputation
- 不存储 N×N 注意力矩阵
- 仅保存输出 O 和 softmax 统计量
- Backward 时在 chip 上重新计算

### 3. Kernel Fusion
- 所有操作融合为单一 CUDA kernel
- 输入一次 HBM load → 输出一次 HBM write

## 主要结果

| 指标 | 数值 |
|------|------|
| BERT-large | 15% faster training |
| GPT-2 | 3x faster vs HuggingFace |
| 内存 | 线性而非二次增长 |
| HBM 访问 | 40.3GB → 4.4GB (GPT-2) |

## 关键洞察

1. **SRAM 10x faster than HBM** - 19TB/s vs 1.5TB/s
2. **Recompute faster than cache** - 避免 HBM 写入是关键
3. **精确注意力可以快** - 无近似即可超越近似方法

## 相关论文

- [[FlashAttention-v2]] - 并行优化
- [[FlashAttention-v3]] - Hopper 异步
- [[FlashInfer]] - 通用注意力引擎