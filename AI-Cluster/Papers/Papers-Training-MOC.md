---
tags: [type/moc, domain/training, domain/parallelism]
created: 2026-07-04
---

# Training Papers MOC

分布式训练策略论文索引。

## Papers

### ZeroBubble
- [[ZeroBubble]] - Zero bubble pipeline parallelism

### Context Parallelism
- [[ContextParallel]] - Long sequence context distribution

### Sequence Parallelism
- [[Sequence-Parallelism]] - Sequence dimension parallelism

### Megatron-LM
- [[Megatron-LM]] - Efficient large-scale training

## Key Concepts

- **Pipeline Parallelism** - Stage-wise execution
- **Tensor Parallelism** - Intra-layer sharding
- **Sequence Parallelism** - Long sequence handling
- **Memory Optimization** - Activation checkpointing

## Cross-References

- [[Papers-Communication-MOC]] - Communication patterns
- [[Papers-Kernel-MOC]] - Memory-efficient kernels