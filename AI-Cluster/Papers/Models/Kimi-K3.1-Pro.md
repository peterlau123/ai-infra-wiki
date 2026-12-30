---
tags: [type/source-analysis, domain/models/moe, domain/attention, domain/inference/kv-cache, entity/kimi]
source: Moonshot AI Kimi-K3.1-Pro 公开技术资料 / config.json / vLLM & SGLang 适配文档（2026）
created: 2026-12-30
---

# Kimi-K3.1-Pro：KDA + Gated DSA + Stable LatentMoE + AttnRes 架构与推理优化指南

Moonshot AI 开源的 **2.8T 总参 / 104B 激活**、原生多模态 **1M 上下文** 前沿模型。相比 Kimi-K3，将 24 层 Gated MLA 升级为 **Gated DSA**，结合 69 层 **KDA**、896 选 16 **Stable LatentMoE**、8 组 **AttnRes** 与原生 **MXFP4/MXFP8 QAT**，大幅降低超长上下文与 Agentic 场景的 KV 与通信瓶颈。

---

## 元信息与核心规格

| 维度 | 取值 |
|---|---|
| 总参数 / 激活参数 | `~2.8T` / `~104B`（激活率 **~3.7%**） |
| 上下文窗口 / 词表 | `1,048,576`（1M tokens）/ `163,840` |
| 层数与宽度 | `93` 层（1 层 Dense + 92 层 MoE），`hidden_size = 7168`，`num_attention_heads = 96` |
| 混合注意力配比 | **69 层 KDA**（Kimi Delta Attention）+ **24 层 Gated DSA**（含 NoPE，由 K3 的 Gated MLA 演进），约 **3:1 交错** |
| DSA Indexer 与 KV | `32` 头 × `128` 维，`index_topk = 2048`；全局 KV ≈ **33 KiB/token (BF16)** |
| Stable LatentMoE | `896` routed experts（**top-16** 激活）+ `2` shared experts；Latent 路由维 `3584`（`hidden/2`）；专家中间维 `3072`；激活函数 `SiTU-GLU` |
| 跨层残差 | `8` 组 Block Attention Residuals（`AttnRes`） |
| 原生多模态 | `MoonViT-V2`（~401M 参数，文本/图像/视频统一 NTP 训练） |
| 原生 QAT 量化 | Routed Experts **MXFP4** 权重（~1.56 TB 落盘）+ **MXFP8** 激活；Attention / Shared Experts / MoonViT-V2 保持 **BF16** |

---

## 整体架构与单层数据流

```mermaid
flowchart TD
    IN["Multimodal Input (Text / Image / Video)"] --> VIT["MoonViT-V2 (~401M, BF16)"]
    VIT --> D0["L0 Dense Layer"]
    D0 --> BLK["L1–L92 Hybrid Blocks (3×KDA : 1×Gated DSA, 8×AttnRes Groups)"]

    subgraph LAYER["单层数据流（Hybrid Block）"]
        ATT_KDA["KDA (69层): 通道遗忘门 + 固定大小循环状态"]
        ATT_DSA["Gated DSA (24层): Indexer 32×128 选 Top-2048 + NoPE"]
        AR["AttnRes (8 组块级跨层检索汇聚)"]
        DOWN["Latent 降维: 7168 → 3584"]
        A2A["All-to-All Dispatch (通信减半)"]
        EXP["16/896 Routed Experts (MXFP4, SiTU-GLU, 3072)"]
        COMB["Combine + 升维回 7168"]
        SH["2 Shared Experts (BF16)"]

        ATT_KDA --> AR
        ATT_DSA --> AR
        AR --> DOWN --> A2A --> EXP --> COMB
        AR --> SH
    end

    BLK --> LAYER
```

---

## 核心架构组件拆解

