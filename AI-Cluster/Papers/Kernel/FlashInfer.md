---
tags: [type/paper, domain/kernel, domain/attention]
source: Papers/Kernel/flashinfer.pdf
arxiv: N/A (library, no arxiv paper)
created: 2026-07-04
---

# FlashInfer

统一多样化注意力模式（PageAttention、RadixAttention、sparse masks）到单一引擎，JIT 编译 + 动态负载均衡。29-69% ITL reduction，已在 SGLang/vLLM/MLC-Engine 生产部署。

## 相关
- [[FlashAttention-v1]], [[PagedAttention]]