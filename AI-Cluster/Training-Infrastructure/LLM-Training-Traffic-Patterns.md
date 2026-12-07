---
aliases: [LLM Traffic]
created: 2026-07-04
tags: [type/source-analysis, domain/training]
---

# LLM Training Traffic Patterns

## 三种并行策略

| 策略 | 通信 | 大小 |
|------|------|------|
| DP | All-Gather/RS | 10-100MB |
| PP | P2P | 1-10MB |
| EP | All-to-All | MoE |

## Rail-Aligned特征

跨服务器通信在**同GPU索引**间：
```
GPU_2@Server_1 → GPU_2@Server_64
```

NCCL PXN先转发到同索引GPU

## 相关

- [[zCube-Topology]]
- [[ATOP-System]]