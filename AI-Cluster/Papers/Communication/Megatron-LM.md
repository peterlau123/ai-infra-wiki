---
tags: [type/paper, domain/communication, domain/parallelism, domain/training]
arxiv: 1909.08053
source: Papers/Communication/Megatron-LM.pdf
created: 2026-07-04
---

# Megatron-LM

## 核心论点

通过简单的 intra-layer 模型并行方法在原生 PyTorch 中训练数十亿参数的 Transformer 模型，无需自定义编译器即可克服单 GPU 内存限制，同时实现高扩展效率。

## 设计方案

### 1. Intra-layer 模型并行
- **MLP Block**: Column-parallel 第一 GEMM + Row-parallel 第二 GEMM
- **Self-Attention**: Column-parallel Q/K/V + Row-parallel 输出投影
- 仅需 4 次 all-reduce 操作/transformer layer

### 2. 混合并行策略
- Tensor parallelism 用于多 GPU 服务器内（NVLink）
- Pipeline parallelism 用于跨服务器（点对点通信）
- Data parallelism 用于进一步扩展

### 3. 通信优化
- 将并行 GEMM 与 cross-entropy loss 融合，减少通信量
- 复制 dropout、layer norm 等轻量操作而非广播

### 4. BERT 架构修复
- Layer normalization 位置调整（移至 residual addition 之前）
- 关键发现：原 BERT 架构在 >336M 参数时性能下降

## 主要结果

| 指标 | 数值 |
|------|------|
| 扩展效率 | 76% @ 512 GPUs, 8.3B 参数 |
| WikiText103 | 10.81 perplexity (SOTA) |
| LAMBADA | 66.51% accuracy (SOTA) |
| RACE | 90.9% test accuracy |

## 关键洞察

1. **Layer norm 位置决定 BERT 可扩展性** - 必须位于 residual connection 之前
2. **Column-parallel + 非线性 = 无同步点** - 比 row-parallel 更优
3. **模型并行可实现弱扩展** - 按模型规模而非 batch size

## 相关论文

- [[ZeRO-DeepSpeed]] - 内存优化互补
- [[FlashAttention-v1]] - Kernel 级优化
- [[GPipe]] - Pipeline parallelism