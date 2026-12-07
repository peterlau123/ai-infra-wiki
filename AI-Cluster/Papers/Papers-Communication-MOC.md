---
tags: [type/moc, domain/communication, domain/training]
created: 2026-07-04
---

# Communication Papers MOC

分布式训练通信优化论文索引。

## Papers

### ZeRO
- [[ZeRO-DeepSpeed]] - Zero Redundancy Optimizer for memory-efficient distributed training

### Megatron-LM
- [[Megatron-LM]] - Model parallelism communication patterns

### Pipeline Parallelism
- [[ZeroBubble]] - Zero bubble pipeline parallelism scheduling

### Flash Communication
- [[FlashCommunicationV2]] - Efficient inter-node communication

## Key Concepts

- **All-Reduce** - Gradient aggregation primitive
- **Ring All-Reduce** - Bandwidth-efficient gradient sync
- **Tensor Parallelism** - Model sharding across GPUs
- **Pipeline Parallelism** - Layer-wise distribution

## Cross-References

- [[Papers-Training-MOC]] - Training parallelism strategies
- [[Papers-Kernel-MOC]] - Memory-efficient kernels