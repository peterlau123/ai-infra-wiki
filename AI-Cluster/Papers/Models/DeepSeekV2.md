---
tags: [type/paper, domain/models, entity/deepseek, domain/models/moe]
arxiv: 2405.04434
source: Papers/Models/Deepseek/DeepSeekV2.pdf
created: 2026-07-04
---

# DeepSeek-V2

## 核心论点

MLA + DeepSeekMoE 架构实现高性能低成本大规模模型。

## 设计

- **MLA**: KV cache 压缩到潜在空间
- **DeepSeekMoE**: Aux-loss-free 负载均衡
- 共享专家 + 路由专家混合

## 结果

- 236B total, 21B active
- 接近 GPT-4 级别性能
- 成本降低 40%+

## 相关

- [[DeepSeekV3]], [[DeepSeek-R1]]