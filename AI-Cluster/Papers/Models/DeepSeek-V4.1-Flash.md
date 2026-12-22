---
tags: [type/source-analysis, domain/models/moe, domain/attention, domain/inference/kv-cache, entity/deepseek]
source: 内部模型结构分享转录（2026-12-17）+ 模型 config.json / 推理源码
created: 2026-12-17
rating: ⭐⭐⭐⭐⭐
---

# DeepSeek-V4.1-Flash：mHC + CSA2 + DeepSeekMoE 的"极致省 KV"架构

> 无公开论文。本笔记依据 **2026-12-17 内部模型结构分享（48 min 转录）**、模型结构图（[[DeepSeek-V4.1-Flash-模型结构.svg]]）与 `vllm/models/deepseek_v41/` 源码校准。口述与结构图冲突处以结构图/源码为准，存疑项见文末。

![[DeepSeek-V4.1-Flash-模型结构.svg]]

## 元信息

| 项目 | 内容 |
|------|------|
| 模型 | DeepSeek-V4.1-Flash（权重版本 `-1017` / `-1214`，1214 新增 `chat_template.jinja` 并支持并行工具调用） |
| 上下文 | `1,048,576`（YaRN factor 16，`compress_rope_theta = 160000`） |
| 权重体积 | `510.29 GB`（48 分片，FP8+FP4 混合） |
| 推理基线 | `vllm/vllm-openai:v0.33.0`，4×H200 TP4 Colocated，DSpark 5-token 投机，Engram CPU offload |
| 前代 | [[DeepSeek-V4]]（CSA m=4 + HCA 128:1，Pro 1.6T/49B，Flash 284B/13B） |

## 关键数字

| 维度 | 取值 |
|------|------|
| hidden | `5120` |
| 层数 | `40` = 20 层 causal encoder（L0–L19）+ 20 层 decoder（L20–L39） |
| Attention 头 | `64` 头 × `512` 维；Q 低秩 `5120 → 1280 (wq_a) → 32768 = 64×512 (wq_b)` |
| KV latent | `512` 维（其中 `64` 维加 RoPE），`num_kv_heads = 1`（MLA 式，TP 内复制不可切） |
| Indexer | `32` 头 × `128` 维；top-k = `512` |
| 关键 key 数 | 每 query `512`（选出）+ `128`（SWA 窗口）= **`640`**，不随上下文增长 |
| MoE | `384` routed（top-6）+ `1` shared；专家中间维 `2304`；SwiGLU，`SiLU` 限幅 `10` |
| mHC | `4` 条残差流；系数 `A[S,1,4] / B[S,4,4] / C[S,4,1]`（24 = 4+16+4） |
| 全局 KV / token | ≈ `890 B`（V4-Flash 的 1/4，V1 的 1/437） |

## 层堆叠：Full / Reindex / Reuse 三态

```mermaid
graph LR
  L0["L0 SWA"] --> L1["L1 SWA"]
  L1 --> E["L2–L19 encoder (18层)<br/>CSA2 m=2<br/>3 组 × (Full + 5×Reuse)"]
  E --> D["L20–L39 decoder (20层)<br/>CSA2 m=1<br/>Full + 3×Reuse / Reindex + 3×Reuse"]
```

| 段 | 层 | 压缩率 m | 模式 | 作用 |
|----|----|---------|------|------|
| SWA 层 | L0–L1 | — | 纯 SWA | 只对最近 128 token 做注意力，先建立局部语法/语义 |
| encoder | L2–L19 | 2（2 压 1） | L2/L8/L14 = **Full**，其余 Reuse | **4 个全局 KV 源层**中的前 3 个 |
| decoder | L20–L39 | 1（不压） | L20 = **Full**；L24/28/32/36 = **Reindex**；其余 Reuse | 全局 KV 全部复用 L20 的 H₂₀ 投影，只重新算索引 |

