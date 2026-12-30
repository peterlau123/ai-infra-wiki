---
tags: [type/moc, domain/models, entity/kimi]
created: 2026-12-30
---

# Kimi Models MOC

Kimi 系列模型索引。

## Papers

- [[Kimi-K3.1-Pro]] - KDA + Gated DSA + Stable LatentMoE + AttnRes（2.8T/104B active, 1M context, MXFP4/MXFP8 QAT）

## Key Innovations

- **KDA (Kimi Delta Attention)** - 线性注意力 delta-rule 循环 + 通道级遗忘门（69/93 层），固定大小循环状态替代线性增长 KV
- **Gated DSA** - 从 K3 的 Gated MLA 演进，24 层引入 Indexer（`32×128` 选 Top-2048）+ NoPE
- **Stable LatentMoE** - 路由前 `7168 → 3584` 潜空间降维（通信减半）+ Quantile Balancing + `SiTU-GLU`（896 选 16 + 2 共享）
- **AttnRes** - 8 组块级跨层注意力残差检索
- **原生 QAT** - Routed Experts MXFP4 权重（~1.56 TB）+ MXFP8 激活，核心路径保留 BF16

## 相关

- [[Mooncake-Store-Mechanism]] - 长上下文多轮 Agentic 部署的 KV 存储底座
- [[Papers-Inference-PD-MOC|Inference PD 论文索引]]

## Cross-References

- [[../../AI-Cluster/AI-Cluster|AI Cluster Home]]
