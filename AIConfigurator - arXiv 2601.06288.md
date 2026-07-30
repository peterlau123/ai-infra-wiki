---
tags:
  - paper
  - llm-inference
  - performance-optimization
  - nvidia
  - moe
  - config-search
  - arxiv
---

# AIConfigurator (arXiv 2601.06288) — 要点笔记

**NVIDIA**, 2026-01 | [论文链接](https://arxiv.org/abs/2601.06288) | 数据驱动的 LLM 推理配置优化工具，CPU 秒级搜索，无需 GPU 实测。

---

## 核心问题

- LLM 推理 **配置空间 > 10,000 种排列**（并行策略 × batch size × 量化 × 运行时参数）
- **框架异构**：TRT-LLM / vLLM / SGLang / Dynamo，各自内核和调度不同
- 手动调优 + exhaustive benchmark **成本极高且结果次优**
- 分离式服务（disaggregated）进一步增加复杂度

## 方法

将推理拆解为可建模的原语，基于 **真实硬件测量的算子级性能数据库** 组合预测端到端性能。

**5 个组件**：PerfDatabase（离线实测算子性能）→ TaskRunner（构建搜索空间）→ InferenceSession（估算 TTFT/TPOT）→ Pareto Analyzer（筛选 Pareto 最优）→ Generator（生成框架启动文件）

**3 种服务模式显式建模**：
- **Static**：固定 batch 顺序执行
- **Aggregated**（Continuous Batching）：prefill/decode 混合，rate-matching 防 decode starvation
- **Disaggregated**：独立 GPU 池，`(x)P(y)D` rate matching 找最优组合，`R_sys = min(R_pre, R_dec)`

## 关键数据

**预测精度（MAPE）**
| 场景 | TPOT | TTFT |
|------|------|------|
| Qwen3-32B (TRT-LLM) | 8.2% | 22.1% |
| Qwen3-235B MoE (TRT-LLM) | **6.8%** | 18.3% |
| Qwen3-32B (vLLM) | 11.9% | 16.9% |
| DeepSeek V3 分离式（吞吐/速度） | 25.5% / 14.9% | 交互区降至 **13.2% / 3.4%** |

**搜索效率（vs GPU 实测）**
| 模型 | AIConfigurator | GPU Benchmark | 加速比 |
|------|---------------|---------------|--------|
| Llama3.1-8B (339 configs) | 0.52s | 24.4 hr | **171,000×** |
| Qwen3-32B (358 configs) | 0.72s | 35.4 hr | **177,000×** |
| Qwen3-235B (506 configs) | 0.84s | 99.5 hr | **427,000×** |
- 单次配置估算中位数 **~1.5ms**，与模型规模无关

**生产收益**
| 模型 | 架构 | 提升 |
|------|------|------|
| Qwen3-32B | Dense | **+40%** |
| DeepSeek-V3 | MoE | **+50%** |

**案例：Qwen3-32B-FP8 on 8×H200**（SLA: TTFT ≤ 1200ms, speed ≥ 60 tok/s）
- **聚合式最优**：1×TP2, BS=8 → 321.5 tokens/s/GPU
- **分离式最优**：P:4×TP1 + D:2×TP2, BS(P)=1/BS(D)=80 → **648.3 tokens/s/GPU**
- **提升 +101.6%**

## 关键结论

- 传统启发式（"TP within node, PP across nodes"）无法捕捉计算与网络的 **非线性交互**
- 分离式服务 **不是 universally better**，收益取决于模型/硬件/带宽的交互
- **框架级运行时标志**（CUDA graphs、KV-cache 比例）对性能影响巨大，常被忽略
- MoE 的 expert load 呈 **幂律分布**（α≈1.2 时 20% expert 处理 70% token），AIConfigurator 显式建模此效应

## 局限

- 仅支持 NVIDIA GPU（Ampere/Ada/Hopper/Blackwell）
- 未覆盖 speculative decoding、sparse attention 等新技术