| 模式 | 算 main KV | 算 indexer 打分 | top-512 |
|------|-----------|----------------|---------|
| **Full** (F) | ✅ 本层自算 | ✅ 扫全部因果可见位置 | 重新选 |
| **Reindex** (R) | ❌ 复用前序源层 | ✅ 只在候选池 16384 内扫描 | 重新选 |
| **Reuse** (r) | ❌ | ❌ | 直接复用前序层结果 |

> KV 源层 = `[2, 8, 14, 20]`；indexer 源层 = `[2, 8, 14, 20, 24, 28, 32, 36]`（即所有 Full + Reindex 层）。

## 单层数据流（以 L24 Reindex 层为例）

```mermaid
flowchart TD
  X["X_l [S,4,5120] 4 条残差流"] --> H["H(X): 预测 A/B/C<br/>A[S,1,4] B[S,4,4] C[S,4,1]"]
  X --> XH["x̂ = A·X_l [S,5120]"]
  XH --> PROJ["融合投影 wq_a+wkv<br/>5120×1792"]
  PROJ --> Q["Q: 1280→64×512 + RoPE(64维)"]
  PROJ --> KV["main KV: 512, 4 源层共享"]
  XH --> IDX["Indexer Q/K<br/>32头×128维"]
  KV --> IDX
  IDX --> TOP["打分 → Top-512"]
  KW["SWA KV: 每层自算<br/>最近 128 token, FP8"] --> CAT["拼 512+128 = 640 keys"]
  TOP --> CAT
  CAT --> ATT["core attention<br/>softmax(qkᵀ/√512)v"]
  Q --> ATT
  ATT --> OUT["分组输出投影<br/>8×(4096→1024) → 8192→5120"]
  OUT --> MHC1["mHC 出口: X' = B·X_l + C·F_attn"]
  MHC1 --> XH2["x̂' = A'·X' → RMSNorm"]
  XH2 --> MOE["MoE 384选6 + 1共享<br/>(SwiGLU 2304, clamp 10)"]
  MOE --> MHC2["mHC 出口: X_next = B'·X' + C'·F_moe"]
  MHC2 --> NXT["→ 下一层 [S,4,5120]"]
```

## 组件详解

### 1. mHC（Manifold-Constrained Hyper-Connections）

- **4 条残差流**，每层两个 mHC block：一个包住 attention，一个包住 MoE（残差流 → 单流 5120 进算子 → 摊回 4 流）。
- **逐 token 动态系数**由当前输入预测：`H(X): [S,4,5120] → [S,24]`，拆成 `A[1,4]`（input mixing）、`B[4,4]`（residual mixing）、`C[4,1]`（output mixing）。
- 约束：`A = softmax`（和 = 1，信号不放大不缩小）、`C = sigmoid`（不归一化，可跨车道摊信息）、**`B` 经 20 次 Sinkhorn 迭代投影为双随机矩阵**（行和 = 列和 = 1）→ 深层梯度稳定，不会爆炸/消失。
- 与 V4.0 差异：V4.0 里 `A/B/C` 是输入相关分量 + 静态偏置；V4.1 中 `A_{l−1}` **错开一个 block 使用**（上一层预测、本层使用），便于 kernel 融合与调度。

### 2. CSA2（Compressed Sparse Attention v2）

```
输入 x̂ [S,5120]
  ├─ 一次融合 GEMM: wq_a + wkv = 5120×1792 → 切出 Q(1280) / KV(512)
  ├─ Q: RMSNorm → wq_b(1280×32768) → 64头×512 → RoPE(只转后 64 维)
  ├─ main KV: 512 维 → compress(m: 2 或 1) + RMSNorm + RoPE + 量化 → 写 cache
  ├─ SWA KV: 每层自算 512 维 latent, RoPE + FP8 分页写入, 环形保留最近 128
  └─ Indexer: q_I = x̂·W_IQ (5120→4096=32×128), k_I = latent·W_IK (512→128)
        I(t,s) = Σ_h w_{t,h}·(q_I·k_I) → top-k
```

