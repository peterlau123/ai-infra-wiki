---
tags: [type/source-analysis, domain/models/moe, domain/attention, domain/inference/kv-cache, entity/zhipu]
source: zai-org/GLM-5.3 (Hugging Face config.json & GlmMoeDsaForCausalLM) + Z.ai 官方技术文档
created: 2026-12-22
rating: ⭐⭐⭐⭐⭐
---

# GLM-5.3：MLA + DSA Lightning Indexer + IndexShare 的百万上下文 MoE 架构

> Zhipu AI（Z.ai）, 2026. ~753B 总参 / ~40B 激活，**1M 上下文 / 128K 输出**。核心架构沿用 GLM-5.2 的 **`GlmMoeDsaForCausalLM`**（MLA + DeepSeek Sparse Attention + **IndexShare** 跨层索引复用），能力跃迁来自大规模长程强化学习后训练；推理思考（Thinking）常开（`low` / `high` / `max`）。

![[GLM-5.3-模型结构.svg]]

## 元信息与核心超参

| 维度 | 取值 | 说明 |
|------|------|------|
| 架构类 | `GlmMoeDsaForCausalLM` | MoE + MLA + DeepSeek Sparse Attention (DSA) |
| 参数规模 | ~753B 总参 / ~40B 激活 | 权重与 GLM-5.2 同基座，5.3 为强化后训练版本 |
| 层数 | **78 层** | 前 3 层 Dense（`first_k_dense_replace = 3`）+ 后 75 层 MoE |
| `hidden_size` | `6144` | 残差流维度 |
| `vocab_size` | `154,880` | Tokenizer 词表 |
| 上下文 / 输出 | `1,048,576 (1M)` / `128K` | IndexShare 支撑 1M 无损长上下文 |
| MLA 注意力 | `64` heads · `q_lora = 2048` · `kv_lora = 512` | `qk_nope = 192` · `qk_rope = 64` · `v_head_dim = 256` |
| DSA Indexer | `32` heads × `128` 维 · `index_topk = 2048` | `indexer_rope_interleave = true` |
| IndexShare | **`21` 层 `full` + `57` 层 `shared`** | `indexer_types` 逐层声明，每 4 层重算 1 次 |
| Dense FFN | `intermediate_size = 12288` | 仅 L0–L2，SwiGLU（`silu`） |
| MoE FFN | `256` routed（`top-8`）+ `1` shared | `moe_intermediate_size = 2048` · `routed_scaling_factor = 2.5` |
| 投机解码 | MTP（`num_nextn_predict_layers`） | NextN 草稿头，加速长输出 Decode |
| 精度 | `bfloat16` / FP8（`F8_E4M3`） | 生产推理常用块量化 FP8 |

## 宏观网络结构与 78 层排布

```mermaid
flowchart TD
    IN["token_ids [B, S]"] --> EMB["Token Embedding (154880 → 6144)"]
    EMB --> DENSE["L0–L2: Dense 层 (3 层)<br/>Full Indexer · MLA · Dense SwiGLU (12288)"]
    DENSE --> MOE["L3–L77: MoE + IndexShare (75 层)<br/>18 层 Full + 57 层 Shared · 256 routed top-8 + 1 shared (2048)"]
    MOE --> NORM["Final RMSNorm [B, S, 6144]"]
    NORM --> LM["LM Head (6144 → 154880)<br/>Logits [B, S, 154880]"]
    NORM --> MTP["MTP (NextN)<br/>投机解码草稿分支"]
```

| 层段 | 层数 | FFN 类型 | Indexer 类型（`indexer_types`） | 是否持有独立 Indexer 权重 |
|------|------|----------|--------------------------------|--------------------------|
| L0 – L2 | 3 | Dense SwiGLU (`12288`) | **Full**（3 层） | ✅ 持有，并写入 Indexer Cache |
| L3 – L77 | 75 | MoE（256 选 8 + 1 共享，`2048`） | **Full**（18 层） | ✅ 持有，更新 `topk_idx [S, 2048]` |
| L3 – L77 | 75 | MoE（256 选 8 + 1 共享，`2048`） | **Shared**（57 层） | ❌ 无权重，复用前序 Full 层 `topk_idx` |

