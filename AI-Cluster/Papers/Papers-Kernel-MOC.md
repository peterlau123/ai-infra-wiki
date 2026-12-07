---
tags: [moc, kernel, flashattention, memory]
created: 2026-07-04
---

# Kernel Papers MOC

GPU Kernel 优化论文索引。

## Papers

### FlashAttention Series
- [[FlashAttention-v1]] - IO-aware exact attention
- [[FlashAttention-v2]] - Parallelism optimization
- [[FlashAttention-v3]] - Hopper architecture optimization

### FlashInfer
- [[FlashInfer]] - Flexible attention kernels

### Safe Kernel Programming
- [[cuTile-Rust]] - Fearless concurrency on the GPU (Rust ownership for tile kernels)

### Speculative Decoding Kernels
- [[Fast-Inference-Speculative]] - Speculative decoding kernels

## Key Concepts

- **Memory-Efficient Attention** - Reduce HBM access
- **IO-Awareness** - Kernel design for memory hierarchy
- **Tiling** - Block-wise computation
- **Async Operations** - Memory-compute overlap

## Cross-References

- [[Papers-GPU-Hopper-MOC]] - Hopper architecture
- [[Papers-Decoding-MOC]] - Speculative decoding