| 机制 | 说明 |
|------|------|
| **Lightning Indexer** | 32 头 × 128 维，`I(t,s) = Σ_h w_{t,h}·(q_I·k_I)`；indexer 的 `k_I` 由 main KV latent 投影而来（不是输入 x），随 KV 缓存 |
| **分块候选池** | decoder 首个 Full 层（L20）建立：8 个位置一块 → 取块内 max 分 → 选 2048 块 = **16384 候选位置**；后续 Reindex 层只在这个池里选 top-512 → **深层索引成本与上下文长度解耦** |
| **SWA 窗口** | 每层都自算（输入 `x̂` 逐层不同，不能共享）；窗口外的 key 直接不存在（不是置 −inf） |
| **core attention** | 每 query 只算 640 个 key（512 选出 + 128 窗口），不随上下文增长 |
| **分组输出投影** | 64 头 / 8 组 × 8 头：每组 `4096 → 1024`（8 组共 8192）再 `8192 → 5120`，比直接 `32768 → 5120` 省约一半 FLOPs（4.0 已有） |

### 3. DeepSeekMoE

| 项 | V4.1-Flash 配置 |
|----|----------------|
| Router | `5120 × 384` logits → `s = √softplus(logit)`（非负且比 sigmoid 平滑，避免 softmax 强行归一化） |
| 选择 | `noaux_tc` 选 top-6：用 `s + e_score_correction_bias` 选专家（**图像 / 文本各一套 bias**），无 aux loss |
| 权重 | 用**原始** `s` 归一化后 × 1.5（bias 只决定"选谁"，不改权重语义） |
| 专家 | 384 routed + 1 shared；中间维 2304；`h = min(SiLU(gate), 10) ⊙ up`，`swiglu_limit = 10` 限幅 |
| 继承 | [[DeepSeek-V4]] 的 aux-loss-free 负载均衡路线；相比"前几年常用 ReLU"增加了门控/双流表达能力 |

权重分布（`510.29 GB` 全模型）：

| 部分 | 体积 | 占比 |
|------|------|------|
| MoE 路由专家 | `295.84 GB` | 58% |
| Engram N-gram 表（L1 / L14，384M+384M 行 × 256 dim） | `202.76 GB` | 39.7% |
| 非路由权重（Attn + shared + Embedding + LM Head + mHC） | `11.69 GB` | 2.3% |

## 精度与 Cache 形态

| 对象 | 格式 | 备注 |
|------|------|------|
| Attn / Router 权重 | FP8，block 32×32，ue8m0 scale | 每 32×32 块一个 E8M0 指数，无 per-tensor scale |
| 专家权重 | **FP4**（`expert_dtype = fp4`） | 13.6 B 参数只占 6.8 GB — decode 带宽大头 |
| 激活 | bf16 + dynamic per-token scale | 超长尾靠 clamp 10 兜住 |
| main KV cache | **FP4**（MXFP4 E2M1，每 16 通道一个 E4M3 scale） | RoPE 后再量化；幅值 ≤ 10 省掉二级全局 scale |
| SWA KV cache | FP8（1 B/元素） | 只 128 token，占存储极小，不冒险降精度 |
| Engram 表 | FP8（1/32 UE8M0） | 稀疏查表，不参与每 token 稠密计算，可 host 预取/CPU offload |

> 计算时均反量化回 bf16；FP4 原生优势面向 B 系列（Blackwell），H200 上是反量化开销。

## 演进线：从"省存储"到"省计算"