## 单层端到端数据流（张量形状级）

```mermaid
flowchart TD
    X["h_in [S, 6144]"] --> RN1["Input RMSNorm [S, 6144]"]

    RN1 --> QA["q_a_proj: 6144 → 2048"]
    QA --> QN["q_a_layernorm (RMSNorm)"]
    QN --> QB["q_b_proj: 2048 → 64×256"]
    QB --> QS["q_nope [S,64,192] + q_rope [S,64,64]"]

    RN1 --> KVA["kv_a_proj_with_mqa: 6144 → 512+64"]
    KVA --> KVS["c_KV [S,512] + k_rope [S,64]"]
    KVS --> KVN["RMSNorm(512) + RoPE(64)"]
    KVN --> KVC["MLA KV Cache [S, 576]<br/>每层独立存储"]
    KVC --> KVB["kv_b_proj / 权重吸收<br/>K(192) & V(256) × 64H"]

    RN1 --> IDX["Lightning Indexer (仅 Full 层)<br/>q_I: 32×128 · k_I: 128 → Indexer Cache<br/>w: 6144 → 32"]
    IDX --> TOPK["I(t,s) → Top-2048<br/>topk_idx [S, 2048]"]
    SH["Shared 层: 直接复用前序 topk_idx"] -.-> TOPK

    QS --> ATT["Sparse Core Attention<br/>仅 Gather ≤ 2048 个 KV Token<br/>[S, 64, 256] = [S, 16384]"]
    KVB --> ATT
    TOPK -.-> ATT

    ATT --> OP["o_proj: 16384 → 6144"]
    OP --> ADD1["Residual Add ① (+ h_in)"]
    X -.-> ADD1

    ADD1 --> RN2["Post-Attn RMSNorm [S, 6144]"]
    RN2 --> FFN["L0–L2: Dense SwiGLU (12288)<br/>L3–L77: MoE (256 选 8 ×2.5 + 1 共享, 2048)"]
    FFN --> ADD2["Residual Add ②"]
    ADD1 -.-> ADD2
    ADD2 --> OUT["h_next [S, 6144]"]
```

## 核心机制 1：MLA + DSA Lightning Indexer

```text
输入 x = RMSNorm(h_in)  [S, 6144]
  ├─ Q 低秩支路:  q_a(6144→2048) → RMSNorm → q_b(2048→16384) → [S, 64, 192+64]
  ├─ KV 压缩支路: kv_a(6144→576) → c_KV(512, RMSNorm) + k_rope(64, RoPE) → 写 MLA KV Cache
  └─ Indexer 支路 (仅 21 个 Full 层):
       q_I = RoPE_interleave(W_IQ · x)   [S, 32, 128]
       k_I = RoPE_interleave(W_IK · c)   [S, 128]  → 写 Indexer Cache
       w   = weights_proj(x)             [S, 32]
       I(t, s) = Σ_h w_{t,h} · ReLU(q_{I,t,h} · k_{I,s})  →  topk_idx [S, 2048]
```

| 组件 | 关键设计 | 作用 |
|------|----------|------|
| **MLA 低秩压缩** | `kv_lora_rank = 512` + `qk_rope = 64` = `576` 维/token | 将 KV Cache 从 `64×(192+256)` 压缩至 `576` 维，**压缩比 ≈ 49.8×** |
| **Lightning Indexer** | `32` 头 × `128` 维 + **ReLU** 打分 + 标量头权重 `w` | 轻量扫描全上下文，免 softmax 过滤出最相关的 Top-2048 token |
| **双 Cache 分离** | MLA KV Cache（78 层全有）+ Indexer Cache（仅 21 Full 层） | 解耦精确注意力存储与稀疏路由存储，大幅节省长上下文显存 |

## 核心机制 2：IndexShare 跨层索引复用

相邻层的 Top-K 稀疏注意力集合存在 **70%–100%** 的高度重叠。IndexShare 将 78 层按 4 层周期划分为 `Full` 与 `Shared` 两类，仅在 Full 层重算索引。