| 组件 | 核心机制 | 设计意图 |
|---|---|---|
| **KDA (Kimi Delta Attention)** | 线性注意力 delta-rule 循环机制 + 通道级遗忘门（69/93 层） | 以**固定大小循环状态**替代线性增长 KV Cache，1M 上下文显存减约 75% |
| **Gated DSA (vs K3 Gated MLA)** | 在 24 层全召回注意力引入 Indexer（`32×128` 选 Top-2048）+ NoPE + 门控 | 将长上下文全注意力与索引打分限制在 Top-2048 相关 token，加速长文本 decode |
| **Stable LatentMoE** | 路由前 `7168 → 3584` 潜空间降维 + RMSNorm + Quantile Balancing + `SiTU-GLU`（有界缩放 sigmoid GLU） | 跨卡 All-to-All 通信量减半，防止 896 选 16 极高稀疏度下的专家坍塌 |
| **AttnRes (8 Block Groups)** | 保留 8 组块级摘要状态，深层按学习权重直接检索历史块表示 | 避免传统累积残差稀释早期层信息 |
| **Native QAT (MXFP4/MXFP8)** | 训练期原生量化感知：Routed Experts 用 MXFP4 权重 + MXFP8 激活，核心路径保留 BF16 | 无明显精度损失将 2.8T 模型压至 ~1.56 TB 可落盘体积 |
| **MoonViT-V2** | ~401M 视觉编码器，文本/图像/视频统一 Next-Token Prediction 训练 | 原生多模态对齐，无需事后适配器 |

---

## 推理优化 Hint（工程落地实战）

```mermaid
flowchart LR
    H1["1. 权重/KV 双压缩<br/>(MXFP4 + nvfp4_ds_mla)"] --> H2["2. 混合状态 Prefix Cache<br/>(KDA 快照 + DSA 分页 KV)"]
    H2 --> H3["3. Latent 先降维再 A2A<br/>+ PD 分离"]
    H3 --> H4["4. KDA/DSA 算子融合<br/>+ CUDA Graph"]
    H4 --> H5["5. AttnRes 块级显存复用<br/>+ fastsafetensors 加载"]
```

| # | 优化维度 | 具体工程 Hint | 预期收益 |
|---|---|---|---|
| **1** | **权重与 KV 双重压缩** | Routed Experts 启用原生 **MXFP4** 权重（~1.56 TB）+ **MXFP8** 激活，Attention/Shared Experts/MoonViT-V2 保持 BF16；KV Cache 使用 `nvfp4_ds_mla` / FP8 压缩（仅 24 层存 token KV） | 突破 1M 上下文显存墙，BF16 ~33 KiB/tok 进一步压缩 2–4× |
| **2** | **混合状态 Prefix Caching** | KDA 循环状态不可按 token 截断复用，需在 RadixAttention / Prefix Caching 中同步保存 **KDA 状态快照（Checkpoint）** 与 DSA 分页 KV；多轮 Agentic 配合 Host DRAM L2（HiCache / [[Mooncake-Store-Mechanism]]）卸载 | 大幅降低多轮长前缀重复计算与 TTFT |
| **3** | **Stable LatentMoE 通信优化** | 务必在 EP All-to-All Dispatch **之前**完成 `7168 → 3584` 降维、Combine **之后**再升维；针对 896 选 16（1/56）极高稀疏度开启在线 **EPLB** 防专家热点偏斜 | 跨卡 All-to-All 通信 payload 直接减半，缓解长尾 straggler |
| **4** | **并行拓扑与 PD 分离** | 单机优先 `TP=8`（NVLink / GB300 / B300 / MI355X）+ 跨机宽 `EP` 切分 896 专家；1M 场景启用 **Prefill/Decode 分离**（Prefill 池大 TP/EP 消化计算密集 prompt，Decode 池专注低延迟大 batch） | 消除长 prompt prefill 对 decode 的干扰 |
| **5** | **KDA + Gated DSA 算子融合** | DSA 融合 Indexer `Q/K` LayerNorm、Top-2048 打分与稀疏 slot 过滤（`FLASHINFER_MLA` / SGLang JIT）；KDA 区分 Prefill（Chunkwise 矩阵并行）与 Decode（Fused Recurrent），将 93 层 decode 步封装入 CUDA Graph | 消除 Host launch 开销与稀疏索引访存瓶颈 |
| **6** | **AttnRes 显存复用与快加载** | 仅保留 8 组 Block 摘要状态并做融合加权归约，避免深层反复搬运 `[S, 7168]` 激活；启动加 `--load-format fastsafetensors` | 减少中间激活显存，显著缩短 ~1.56 TB 权重冷启动耗时 |

---

## 推理优化需要关注的点（以 vLLM 为例，按 ROI 从高到低）