```mermaid
timeline
  title DeepSeek 注意力/KV 演进
  V3.0 : MLA 压缩 KV (hidden 7168 → 512) : 解决 KV 存储
  V3.1 : 后训练优化
  V3.2 : 引入 Lightning Indexer 打分 : 从"全部 KV 都算" → top-k 稀疏 : 解决 KV 计算
  V4.0 : CSA(4压1) + HCA(128压1) + mHC : 跨 token 压缩 KV
  V4.1 : Full/Reindex/Reuse 分层复用 + 只留 4 个 KV 源层 : KV 全局 890 B/token
```

## 训练 vs 推理：开源边界

| 维度 | 状态 |
|------|------|
| 架构 / 权重 | 开源（权重可直接下载；结构从 config + 源码可读） |
| 训练方案 | 仅部分公开；trick、数据配比、稳定性处理未公开 |
| 复现难度 | 结构可复现，但训练策略（loss spike、通信故障、超参）是核心机密 + 算力门槛（20 万亿级） |
| 现实定位 | 多数团队只能在推理侧优化（本 wiki 的 TP/EP、kernel 融合、显存规划均属此类） |

## 推理部署要点（4×H200 TP4 Colocated 实测）

| 指标 | 值 |
|------|-----|
| 配置 | `vllm 0.33.0` + Rust Frontend + TP4 + DSpark 5-token + Engram CPU offload |
| AgentX c64 Output | `1,900.36 tok/s`（475.09 tok/s/GPU） |
| Active Total/GPU | `61,200 tok/s`（InferenceX 峰值 93.75%） |
| P90 TTFT / TPOT | `2.93 s` / `31.82 ms` |
| DSpark 接受长度 | `3.39`（accepted/drafted 47.8%） |

| 结论 | 依据 |
|------|------|
| MLA 的 KV 无法沿 TP 切分（`num_kv_heads = 1`） | 纯 TP=8 会 8 份复制 KV，应走 **DP×TP 或 EP=8** 提升总缓存容量 |
| FlashMLA FP8 稀疏 Decode 内核要求 64 query 头 | TP=4 时每卡 16 有效头（75% padding 浪费），TP=8 更差 |
| Engram 表可跨 DP 切分（8 卡每卡 `23.6 GiB`） | 8×H200 可直接常驻 HBM（4,800 GB/s vs PCIe 64 GB/s） |
| 专家权重 FP4 占 GPU 权重 96.2% | `EP=8` 时每卡 48 个完整专家（中间维 2304 对齐 WGMMA tile） |

## 存疑 / 待核对

| 项 | 冲突点 | 处理 |
|----|--------|------|
| 总层数 | 口述"整体 20 层，前 20 层 decoder"明显口误 | 采信结构图 `40 层 = 20 encoder + 20 decoder` |
| encoder/decoder 命名 | 本模型称 L0–L19 为 causal encoder（做 2:1 压缩）、L20–L39 为 decoder（不压缩） | 与 V4 的 CSA/HCA 分段不是同一套命名 |
| mHC 的 B/C 生成时机 | 口述"入口算 A/B/C，出口用 B/C"与结构图 `A_{l-1}` 错开使用 | 结构图更精确，待源码确认 |
| 专家激活 | 口述"没有用 ReLU，用了 C 级路/双流"含糊 | 结构图明确 `h = min(SiLU(gate),10) ⊙ up` |
| 候选池规模 | 口述"2048 块 / 16384 key"与"8 个 KV 一块"自相矛盾（实为 8 个位置一块） | 采信 `2048 块 × 8 位置 = 16384 候选` |

## Related

- [[DeepSeek-V4]] — 前代：CSA + HCA 混合注意力、mHC、Muon、1M 上下文
- [[DeepSeekV2]] — MLA + DeepSeekMoE 奠基
- [[DeepSeek-R1]] — GRPO + RLVR
- [[Papers-Models-DeepSeek-MOC]] — DeepSeek 系列论文索引
- [[Papers-Models-MiniMax-MOC]] — 同期对比见 [[MiniMax-M3]]

## FAQ

### Q1. 按张量形状推导，单层前向怎么走？

