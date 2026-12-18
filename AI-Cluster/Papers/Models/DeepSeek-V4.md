---
tags: [type/paper, domain/models, entity/deepseek, domain/models/moe, domain/attention]
source: Papers/Models/DeepSeek-V4.pdf
arxiv: 2606.19348
created: 2026-07-20
rating: ⭐⭐⭐⭐⭐
---

# DeepSeek-V4: Towards Highly Efficient Million-Token Context Intelligence

> DeepSeek-AI, Apr 2026. 1.6T/49B active (Pro) & 284B/13B active (Flash), 1M context.

## Core Thesis

突破 vanilla attention 的 O(n²) 计算瓶颈，通过**混合注意力架构 (CSA + HCA)** 实现高效百万 token 上下文支持，解锁 test-time scaling 的新前沿。

## Model Variants

| Model | Total Params | Active Params | Training Tokens |
|-------|-------------|---------------|-----------------|
| **DeepSeek-V4-Pro** | 1.6T | 49B | 33T |
| **DeepSeek-V4-Flash** | 284B | 13B | 32T |

两者均原生支持 **1M token 上下文**。

## Architecture Innovations

### 1. Hybrid Attention — 从 O(n²) 到 O(n) 的跨越（核心贡献）

> **问题**: 标准注意力是 O(n²) — token 数翻倍，计算量翻四倍。到 1M token 时单次前传的 FLOPs 高达万亿级别，完全不可行。

DeepSeek-V4 的思路不是"发明一种新的注意力"，而是**组合两种不同压缩策略的注意力**，让它们各自处理不同粒度的信息。

#### 整体架构

每一层注意力同时运行三个分支，输出加权合并：

```
                     ┌── CSA (压缩 + 稀疏) ──┐
Input ──→ Q/K/V ────┼── HCA (重度压缩 + 稠密) ──┼── Merge → Output
                     └── Sliding Window ──────┘
```

- **CSA**: 压缩后做稀疏注意力 → 负责"远程精确查找"
- **HCA**: 极度压缩后做稠密注意力 → 负责"远程全局概览"
- **Sliding Window**: 不做压缩，只看相邻 token → 负责"本地细节"

---

#### Compressed Sparse Attention (CSA) — 远程精确查找

**核心思想**: 先压缩再稀疏。类比为"先写摘要，再精读摘要中相关的章节"。

**三步流程**:

```
Step 1 - 压缩:  [K1, K2, K3, K4, K5, K6, ...]  → 用卷积压缩成一捆 "压缩KV"
                    ↓
Step 2 - 索引:   Lightning Indexer 从压缩KV中选出当前 query 最相关的 top-k
                    ↓
Step 3 - 稀疏:   只对选中的 top-k 位置做标准注意力
```

关键组件:

- **压缩 KV**: 用卷积沿序列维度下采样（类似图像中的 pooling），将相邻 token 信息合并为一个 compressed entry。每个 compressed entry 代表一段局部上下文的语义摘要。
- **Lightning Indexer**: 一个小型网络，以 query 和 compressed entries 计算亲和度分数，选出 top-k 个位置。这就是"稀疏性"的来源 — 只关注最重要的几个区域。
- **Shared Key-Value MQA**: 所有 head 共享同一组压缩 KV 的 key，但每个 head 有独立的 query（Multi-Query Attention 风格），减少 KV cache。
- **Grouped Output Projection**: 多个 head 输出分组投影，进一步降低参数量。

**效果**: 长序列下注意力从 O(n²) 降到约 O(n × k)，k ≪ n。

---

#### Heavily Compressed Attention (HCA) — 远程全局概览

**核心思想**: 极度压缩 KV，但保持稠密注意力（不选 top-k）。类比为"把整本书压缩成几页摘要，然后全部读完"。

与 CSA 的关键区别:

| | CSA | HCA |
|---|---|---|
| **压缩率** | 中等（4-8x） | 极高（32-64x+） |
| **注意力模式** | 稀疏（只选 top-k） | 稠密（全看） |
| **定位** | 精确查找关键信息 | 全局感知、覆盖遗漏 |
| **类比** | 精读相关章节 | 快读全书摘要 |