```mermaid
flowchart LR
    F["Layer k · Full<br/>运行 Indexer + 写 Indexer Cache"] -->|"topk_idx [S, 2048]"| S1["Layer k+1 · Shared<br/>跳过 Indexer · 独立 MLA KV"]
    F -->|"topk_idx [S, 2048]"| S2["Layer k+2 · Shared<br/>跳过 Indexer · 独立 MLA KV"]
    F -->|"topk_idx [S, 2048]"| S3["Layer k+3 · Shared<br/>跳过 Indexer · 独立 MLA KV"]
```

| 维度 | 跨层**共享** | 每层**独立** |
|------|-------------|-------------|
| 数据对象 | `topk_idx [S, 2048]`（选中的 KV 位置索引） | **MLA KV Cache**（`c_KV [512] + k_rope [64]`） |
| 权重持有 | 仅 **21 个 Full 层**持有 Indexer 权重 | 全部 **78 层**均持有独立 `q/kv/o_proj` |
| 收益 | 省去 **3/4** 索引计算；**1M 上下文降低 2.9× FLOPs** | 保留每层独立的语义表达与注意力输出 |

> **避坑提示**：57 个 `shared` 层在 safetensors 权重中**不包含** Indexer 参数；推理框架必须按 `indexer_types` 条件初始化，否则会报缺失参数错误（missing tensors）。

## Prefill vs Decode 双阶段数据流与 KV Cache 形态

```mermaid
flowchart LR
    subgraph PRE["Prefill 阶段（算力密集）"]
        P1["MLA KV Cache<br/>[S, 576]"] --> P2["kv_b_proj 显式展开<br/>K(192) & V(256) × 64H"]
        P2 --> P3["稀疏 Gather Top-2048<br/>计算 Q·Kᵀ 与 softmax·V"]
    end
    subgraph DEC["Decode 阶段（访存密集）"]
        D1["MLA KV Cache<br/>[S, 576]"] --> D2["权重吸收（Absorption）<br/>W_UK 并入 Q · W_UV 并入 O"]
        D2 --> D3["直读 Top-2048 latent<br/>免展开 K/V · 极低 HBM 带宽"]
    end
```

| 阶段 / 指标 | Prefill | Decode |
|-------------|---------|--------|
| **瓶颈类型** | Compute-bound（矩阵乘算力） | Memory-bandwidth-bound（KV 访存） |
| **KV 处理方式** | `kv_b_proj` 显式展开为完整多头 `K/V` | **权重吸收**：直接对 `576` 维 latent 做稀疏点积 |
| **Attention 复杂度** | 仅 Full 层全量打分；Core Attn 限 `≤ 2048` keys | 每 step 仅 Gather `≤ 2048` 个 compressed KV |
| **单 Token 全局 KV（BF16）** | `78 × 576 × 2 B ≈ 87.75 KiB` | FP8 量化下减半至 `≈ 43.88 KiB` |
| **Indexer Cache（仅 21 Full 层）** | `21 × 128 × 2 B ≈ 5.25 KiB`（BF16） | FP8 量化下约 `2.63 KiB` |

> **1M 上下文单并发估算（FP8 KV + FP8 Indexer）**：`(43.88 + 2.63) KiB × 1,048,576 ≈ 46.5 GiB`；对比传统 MHA/GQA 降幅超过一个数量级。

## 横向对比

### 1. GLM-5.3 vs GLM-5.3-Flash

| 维度 | **GLM-5.3** | **GLM-5.3-Flash** |
|------|-------------|-------------------|
| 架构类 | `GlmMoeDsaForCausalLM` | `Glm5NextForConditionalGeneration` |
| 总参 / 激活 | ~753B / ~40B | ~320B / ~18B |
| 注意力栈 | MLA + DSA + IndexShare | 线性注意力（KDA）+ 稀疏/MLA 混合 |
| 残差连接 | 标准单流残差（Pre-RMSNorm） | **mHC**（流形约束超连接） |
| 模态 / 定位 | 旗舰文本 · 长程编程 / 安全 / Agent | 高效多模态 · 低成本长上下文 |

### 2. GLM-5.3 vs DeepSeek-V4.1-Flash vs MiniMax-M3