| 阶段 | 张量形状 | 核心动作 |
|------|---------|---------|
| 层输入 | `[S, 4, 5120]` | 4 条残差流 |
| mHC 入口 | `[S, 4, 5120] → [S, 5120]` | `H(X_l)→[S,24]` 拆 `A[S,1,4]`(softmax) / `B[S,4,4]`(Sinkhorn 20) / `C[S,4,1]`(sigmoid)；`x̂ = A @ X_l` |
| Q / KV 融合投影 | `[S, 5120] → [S, 1280] + [S, 512]` | `wq_a + wkv` 一次 GEMM (`5120×1792`) |
| Q 展开 | `[S, 1280] → [S, 64, 512]` | `RMSNorm → wq_b → RoPE(后 64 维)` |
| Indexer 打分 | `Q_I[S,32,128] × K_I[S_kv,128]` | 选 `Top-512`（Reindex 层仅扫 16384 候选池） |
| Core Attention | `Q[S,64,512] × KV[S,640,512] → [S,64,512]` | `512`（稀疏）+ `128`（SWA）= 固定 `640` key |
| 分组输出投影 | `[S, 64, 512] → [S, 8192] → [S, 5120]` | 8 组 × (`4096 → 1024`) 再汇到 `5120` |
| mHC 出口 1 | `[S, 5120] → [S, 4, 5120]` | `X' = B @ X_l + C ⊗ F_attn` |
| DeepSeekMoE | `[S, 5120] → [S, 2304] → [S, 5120]` | `384 选 6 + 1 shared`，`SwiGLU` 限幅 `10` |
| mHC 出口 2 | `[S, 5120] → [S, 4, 5120]` | `X_{l+1} = B' @ X' + C' ⊗ F_moe` |

### Q2. Full / Reindex / Reuse 三种层的输入输出有何区别？

| 层类型 | 额外输入（来自前序层） | 本层新算 | 额外输出（传给后续层） |
|--------|----------------------|---------|----------------------|
| **Full**（L2/8/14/20） | 无 | `Q` + `main KV` + `SWA KV` + 全量 Indexer | `main KV` cache + `Top-512` 索引（L20 另产出 16384 池） |
| **Reindex**（L24/28/32/36） | `main KV`（L20）+ 16384 候选池 | `Q` + `SWA KV` + 池内 Indexer | 新的 `Top-512` 索引 |
| **Reuse**（其余 CSA2 层） | `main KV` + `Top-512` 索引 | `Q` + `SWA KV` | 无 |

### Q3. SWA 具体怎么计算？为什么不能跨层共享？

```text
x̂ [S, 5120] → kv_swa [S, 512] → RoPE(后 64 维) → FP8 环形 buffer (仅保留最近 128 token)
```

- **纯 SWA 层（L0–L1）**：`Q [S, 64, 512]` 直接对最近 `128` 个 `SWA KV` 做注意力（窗口外 key 直接不存在）。
- **CSA2 层（L2–L39）**：把 `128` 个 `SWA KV` 与 Indexer 选出的 `512` 个 `main KV` 拼成 `[S, 640, 512]` 再做一次注意力。
- **每层自算 + FP8**：每层 `x̂` 不同，无法跨层共享；仅存 128 token（每层约 64 KB），保留 FP8 保证局部精度。

### Q4. 第 1 / 2 / 3 / 24 / 25 层（0-base）分别是什么角色？

| 层号 | 所属段 | 模式 | `m` | 额外输入 | 额外输出 |
|------|--------|------|-----|---------|---------|
| **L1** | SWA 层 | 纯 SWA（挂载 Engram） | — | 无 | 无（仅看 128 key） |
| **L2** | Encoder | **Full** | `2` | 无 | `main KV_2` + `idx_2` |
| **L3** | Encoder | **Reuse** | `2` | `main KV_2` + `idx_2` | 无 |
| **L24** | Decoder | **Reindex** | `1` | `main KV_20` + 16384 池 | `idx_24` |
| **L25** | Decoder | **Reuse** | `1` | `main KV_20` + `idx_24` | 无 |

