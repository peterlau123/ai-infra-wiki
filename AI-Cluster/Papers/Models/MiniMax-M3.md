---
tags: [type/paper, domain/models, entity/minimax, domain/models/moe, domain/attention]
source: 本机权重 /data/models/MiniMax-M3-W8A8 (config.json) + arXiv 2606.13392
arxiv: 2606.13392
created: 2026-08-19
rating: ⭐⭐⭐⭐⭐
---

# MiniMax-M3：MSA 稀疏注意力驱动的原生多模态 MoE

> MiniMax, Jun 2026. 109B 总参 / 6B 激活, 1M 上下文, 原生多模态（文本+图像+视频）。核心创新：**MiniMax Sparse Attention (MSA)**——基于 GQA 的块级稀疏注意力，1M 上下文下 attention 计算量减少 28.4×，prefill 提速 14.2×、decode 提速 7.6×（H800）。

## 一句话核心

> MiniMax-M3 用**轻量 Index Branch 做块级 Top-k 稀疏选择 + Main Branch 精确稀疏注意力**替代全量注意力，在 109B MoE 规模上训练到与 GQA 全注意力相当的质量，同时把注意力计算从 O(N) 降到 O(k·Bk) 常数级，支撑 1M 上下文 + 原生多模态。

## 模型结构（本机 config.json 实测）

### 文本主干（text_config）

| 参数 | 值 | 说明 |
|---|---|---|
| 架构 | `MiniMaxM3SparseForCausalLM` | MSA 稀疏注意力 |
| 层数 | **60 层** | 前 3 层 dense + 57 层 MoE（`moe_layer_freq`） |
| hidden_size | **6144** | M2 系列的 2 倍 |
| intermediate_size | 3072 | |
| 注意力 | **MSA**：64 query heads / 4 KV heads / head_dim 128 | GQA 组大小 G=16 |
| RoPE | rotary_dim 64, partial_rotary_factor 0.5, theta 5e6 | 每头 64/128 旋转 |
| 归一化 | RMSNorm + **use_gemma_norm** + per_head QK Norm | |
| MoE | **128 路由专家 + 1 共享专家, top-4**, sigmoid scoring + routing bias | routed_scaling_factor 2.0 |
| 专家维度 | dense_intermediate_size 12288, shared_intermediate_size 3072 | |
| 激活 | **swigluoai**（SwiGLU + alpha 1.702 + limit 7.0） | |
| 上下文 | **1,048,576 (1M)** | |
| 词表 | 200,064 | |
| **MTP** | **7 个 MTP 模块**（Multi-Token Prediction）+ 1 层 nextn | 投机解码 |
| 激活函数细节 | swiglu_alpha 1.702, swiglu_limit 7.0 | 数值稳定化 |

### MSA 稀疏注意力配置（sparse_attention_config）

| 参数 | 值 | 说明 |
|---|---|---|
| use_sparse_attention | True | |
| **sparse_topk_blocks** | **16** | 每个 query 每 GQA 组选 16 个 KV block |
| **sparse_block_size** | **128** | 块大小 128 token |
| sparse_index_dim | 128 | Index Branch 投影维度 |
| sparse_num_index_heads | 4 | 每个 GQA 组 1 个 index query head，共享 1 个 index key head |
| sparse_score_type | max | 块内 max-pooling 打分 |
| sparse_local_block | 1 | 始终保留本地块 |
| sparse_attention_freq | 前 3 层 0，57 层 1 | 前 3 层 dense 全注意力 |

### 视觉部分（vision_config + compression_config）

- 多模态投影器（projector_hidden_size），支持图像 grid pinpoints 与视频
- **img_token_compression_config**：图像 token 压缩（多模态 token 缩减）
- multimodal_projector_bias

## MSA 机制详解（arXiv 2606.13392）

### 两分支架构

```
┌─────────────────────────────────────────────────────┐
│  Index Branch（轻量选择器）                          │
│  每个 GQA 组 1 个 index query head + 共享 index key  │
│  → 打分全部 KV block → max-pooling 聚合 → Top-16     │
│  只加 2 个投影矩阵（W_idx_q, W_idx_k）               │
└──────────────────────┬──────────────────────────────┘
                       │ 选出的 block 集合 I
                       ▼
┌─────────────────────────────────────────────────────┐
│  Main Branch（精确注意力）                           │
│  只在选中的 ≤16×128=2048 token 上做标准 softmax      │
│  每 query 注意力成本 O(N) → O(k·Bk) 常数             │
└─────────────────────────────────────────────────────┘
```

- **Index Branch**：`Q_idx = X·W_idx_q`（N×H_kv×d_idx），`K_idx = X·W_idx_k`（N×1×d_idx），块分数 = 块内 token 分数 max-pooling，选 Top-16 块（**本地块始终保留**）
- **Main Branch**：标准 scaled dot-product attention，限制在选中块的 token 上
- **训练**：KL 对齐损失（Index 分布匹配 Main 分布）+ Gradient Detach + Indexer Warmup + 强制本地块

