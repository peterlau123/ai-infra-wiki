---
tags: [type/paper, domain/training, domain/parallelism]
source: Papers/Training/context_parallel.pdf
arxiv: N/A (待查找)
created: 2026-07-04
---

# Context Parallelism

序列维度分布实现百万 token prefill 近线性扩展。Ring Pass-KV/Q，GQA 优势 16x 消息减少。1M context 77s @ 128 GPUs, 93% efficiency。

## 相关
- [[FlashAttention-v3]]