### Q5. CSA 到 CSA2 演进了什么？

```mermaid
flowchart LR
    V30["V3.0: MLA<br/>KV 7168→512"] --> V32["V3.2: Indexer<br/>Top-k 稀疏"]
    V32 --> V40["V4.0: CSA<br/>CSA(m=4)+HCA(128:1)+SWA"]
    V40 --> V41["V4.1: CSA2<br/>去 HCA，改 Full/Reindex/Reuse<br/>全局 KV ≈ 890 B/token"]
```

| 维度 | CSA（V4） | CSA2（V4.1-Flash） |
|------|----------|-------------------|
| 分支结构 | 每层 `CSA + HCA + SWA` 三分支 | 取消独立 HCA，改 `L0–1` SWA + `L2–19` Encoder(`m=2`) + `L20–39` Decoder(`m=1`) |
| KV 共享 | 每层独立算 KV | 仅 `L2/8/14/20` 四个 KV 源层，其余复用 |
| 索引开销 | 每层全量打分 | Reindex 层只扫 `16384` 候选池，与上下文长度解耦 |
| KV 精度 | 常规量化 | `main KV` 为 FP4（MXFP4）；`SWA KV` 为 FP8 |

### Q6. 从 vLLM / SGLang 角度，应重点关注哪些参数？

| 优先级 | 参数 / 配置项（vLLM / SGLang） | 架构理由 |
|--------|------------------------------|---------|
| **P0** | **EP / DP 并行**（`--enable-expert-parallel` / `--ep-size` + `--data-parallel-size`，压小 TP） | MLA KV 不可切 TP（`num_kv_heads = 1`），纯 TP=8 会 8 份复制 KV；FlashMLA 稀疏 Decode 内核按 64 query 头对齐，TP=4 已有 75% padding 浪费；路由专家占 GPU 权重 96.2%（FP4 `295.84 GB`），EP 切分最省访存（DeepInfer Prefill `EP2–8`、Decode `EP64–128`） |
| **P0** | **Engram 表放置 / 切分**（`ENP` / CPU offload 开关） | Engram 表占 `202.76 GB`（39.7%）；8×H200 下跨 DP 切分每卡仅 `23.6 GiB`，优先常驻 HBM（4,800 GB/s）而非 PCIe offload（64 GB/s） |
| **P0** | **EPLB / 专家负载均衡**（热专家副本、重排窗口） | `384 选 6` 在高并发长尾请求下易现热点，需靠统计窗口重排拉平 EP 负载 |
| **P1** | **E/P/D 分离部署**（Prefill / Decode / VE 拆池） | Prefill 算力密集适合小 EP（2–8），Decode 访存密集适合大 EP（64–128），VE 可放便宜卡 |
| **P1** | **投机解码（DSpark / MTP）**（如 `--speculative-config` 5-token draft） | 4×H200 实测平均接受长度 `3.39`（47.8%），有效摊薄 MoE decode 权重访存 |
| **P1** | **异步调度 / CUDA Graph**（Zero-Overhead / Graph 捕获） | 消除 `schedule / post-process` 气泡，压低 FP4/FP8 反量化与稀疏索引小算子 launch 开销 |
| **P2** | **稀疏 MLA 内核 & Prefix Cache**（启用 FlashMLA；仅持久化 `main KV`） | 仅 4 个 KV 源层（`L2/8/14/20`），全局 KV 仅 `890 B/token`，持久前缀缓存收益极高；`SWA KV`（128 token）放本地 host 状态槽位即可 |
| **P2** | **量化与通信后端**（FP4 专家 / MXFP4 main KV + DeepEP / DeepGEMM） | Blackwell（SM100）可发挥原生 FP4 优势；H200 需关注反量化开销与通信算子融合 |