| 维度 | **GLM-5.3** | [[DeepSeek-V4.1-Flash]] | [[MiniMax-M3]] |
|------|-------------|-------------------------|----------------|
| 总参 / 激活 | ~753B / ~40B | ~510GB 权重（FP8/FP4） | ~109B / ~6B |
| 层数 / hidden | `78` 层 / `6144` | `40` 层 / `5120` | `60` 层 / `6144` |
| 注意力底座 | **MLA** (`64H`, `kv_lora=512`) | **CSA2** (`64H`, `latent=512`, `m=2/1`) | **MSA**（GQA `64H/4KV`） |
| 稀疏选择 | **Lightning Indexer** (`top-2048` token) | Lightning Indexer (`top-512` + `128` SWA) | Block Index (`top-16` × `128` block) |
| 跨层复用 | **IndexShare**（复用 `topk_idx`，KV 独立） | Full/Reindex/Reuse（复用 `topk` **与** KV） | 逐层独立（前 3 层 dense） |
| MoE 专家 | `256` routed (`top-8`) + `1` shared | `384` routed (`top-6`) + `1` shared | `128` routed (`top-4`) + `1` shared |
| 残差结构 | 标准残差 | **mHC**（4 流 Sinkhorn 双随机） | 标准残差 |

## 推理部署与工程要点

| 关注点 | 说明与建议 |
|--------|------------|
| **vLLM / SGLang 适配** | 使用 `glm_moe_dsa` 注册路径；需支持 `indexer_types` 条件加载与 fused indexer kernel |
| **权重加载坑** | 切勿假设 78 层都有 `indexer.*` 参数；仅 21 个 `full` 层需要分配权重与 Indexer Cache |
| **TP vs DP/EP 策略** | MLA 的 latent KV 不按 `num_kv_heads` 切分，纯高 TP 会复制 KV；长上下文推荐 **DP×TP + EP** |
| **MTP 投机解码** | 开启 NextN 草稿头可显著改善 128K 长思考/代码输出场景的 TPOT |
| **思考模式约束** | GLM-5.3 **不支持关闭 Thinking**，仅可通过 `low` / `high` / `max` 控制思考预算 |

## FAQ

### Q1：当前模型的 MLA 计算过程、输入和输出是怎样的？

> 记 `B` 为 batch、`S` 为当前输入长度（Prefill 为 prompt 长度，Decode 为 `1`）、`L = L_past + S` 为总序列长度、`K_sel = min(L, 2048)` 为 DSA 选中的稀疏 KV 数。

#### 1. 输入与输出总览

| 类别 | 张量名称 | 形状（Prefill / Decode） | 说明 |
|------|----------|--------------------------|------|
| **输入** | `x = RMSNorm(h_in)` | `[B, S, 6144]` / `[B, 1, 6144]` | 经 Input RMSNorm 归一化后的隐状态 |
| **输入** | `MLA KV Cache`（历史） | `[B, L_past, 576]` | 历史 token 的 `[c_KV (512), k_rope (64)]` |
| **输入** | `topk_idx`（来自 DSA） | `[B, S, K_sel]` / `[B, 1, K_sel]` | Full 层自算，Shared 层复用前序结果 |
| **输出** | `y`（注意力输出） | `[B, S, 6144]` / `[B, 1, 6144]` | 随后与残差 `h_in` 相加进入 Post-Attn RMSNorm |
| **输出** | `new_kv`（增量缓存） | `[B, S, 576]` / `[B, 1, 576]` | 追加写入本层独立的 MLA KV Cache |

#### 2. 计算流图（Prefill 展开 vs Decode 权重吸收）