HCA 的压缩更激进，但因为压缩后序列极短（1M → 几K），即使做稠密注意力开销也很小。它的作用是为 CSA 可能漏掉的信息提供"安全网"。

---

#### 为什么"混合"是关键？

单独用 CSA 的问题：Lightning Indexer 可能选错，漏掉重要信息。
单独用 HCA 的问题：压缩损失细节精度。

两者互补：
- **CSA** 负责精确命中关键信息
- **HCA** 负责兜底全局覆盖
- **Sliding Window** 保证局部 token 精度不损失

三者加权合并，兼顾精度、覆盖、效率。

---

#### 效率数据（1M context 对比 V3.2）

| 指标 | V4-Pro | V4-Flash |
|------|--------|----------|
| 单 token 推理 FLOPs | V3.2 的 **27%** | V3.2 的 **10%** |
| KV cache 大小 | V3.2 的 **10%** | V3.2 的 **7%** |

注意：V4-Pro 激活参数 49B，V3.2 约 37B，**参数更多但计算更少** — 这才是架构创新的价值。

---

### 2. Manifold-Constrained Hyper-Connections (mHC) — 让深层网络信号不"失散"

> **问题**: Transformer 堆到 100+ 层时，残差连接中的信号会逐渐消散或爆炸（vanishing/exploding gradients），限制了模型深度。

#### 回顾残差连接

标准残差连接很简单：`output = layer(input) + input`。但 V4 要堆极深的层，这个简单加法不够稳定。

#### Hyper-Connections (HC) 的直觉

HC 的思路：**把残差流的"宽度"加宽**，让信号有更多通道传播。

```
标准残差:   input (d维) ─→ layer ─→ + ─→ output (d维)
                                         ↑
                                    input (直接跳连)

HC:         input (d维) ─→ 展开成 n_hc×d ─→ layer ─→ 压缩回 d维 ─→ output
                ↓                                              ↑
            也展开成 n_hc×d ──────────────────────────────────┘
```

n_hc 是一个很小的数（如 4），所以计算量增加不大，但信号有了更宽的"高速公路"。

但 HC 有个问题：**深层堆叠时数值不稳定** — 信号在多次变换中可能发散或消失。

#### mHC 的核心约束

mHC 对 HC 中的残差变换矩阵 B 施加了一个优雅的数学约束：

> **B 必须是双随机矩阵**（行和 = 1，列和 = 1，所有元素 ≥ 0）

这意味着 B 的谱范数 ≤ 1 — 直观理解就是 **B 不会放大任何信号，也不会完全消除任何信号**。它像是一个"保量混合器"：把上一层的 n_hc 条信号线重新加权混合，但总和不变。

```
举例 n_hc=2 的 B 矩阵（行和=1, 列和=1）:
    [0.7  0.3]     ← 第一条信号线 70% 保留 + 30% 来自第二条
    [0.3  0.7]     ← 第二条信号线 30% 来自第一条 + 70% 保留
```

这种约束的数学优势：
- **谱范数 ≤ 1**: 保证变换是非扩张的（non-expansive），信号不会逐层放大
- **乘性封闭**: 两个双随机矩阵相乘还是双随机矩阵，深层堆叠仍保持性质
- **梯度稳定**: 反向传播时梯度也不会爆炸或消失

#### 动态参数化

mHC 的参数是**动态生成的** - 每个 token 可以有不同的变换矩阵：

```
A_l, B_l, C_l = f(X_l)    ← 参数由当前层的输入动态计算
```

分解为两部分：
- **输入相关分量**: 从当前残差状态通过线性投影生成
- **输入无关分量**: 一个可学习的静态偏置

这给了模型灵活性：不同位置的 token 可以选择不同的信号混合方式。

#### 计算过程：输入与输出

以 `n_hc = 4` (DeepSeek-V4 实际配置) 为例，展示一个 mHC 层的完整数据流。

**输入**: `X_l ∈ ℝ^{4 × d}` (4 条残差流，每条 d 维)

