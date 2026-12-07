---
tags: [type/paper, domain/inference, domain/inference/pd-disaggregation]
arxiv: 2401.09670
source: Papers/Inference/pd分离/DistServe.pdf
created: 2026-07-04
---

# DistServe

## 核心论点

Prefill/Decode 计算特性根本不同，colocate 导致干扰。Disaggregation 到独立 GPU 可独立优化，显著提升 per-GPU goodput。

## 设计

- Prefill compute-bound, Decode memory-bound
- 各阶段独立并行策略
- KV cache 传输开销 <0.1%

## 结果

| 指标 | vs vLLM |
|------|---------|
| Goodput | 2.0-4.6x |

## 相关

- [[Splitwise]], [[Mooncake]], [[Tutti]]