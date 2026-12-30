---
tags: [type/moc, domain/inference, domain/inference/pd-disaggregation]
created: 2026-07-04
---

# Inference PD Separation MOC

Prefill-Decode 分离推理优化论文索引。

## Papers

### DistServe
- [[DistServe]] - Disjoint prefill-decode distribution

### Splitwise
- [[Splitwise]] - Phase-wise resource allocation

### Tutti
- [[Tutti]] - GPU io_uring + SSD-backed KV cache

### Punica
- [[Punica]] - Multi-Tenant LoRA Serving (SGMV kernel)

### Mooncake
- [[Mooncake]] - KVCache transfer optimization
- [[Mooncake-Store-Mechanism]] - 分布式 KV Cache 存储引擎（Master/Client 架构、副本/驱逐/多级存储）

### MemServe
- [[MemServe]] - Memory-centric serving

### AIConfigurator
- [[AIConfigurator]] - 数据驱动的推理配置搜索（PerfDatabase + Pareto，聚合式 vs 分离式对比，+101.6% 吞吐）

### RSInfer
- [[RSInfer]] - 面向 Agent 驱动 RSI 的可热更新推理引擎（微内核状态/逻辑解耦、类型化 GPU 绑定、TLA+ Epoch 2PC，1–2s 热更新）

### TeriInfer
- [[TeriInfer]] - Tiered inference architecture

## Key Concepts

- **Prefill Phase** - Prompt processing stage
- **Decode Phase** - Token generation stage
- **KVCache** - Key-value state caching
- **Phase Separation** - Independent resource allocation

## Cross-References

- [[Papers-Kernel-MOC]] - Memory-efficient kernels
- [[Papers-Benchmark-MOC]] - SLO and throughput metrics