```python
# ===== Step 1: 动态参数生成 =====
# 展开并归一化残差状态
X_hat = RMSNorm(flatten(X_l))           # ℝ^{4d} -> ℝ^{4d}

# 动态投影 + 静态偏置
A_raw = alpha_pre  * (X_hat @ W_pre)  + S_pre    # ℝ^{1×4}
B_raw = alpha_res  * mat(X_hat @ W_res, (4,4)) + S_res   # ℝ^{4×4}
C_raw = alpha_post * (X_hat @ W_post) + S_post   # ℝ^{4×1}

# ===== Step 2: 流形约束 =====
A_l = 2 * sigmoid(A_raw)               # 非负有界
C_l = 2 * sigmoid(C_raw)               # 非负有界
# B_l 通过 Sinkhorn-Knopp 算法投影到双随机矩阵
M = exp(B_raw)                          # 保证正值
for _ in range(20):                     # t_max = 20
    M = row_norm(col_norm(M))           # 交替行列归一化
B_l = M                                 # 双随机矩阵

# ===== Step 3: 残差更新 =====
# 输入映射：4 条流加权压缩成 1 条 d 维向量
layer_input = A_l @ X_l                 # ℝ^{1×4} @ ℝ^{4×d} = ℝ^d

# 实际层计算 (MoE / Attention 等)
layer_output = F_l(layer_input)         # ℝ^d -> ℝ^d

# 输出映射：d 维输出展开回 4 条流
new_info = C_l * layer_output           # ℝ^{4×1} ⊗ ℝ^d = ℝ^{4×d}

# 残差变换 + 新信息注入
X_next = B_l @ X_l + new_info           # ℝ^{4×d} + ℝ^{4×d} = ℝ^{4×d}
```

**输出**: `X_{l+1} ∈ ℝ^{4 × d}` (形状不变，传给下一层)

---

**数据流图**:

```
          X_l ∈ ℝ^{4×d}
           │
     ┌─────┼─────────────────────────┐
     │     │                           │
     ▼     ▼                           ▼
  动态参数生成                       A_l (1×4)
  flatten + RMSNorm                    │
  + 线性投影 + 静态偏置                │ 压缩
     │                                 ▼
     ├─> A_raw ─> 2σ ─> A_l        A_l @ X_l ──> ℝ^d
     ├─> B_raw ─> Sinkhorn ─> B_l       │
     └─> C_raw ─> 2σ ─> C_l             ▼
                                  F_l (MoE/Attention)
          B_l (4×4)                      │
              │                           ▼
              │                     layer_output ∈ ℝ^d
              ▼                           │
          B_l @ X_l                        │ C_l (4×1)
          ∈ ℝ^{4×d}                        │ 展开
              │                           ▼
              │              C_l ⊗ layer_output ∈ ℝ^{4×d}
              │                           │
              └─────────── + ─────────────┘
                          │
                          ▼
                    X_{l+1} ∈ ℝ^{4×d}
```

**关键形状不变量**:
- 残差流 `X_l` 始终是 `n_hc × d` (4 × d)
- layer 内部 `ℱ_l` 的输入输出始终是 `d` 维
- 三组映射 `A_l/B_l/C_l` 的尺寸分别是 `1×4`、`4×4`、`4×1`，非常小

**参数量与开销**:
- 三组映射的参数总量约 `n_hc² + 2·n_hc = 24` 个（每层、每 token）
- 加上动态投影矩阵 `W_pre/W_res/W_post` (尺寸与 `n_hc·d` 相关)
- 经 fused kernel + recomputation 优化后，mHC 墙钟开销仅占 pipeline 阶段的 **6.7%**

#### 直观类比

```
标准残差:  一条水管直通楼下，但水流会逐渐变小

HC:        把水管加粗成 4 条并行管道，流量大增

mHC:       在 4 条管道之间加了"可控阀门"，
           保证每层下去总水量不变，且不会爆管
           而且每个 token 可以自己控制阀门开多大
```

## Architecture Summary

| 组件 | 继承自 V3 | V4 创新 |
|------|-----------|---------|
| Attention | MLA | → CSA + HCA 混合 |
| 残差连接 | Pre-Norm | → mHC (流形约束超连接) |
| 优化器 | AdamW | → Muon |
| MoE | DeepSeekMoE | 激活函数调整 + Hash routing |
| MTP | ✓ | 不变 |

### 3. Muon Optimizer

- 替代 AdamW，提供更快收敛和更好训练稳定性
- Hybrid Newton-Schulz 迭代
- 混合 ZeRO 策略做高效分布式实现

