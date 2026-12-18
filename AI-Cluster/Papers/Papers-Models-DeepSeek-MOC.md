---
tags: [type/moc, domain/models, entity/deepseek]
created: 2026-07-04
---

# DeepSeek Models MOC

DeepSeek 系列模型论文索引。

## Papers

### Language Models
- [[DeepSeekLLM]] - Base LLM architecture
- [[DeepSeekV2]] - MoE architecture (MLA, DeepSeekMoE)
- [[DeepSeekV3]] - V3 improvements
- [[DeepSeek-V4]] - 高效百万 token 上下文 (CSA + HCA + mHC)
- [[DeepSeek-V4.1-Flash]] - mHC + CSA2 (Full/Reindex/Reuse) + MoE，全局 KV ≈ 890 B/token

### Reasoning
- [[DeepSeek-R1]] - Reasoning model via RL

### Vision-Language
- [[DeepSeek-VL]] - Vision-language understanding
- [[DeepSeek-VL2]] - VL2 improvements

### OCR
- [[DeepSeek-OCR]] - OCR capabilities

## Key Innovations

- **MLA (Multi-Head Latent Attention)** - Compressed KV cache
- **DeepSeekMoE** - Aux-loss-free load balancing
- **MoE Architecture** - Mixture of Experts for efficiency