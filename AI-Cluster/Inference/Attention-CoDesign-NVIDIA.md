---
tags:
  - inference
  - attention
  - co-design
  - nvidia
  - gqa
  - long-context
  - tensorrt-llm
  - blog-notes
created: 2026-08-06
---

# Co-Designing AI Model Attention (NVIDIA) — 要点笔记

**NVIDIA**, 2026-07-31 | [博客原文](https://developer.nvidia.com/blog/co-designing-ai-model-attention-for-fast-interactive-long-context-inference/) | 作者: Nidhi Bhatia, Samkit Jain, Sai Kishan Pampana, Ritika Borkar, Bita Darvish Rouhani

> ⚠️ 原推送链接为 `codesigning-...`（404），正确 URL 为 `co-designing-...`。

---

## 一句话核心

> 长上下文/Agent 场景下 attention 已成为推理时间的主要占比（DeepSeek-R1 prefill 中从 4K 的 18% 涨到 128K 的 85%），因此 **attention 的"设计"（模型架构）比"实现"（kernel）更决定推理性能**。NVIDIA 用 GEMM 形状算术 + FP8 实测数据，把 group size (G)、head dim (Hsz)、序列长度对 prefill/decode 的影响量化成 **4 条模型-硬件协同设计指南**。

## 核心问题

- Agentic / 长上下文工作负载普及 → 上下文变长 → attention 占推理时间比例飙升
- 之前的博客《AI Model Co-Design: Hardware-Friendly LLM Design》讲总体设计；本篇聚焦 **dense attention 的三个参数**
- 目标：在不牺牲精度的前提下，给出模型开发者可直接照做的 checklist，提升 GPU 利用率、吞吐、交互性

## 分析框架：prefill vs decode 是两个不同问题

| 维度 | Prefill | Decode |
|------|---------|--------|
| Query 长度 | 完整输入 (ISL) | 1 token |
| KV 上下文 | Prompt (ISL) | 完整 KV cache (KVSL) |
| Attention GEMM-M | ISL × G（大） | G（小，通常 8-16） |
| 主要瓶颈 | **计算**（matmul + softmax） | **HBM 带宽**（内存） |
| 扩展规律 | O(ISL²)（二次方） | O(KVSL)（线性） |

> 注意：带 prefix caching 的 Agent 场景，新 turn 的 ISL 短但 prefix cache 长 → **prefill 表现像 decode**。

**Roofline 视角**：算术强度 = FLOPs/字节。Prefill 在 ridge point 之上（计算受限），decode 在之下（内存受限）。推测解码增大有效 GEMM-M = (1+D)×G（D=draft token 数），可使 decode 向计算受限移动。

## 核心方法：GEMM 形状分析（FlashAttention 内核）

FlashAttention 三个融合步骤：BMM1 (Q·Kᵀ, Tensor Core) → online softmax (SFU) → BMM2 (·V, Tensor Core)。BMM 形状决定性能：

| BMM | Phase | Batch | M | N | K |
|-----|-------|-------|---|---|---|
| BMM1 | Prefill | PB×KH | ISL×G | ISL | Hsz |
| BMM1 | Decode | DB×KH | 1×G | KVSL | Hsz |
| BMM2 | Prefill | PB×KH | ISL×G | Hsz | ISL |
| BMM2 | Decode | DB×KH | 1×G | Hsz | KVSL |

## 三大参数的影响（定量结论）

### 1. Group size G（每个 KV head 对应的 query head 数）
- **Prefill 对 G 不敏感**：算术强度 → 2×ISL（与 G 无关）；G 从 1(MHA) 变到 64(MQA)，prefill 运行时间变化 **<1%**
- **Decode 算术强度 ≈ 2×G**：G 翻倍 → decode 运行时间约减半（G=1→8 有 8x 增益）；G>16 后 32K 曲线趋平（固定开销 + flash-decoding reduction 主导）
- **Guideline 1: 为 decode 把 G 推高**。Nemotron 3 采用 GQA 仅 2 个 KV head 即为实例

### 2. Head dimension Hsz
- Hsz 不改变算术强度（FLOPs 与 bytes 同步翻倍），但**必须与硬件对齐**：
  - GPU tile 宽 128 + 128 字节内存粒度 → Hsz=64 仍按 128 付费，**Hsz ≥ 512 逼近 TMEM 容量极限**
  - 推荐 **Hsz = 128 或 256**
- 大 Hsz 在 prefill 中摊销 softmax（softmax 开销与 Hsz 无关，只与 token 数相关）
- **Guideline 2: 用 128 或 256**

### 3. 序列长度
- Prefill：ISL² 工作 vs ISL 线性 KV 流量 → 算术强度随 ISL 线性上升，保持计算受限；ISL 翻倍 ≈ 运行时间 4x
- Decode：每步读全量 KV cache → 内存受限；KVSL 翻倍 ≈ 运行时间 2x
- **Guideline 3: 尽量缩减有效 KV state** —— KV cache 压缩、稀疏/滑动窗口 attention、混合架构（如 Nemotron 3 只有部分层持有增长型全局 KV）

## 并行策略：让 KV head 数 (KH) 决定方案

- **TP ≤ KH**：TP 按 head 切分，KH 必须能均分到各 GPU；TP > KH 时同一 KV head 的 query head 跨 rank，**KV 状态被复制**（内存+带宽浪费）
- 少 KV head 模型（Nemotron 3 只有 2 个，MQA 只有 1 个）很快耗尽 TP → 换路：
  - **ADP (Attention Data Parallelism)**：按请求切分
  - **KVP (KV Parallelism)**：长序列 KV cache 跨 GPU 切分
  - **EP**：FFN（MoE）按专家切分
- TensorRT-LLM 实现：**Wide EP**（ADP+EP）、**Helix Parallelism**（KVP+EP）
- **Guideline 4: 并行策略由 KH 决定**

## 四步 Co-Design Checklist（结果）

| # | 指南 | 理由 |
|---|------|------|
| 1 | **G 推高**（为 decode） | prefill 对 G 不敏感；decode 算术强度 ≈ 2G |
| 2 | **Hsz = 128/256** | 对齐 GPU tile 与 128B 传输；大 Hsz 隐藏 prefill softmax |
| 3 | **缩减有效 KV state** | prefill O(ISL²) vs decode O(KVSL)，压缩/稀疏/混合架构 |
| 4 | **KH 决定并行** | TP≤KH；少 KH 用 Wide EP / Helix Parallelism |

## 后续与影响

- 预告下一篇：**sparse attention** 的 co-design
- 与上篇《AI Model Co-Design: Hardware-Friendly LLM Design》构成系列
- TensorRT-LLM 已落地 Wide EP / Helix Parallelism
- 对模型开发者：架构选择（GQA 组大小、head dim、是否用混合 KV 架构）直接决定推理性价比

## 对本机 MetaX / vLLM 工作的启示

- ✅ **GQA 组大小选择**：本机 Qwen3-1.7B 等模型做 vLLM×MetaX 适配时，decode 性能随 G 变化的 2x/翻倍规律可直接指导 kernel 优化预期（G 小则 decode 内存受限严重）
- ✅ **head dim 对齐**：MetaX C500X 的 tile/TMEM 结构若接近 128B 对齐逻辑，Hsz=64 按 128 付费的教训同样适用；算子测试工具 (swai_ut) 可加 head-dim 对齐的基准用例
- ✅ **TP ≤ KH 约束**：vLLM 在国产卡上做 TP 并行时，KH 少的模型（MQA/GQA-2）会触发 KV 复制 → 应优先验证 ADP/KVP 类方案（与团队 PyTorch 通信原语工作线直接相关）
- ✅ **prefix caching 场景**：Agent 多轮对话 + 长 prefix → prefill 表现像 decode，调度器/显存管理要按 decode 模型预估
- ✅ **方法可复用**：用 GEMM 形状 + roofline 预测量化瓶颈的这套分析，可套用于 MetaX 硬件（FLOPs/带宽比率不同，需重算 ridge point）

## 相关链接

- 本文: https://developer.nvidia.com/blog/co-designing-ai-model-attention-for-fast-interactive-long-context-inference/
- 上篇: 《AI Model Co-Design: Hardware-Friendly LLM Design》
- 关联笔记: [[Papers-Inference-PD-MOC\|Inference PD 论文]]、[[Eagle-Speculative\|Eagle 推测解码]]（推测解码可抬升 decode 算术强度）