```mermaid
flowchart LR
    P0["P0 极高 ROI<br/>TP/EP 拓扑 · MXFP4/KV 压缩"] --> P1["P1 高 ROI<br/>Prefix Cache · MoE/A2A 后端"]
    P1 --> P2["P2 中高 ROI<br/>CUDA Graph/批控 · EPLB"]
    P2 --> P3["P3 进阶架构 ROI<br/>PD 分离/L2 卸载 · 投机解码"]
```

| 优先级 | 关注点 | vLLM 关键配置 / 做法 | 投入成本 | 预期收益与适用场景 |
|---|---|---|---|---|
| **P0 · #1** | **并行拓扑与 EP 切分** | `--tensor-parallel-size 8` + `--enable-expert-parallel`（跨机配 `--data-parallel-size`） | 极低（启动参数） | **决定能否高效跑通**：896 专家按 EP 分片，单机 NVLink 走 TP8、跨机扩 EP/DP |
| **P0 · #2** | **权重与 KV 双重压缩** | 权重用原生 MXFP4/MXFP8 QAT；KV 开 `--kv-cache-dtype nvfp4_ds_mla`（或 `fp8`）并调优 `--gpu-memory-utilization` | 极低（1 行参数） | **并发与上下文翻倍**：24 层 DSA KV 再压 2–4×，直接释放 1M 显存墙 |
| **P1 · #3** | **混合状态 Prefix Caching** | `--enable-prefix-caching`（同步管理 KDA 循环状态快照 + DSA 分页 KV） | 低（1 行参数） | **TTFT 降 2–4×**：Agentic 多轮会话/长系统提示词高命中场景收益极大 |
| **P1 · #4** | **MoE 内核与 All-to-All 后端** | `--moe-backend deep_gemm_mega_moe`；机内 NVLink 用 `--all2all-backend flashinfer_nvlink_one_sided`，跨机 RDMA 用 `deepep_v2` / `moonep` | 低（参数选型） | **吞吐提 20%–50%+**：配合 LatentMoE `7168→3584` 降维，压低 EP 通信延迟 |
| **P2 · #5** | **CUDA Graph 与批控调度** | 保持 vLLM V1 CUDA Graph 开启；按 SLA 调 `--max-num-batched-tokens` / `--max-num-seqs` 与 Chunked Prefill | 中（需压测调参） | **稳住 TPOT**：消除 93 层细粒度算子的 Host launch 开销，平衡 TTFT/TPOT |
| **P2 · #6** | **在线专家负载均衡（EPLB）** | `--enable-eplb` + `--eplb-config '{"window_size":512,"step_interval":1024,"num_redundant_experts":128}'` | 中（占冗余专家显存） | **降长尾延迟**：缓解 896 选 16（1/56）极高稀疏度下的热点专家 straggler |
| **P3 · #7** | **PD 分离与 L2 KV 卸载** | 结合 `llm-d` / [[Mooncake-Store-Mechanism]] 做 Prefill/Decode 池分离 + Host DRAM L2 卸载 | 高（集群架构改造） | **1M 混部稳态**：消除超长 prompt prefill 对 decode 的阻塞，适合大规模生产集群 |
| **P3 · #8** | **投机解码与启动/解析配套** | 低并发延迟敏感场景加 MTP/EAGLE；必配 `--load-format fastsafetensors`、`--tool-call-parser kimi_k3 --reasoning-parser kimi_k3` | 中高（投机需校准）/ 极低（加载解析） | 单流速度提升 + 加速 ~1.56 TB 权重冷启动 + 完整支持工具调用与推理输出 |

### vLLM 生产部署参考命令

```bash
vllm serve moonshotai/Kimi-K3.1-Pro \
  --trust-remote-code \
  --tensor-parallel-size 8 \
  --enable-expert-parallel \
  --moe-backend deep_gemm_mega_moe \
  --all2all-backend flashinfer_nvlink_one_sided \
  --kv-cache-dtype nvfp4_ds_mla \
  --enable-prefix-caching \
  --max-model-len 1048576 \
  --load-format fastsafetensors \
  --tool-call-parser kimi_k3 \
  --reasoning-parser kimi_k3 \
  --override-generation-config '{"temperature":1.0,"top_p":0.95}'
```

> 跨节点 RDMA 场景将 `--all2all-backend` 切为 `deepep_v2` 或 `moonep`；高稀疏热点场景按显存余量追加 `--enable-eplb` 与 `--eplb-config`。