### 4. DeepSeekMoE (继承自 V3)

- Fine-grained routed experts + shared experts
- Hash routing 替换前几个 Transformer block 的 dense FFN
- 激活函数从 Sigmoid → Sqrt(Softplus(·))
- Aux-loss-free 负载均衡

### 5. Multi-Token Prediction (MTP)

继承 V3 的 MTP 模块，不变。

## Infrastructure

### 训练优化
- **单 fused MoE kernel**: 完全重叠 computation、communication、memory access
- **TileLang DSL**: 平衡开发效率与运行时性能
- **Batch-invariant & deterministic kernels**: 保证 bitwise 可复现
- **两级 Contextual Parallelism**: 处理压缩注意力
- **Tensor-level checkpointing**: 细粒度 recomputation 控制

### 推理优化
- **异构 KV cache 管理**: 处理混合注意力的不同 KV entry 类型
- **On-disk KV cache storage**: 支持共享 prefix 复用
- **FP4 quantization-aware training**: MoE expert weights + indexer QK path 用 FP4

## Pre-Training

- **数据**: 32T+ tokens，高质量多样化语料
- **稳定性**: Anticipatory Routing + SwiGLU Clamping 防止训练崩溃
- V4-Flash-Base 全面超越 V3.2-Base
- V4-Pro-Base 在 reasoning、coding、long-context、world knowledge 全面领先

## Post-Training Pipeline

### Two-Stage Paradigm

**Stage 1 — Specialist Training (独立培养领域专家)**:
- 每个领域 (math, coding, agent, instruction following) 独立训练 expert 模型
- SFT → RL (GRPO) 优化
- Reasoning Efforts: 多级推理强度
- Generative Reward Model
- Interleaved Thinking + Quick Instruction

**Stage 2 — On-Policy Distillation (统一整合)**:
- 学生模型学习优化 reverse KL loss
- 整合所有专家的能力到单一 unified model

### 基础设施
- FP4 Quantization-Aware Training
- Efficient Teacher Scheduling for Full-Vocabulary OPD
- Preemptible & Fault-Tolerant Rollout Service
- Scaling RL Framework for Million-Token Context
- Sandbox Infrastructure for Agentic AI

## Evaluation Results

### Knowledge
- **SimpleQA / Chinese-SimpleQA**: 显著领先所有开源模型
- **MMLU-Pro / HLE / GPQA**: 小幅领先开源竞品
- 相比 Gemini-3.1-Pro 仍有差距，但差距大幅缩小

### Reasoning
- **V4-Pro-Max** > GPT-5.2、Gemini-3.0-Pro
- 略逊于 GPT-5.4、Gemini-3.1-Pro（落后约 3-6 个月）
- **V4-Flash-Max** 持平 GPT-5.2、Gemini-3.0-Pro（高性价比）

### Agent
- 公开 benchmark 持平 Kimi-K2.6、GLM-5.1
- 内部评估超越 Claude Sonnet 4.5，接近 Opus 4.5

### Long-Context
- 1M token 上下文窗口上表现强劲
- 学术 benchmark 超越 Gemini-3.1-Pro

## Key Takeaways

1. **混合注意力是真正的突破**: CSA + HCA 让 1M context 从"可能"变成"高效可行", V4-Pro 参数比 V3.2 多但计算更少
2. **mHC 提供了更深层网络的稳定训练途径**: 双随机矩阵约束是优雅的数学创新，把"可能不稳定"变成了"数学保证稳定"
3. **Muon optimizer 验证了替代 AdamW 的可行性**: 大模型训练优化器有了新选择
4. **FP4 QAT 是 next-gen 效率的关键**: 为未来硬件 1/3 效率提升做准备
5. **Post-training 的两阶段范式**: 先专后通，on-policy distillation 整合专家能力
6. **仍然落后闭源前沿 3-6 个月**: 但在长上下文和推理方面快速追赶

## Related

- [[DeepSeekV2]] — MLA + MoE 奠基
- [[DeepSeek-R1]] — GRPO + RLVR 推理
- [[DeepSeek-V3]] — MTP + MoE 扩展
- [[DeepSeek-V4.1-Flash]] — 下一代 Flash：CSA2 分层复用（Full/Reindex/Reuse）+ 4 个 KV 源层