```mermaid
flowchart TD
    X["输入 x [B, S, 6144]"] --> QA["q_a_proj (6144→2048)<br/>+ RMSNorm + q_b_proj (2048→16384)"]
    QA --> QSPLIT["q_nope [B, S, 64, 192]<br/>q_rope [B, S, 64, 64] (+RoPE)"]

    X --> KVA["kv_a_proj_with_mqa (6144→576)"]
    KVA --> KVSPLIT["c_KV [B, S, 512] (+RMSNorm)<br/>k_rope [B, S, 64] (+RoPE)"]
    KVSPLIT --> CACHE["追加写入 MLA KV Cache<br/>总长 [B, L, 576]"]

    IDX["DSA topk_idx [B, S, K_sel]"] -.-> PRE
    IDX -.-> DEC

    subgraph PRE["路径 A：Prefill（显式展开 K/V）"]
        P1["kv_b_proj: c_KV → k_nope(192) & v(256) × 64H"]
        P2["按 topk_idx Gather K_sel / V_sel"]
        P3["attn = softmax(Q·K_selᵀ / √256) · V_sel<br/>→ [B, S, 64, 256]"]
        P1 --> P2 --> P3
    end

    subgraph DEC["路径 B：Decode（权重吸收，免展开 KV）"]
        D1["q_abs = q_nope · W_UK [B, 1, 64, 512]"]
        D2["scores = (q_abs·c_KV_selᵀ + q_rope·k_rope_selᵀ) / √256"]
        D3["O_latent = softmax(scores) · c_KV_sel [B, 1, 64, 512]"]
        D4["O_v = O_latent · W_UVᵀ [B, 1, 64, 256]"]
        D1 --> D2 --> D3 --> D4
    end

    QSPLIT --> PRE
    QSPLIT --> DEC
    CACHE --> PRE
    CACHE --> DEC

    PRE --> OP["Flatten [B, S, 16384] → o_proj (16384→6144)"]
    DEC --> OP
    OP --> OUT["输出 y [B, S, 6144]"]
```

#### 3. 分步计算与张量维度明细

| 步骤 | 算子 / 公式 | 权重形状 | 输出张量形状 | 关键说明 |
|------|-------------|----------|--------------|----------|
| **Step 1a** | `c_Q = RMSNorm(x · W_QA)` | `[6144, 2048]` | `[B, S, 2048]` | Q 低秩压缩，降低 `q_b_proj` 参数与激活 |
| **Step 1b** | `q_nope, q_rope = split(c_Q · W_QB)` | `[2048, 16384]` | `[B, S, 64, 192]` + `[B, S, 64, 64]` | `16384 = 64 × (192 + 64)`；仅对 `q_rope` 施加 RoPE |
| **Step 2** | `c_KV, k_rope = split(x · W_KVA)` | `[6144, 576]` | `[B, S, 512]` + `[B, S, 64]` | `c_KV` 经 RMSNorm、`k_rope` 经 RoPE 后**直接写入 Cache** |
| **Step 3A** *(Prefill)* | `k_nope, v = split(c_KV · W_KVB)` → Gather → SDPA | `[512, 28672]` | `[B, S, 64, 256]` | `28672 = 64 × (192 + 256)`；`k_rope` 广播至 64 头拼接，仅对 `K_sel` 个位置算 `÷√256` |
| **Step 3B** *(Decode)* | `q_abs = q_nope · W_UK` → 点积 `KV_sel` → `· W_UVᵀ` | `W_UK [64, 192, 512]`<br/>`W_UV [64, 256, 512]` | `[B, 1, 64, 256]` | 权重吸收利用矩阵结合律，**无需物化展开** `64 × 448` 的历史 KV，访存压缩 **49.8×** |
| **Step 4** | `y = reshape(O, [B, S, 16384]) · W_O` | `[16384, 6144]` | `[B, S, 6144]` | 回到残差流维度，输出后与 `h_in` 相加 |

### Q2：Full 层和 Shared 层的输入与输出有什么区别？

> `Full` 层与 `Shared` 层的**核心差异仅在 Indexer 支路与 `topk_idx` 的生产/消费角色**；两者的主干隐状态 `h` 和 `MLA KV Cache` 均完全独立且同形。

#### 1. Full 层 vs Shared 层输入输出对照表