### 论文关键数据（109B MoE, 3T token 训练）

| 指标 | 数值 |
|---|---|
| attention 计算量减少 | **28.4×** @ 1M 上下文 |
| Prefill 加速 | **14.2×**（H800） |
| Decode 加速 | **7.6×**（H800） |
| 质量 | 与 GQA Full-Attention 持平（MMLU/BBH/GPQA/代码/多模态全套基准） |
| 训练稳定性 | LM loss 曲线与 full attention 几乎不可区分 |

### GPU 协同设计

1. **Exp-free TopK kernel**：小 k 场景下跳过 softmax 直接选择
2. **KV-outer 稀疏注意力**：选中 KV block 收集对应 query 拼接填充 tensor-core MMA
3. **预调度 chunking + 两阶段 combine**：处理高度偏斜的 block 流行度，避免原子更新
4. **训练**：前向融合 LSE 计算（稀疏 KL loss 需要），反向持久化负载均衡

## 与 MiniMax-M2 系列对比（M2.5 本机实测）

| 维度 | **M2 / M2.5** | **M3** | 变化 |
|---|---|---|---|
| 总参数 | 230B (M2) | ~109B | 更小 |
| 激活参数 | 10B | 6B | 更小 |
| 层数 | 62 | **60** | -2 |
| hidden_size | 3072 | **6144** | **2×** |
| 注意力 | 全 GQA (48H/8KV, G=6) | **MSA 稀疏** (64H/4KV, G=16) | **核心架构变化** |
| KV 头数 | 8 | 4 | 减半 |
| MoE 专家 | 256, top-8 | **128, top-4** | 减半 |
| 共享专家 | 无 (shared_intermediate_size 0) | **1 个共享专家** | 新增 |
| 专家维度 | 1536 | 12288/3072 | 更宽 |
| 激活函数 | silu | **swigluoai** | 新增 |
| QK Norm | per_layer | **per_head** + gemma norm | 更精细 |
| MTP 模块 | 3 | **7** | 2.3× |
| 上下文 | 196,608 (192K) | **1,048,576 (1M)** | **5.3×** |
| 模态 | 文本 | **原生多模态**（图像/视频） | 新增 |
| 路由 | sigmoid + bias | sigmoid + bias + scaling 2.0 | |
| 设计取向 | 编码/Agent 场景（SWE-bench 69.4） | 超长上下文 + 多模态通用 | 定位升级 |

### 对比解读

1. **M3 用"更宽更浅"替代"更窄更深"**：hidden 翻倍、层数略减——宽模型对长上下文稀疏注意力更友好
2. **MSA 是最大变化**：M2 的全注意力在 192K 已经是瓶颈，M3 用稀疏注意力把成本降到常数，直接支持 1M
3. **MTP 从 3→7**：投机解码深度增加，配合 MSA 的 decode 加速，长上下文生成吞吐显著提升
4. **专家减少但更宽**：128 专家 top-4 vs 256 专家 top-8——路由决策更简单，但每个专家更大
5. **多模态原生**：M2 纯文本，M3 从预训练就带视觉，projector + token 压缩是新增模块

## 对本机 MetaX / vLLM 适配工作的启示

- ✅ **MSA 的 KV-outer 执行模式**与 FlashInfer 的 BSR 思路可类比：块级稀疏 + 收集-拼接填充 MMA，MetaX 上实现 MSA kernel 时可参考两者
- ✅ **MTP-7 投机解码**是 vLLM 适配的高价值点：M3 的 MTP 模块意味着 speculative decoding 收益大，vLLM 0.13.0 的 eagle/mtp proposer 路径可直接对应
- ✅ **swigluoai 激活**（alpha 1.702 + limit 7.0）是 M3 特有算子，vllm_metax 需要新增 kernel 支持
- ⚠️ **per_head QK Norm + gemma norm**：归一化方式与主流（per_layer）不同，精度对齐需注意
- ⚠️ **图像 token 压缩**：多模态路径的 token 压缩逻辑（img_token_compression_config）在 vLLM 适配中需要单独处理

## 相关链接

- 论文: https://arxiv.org/abs/2606.13392 (MiniMax Sparse Attention)
- 模型: https://huggingface.co/MiniMaxAI/MiniMax-M3
- Kernel: https://github.com/MiniMax-AI/MSA
- 本机权重: /data/models/MiniMax-M3-W8A8（87 分片 safetensors）
- [[FlashInfer-Paper\|FlashInfer 论文笔记]]（块级稀疏注意力参考）
- [[DeepSeek-V4\|DeepSeek-V4 笔记]]（百万上下文对比）
