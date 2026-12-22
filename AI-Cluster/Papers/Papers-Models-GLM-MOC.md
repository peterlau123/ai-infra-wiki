---
tags: [type/moc, domain/models, entity/zhipu]
created: 2026-12-22
---

# GLM Models MOC

智谱（Z.ai）GLM 系列模型索引。

## Papers & Analysis

- [[GLM-5.3]] - `GlmMoeDsaForCausalLM` 网络结构与数据流分析（753B/40B active, 78 层, MLA + DSA + IndexShare, 1M context）

## Key Innovations

- **IndexShare** - 跨 4 层周期复用 DSA `topk_idx`（21 Full + 57 Shared），1M 上下文降低 2.9× FLOPs
- **MLA + DSA Lightning Indexer** - 512+64 低秩 KV 压缩结合 32×128 ReLU 轻量索引（Top-2048）
- **Always-On Reasoning** - 常开思考模式，支持 `low` / `high` / `max` 三档推理预算
- **MTP (NextN)** - 多 Token 投机解码草稿头

## 相关

- [[DeepSeek-V4.1-Flash]] - 同类 MLA + Lightning Indexer + 跨层复用对比
- [[MiniMax-M3]] - 块级稀疏注意力（MSA）与 1M 上下文对比

## Cross-References

- [[../../AI-Cluster/AI-Cluster\|AI Cluster Home]]
