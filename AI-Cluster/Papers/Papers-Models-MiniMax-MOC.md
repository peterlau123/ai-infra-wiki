---
tags: [type/moc, domain/models, entity/minimax]
created: 2026-08-19
---

# MiniMax Models MOC

MiniMax 系列模型索引。

## Papers

- [[MiniMax-M3]] - MSA 稀疏注意力驱动的原生多模态 MoE（109B/6B active, 1M context）

## Key Innovations

- **MSA (MiniMax Sparse Attention)** - 块级稀疏注意力：Index Branch 选 Top-k block + Main Branch 精确稀疏注意力，1M 上下文计算量减 28.4×
- **MTP-7** - 7 模块 Multi-Token Prediction 投机解码
- **swigluoai** - SwiGLU 变体（alpha 1.702 + limit 7.0 数值稳定化）
- **原生多模态** - 文本+图像+视频从预训练起统一训练

## 相关

- [[Mooncake-Store-Mechanism]] - M3 长上下文部署的 KV 存储底座
- [[Papers-Inference-PD-MOC\|Inference PD 论文索引]]

## Cross-References

- [[../../AI-Cluster/AI-Cluster\|AI Cluster Home]]