| 通道 / 资源 | **Full 层**（21 层：含 L0–L2 及每 4 层首层） | **Shared 层**（57 层：周期内后 3 层） |
|-------------|--------------------------------------------|----------------------------------------|
| **主干隐状态 `h`** | 输入：`h_in [B, S, 6144]`<br/>输出：`h_out [B, S, 6144]` | 输入：`h_in [B, S, 6144]`<br/>输出：`h_out [B, S, 6144]` |
| **MLA KV Cache[l]** | 输入：历史 `KV_cache[l] [B, L_past, 576]`<br/>输出：追加 `new_kv[l] [B, S, 576]` | 输入：历史 `KV_cache[l] [B, L_past, 576]`<br/>输出：追加 `new_kv[l] [B, S, 576]`（**独立**） |
| **Indexer Cache[l]** | 输入：历史 `idx_k_cache[l] [B, L_past, 128]`<br/>输出：追加 `new_idx_k[l] [B, S, 128]` | **无**（不读、不写、不分配显存） |
| **稀疏索引 `topk_idx`** | 输入：**不需要**<br/>输出：**新计算并产出** `topk_idx [B, S, K_sel]` | 输入：**必须传入**前序 Full 层的 `topk_idx [B, S, K_sel]`<br/>输出：**原样透传**（不修改） |
| **Indexer 权重** | 持有 `q_I / k_I / weights_proj` | **无权重**（safetensors 中缺失属正常） |

#### 2. 跨层输入输出流图（以 `L6 Full → L9 Shared → L10 Full` 为例）

```mermaid
flowchart LR
    subgraph L6["L6 · Full（生产者）"]
        A6["读/写 MLA KV[6] [B,L,576]"]
        B6["读/写 Indexer Cache[6] [B,L,128]<br/>→ 产出 topk_idx [B,S,K_sel]"]
    end
    subgraph L7["L7 · Shared（消费者）"]
        A7["读/写 MLA KV[7] [B,L,576]"]
        B7["跳过 Indexer · 消费 topk_idx"]
    end
    subgraph L8["L8 · Shared（消费者）"]
        A8["读/写 MLA KV[8] [B,L,576]"]
        B8["跳过 Indexer · 消费 topk_idx"]
    end
    subgraph L9["L9 · Shared（消费者）"]
        A9["读/写 MLA KV[9] [B,L,576]"]
        B9["跳过 Indexer · 消费 topk_idx"]
    end
    subgraph L10["L10 · Full（新周期）"]
        A10["读/写 MLA KV[10] [B,L,576]"]
        B10["读/写 Indexer Cache[10] [B,L,128]<br/>→ 刷新 topk_idx"]
    end

    L6 -->|"h [B,S,6144]"| L7 -->|"h [B,S,6144]"| L8 -->|"h [B,S,6144]"| L9 -->|"h [B,S,6144]"| L10
    B6 -.->|"topk_idx [B,S,K_sel]"| B7 -.->|"透传"| B8 -.->|"透传"| B9
```

#### 3. Forward 接口签名对比

```python
# Full 层（21 层）：自算索引并输出新的 topk_idx
def full_layer_forward(
    h_in,            # [B, S, 6144]
    mla_kv_cache,    # [B, L_past, 576]   (本层独立读写)
    indexer_cache,   # [B, L_past, 128]   (仅 Full 层读写)
) -> tuple[Tensor, Tensor]:
    # return: (h_out [B, S, 6144], topk_idx [B, S, K_sel])
    ...

# Shared 层（57 层）：必须消费前序 topk_idx，无 indexer_cache
def shared_layer_forward(
    h_in,            # [B, S, 6144]
    mla_kv_cache,    # [B, L_past, 576]   (本层独立读写)
    topk_idx,        # [B, S, K_sel]      (来自前序 Full 层，只读透传)
) -> Tensor:
    # return: h_out [B, S, 6144]
    ...
```

## Related

- [[Papers-Models-GLM-MOC]] — GLM 系列模型索引
- [[DeepSeek-V4.1-Flash]] — 同样基于 MLA/Lightning Indexer，对比 `Full/Reindex/Reuse` 与 `IndexShare`
- [[DeepSeek-V4]] — mHC + 压缩稀疏注意力（CSA/HCA）路线对比
- [[DeepSeekV2]] — MLA + DeepSeekMoE 奠基之作
- [[MiniMax-M3]] — 块级稀疏注意力（MSA）与 1M 上下文对比
