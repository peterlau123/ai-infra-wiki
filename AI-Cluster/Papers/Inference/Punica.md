---
tags: [paper, inference, lora, serving, multi-tenant, cuda]
source: Papers/Inference/Punica.pdf
arxiv: 2310.18547
created: 2026-07-21
---

# Punica: Multi-Tenant LoRA Serving

> UW + Duke, Oct 2023. 12× throughput for multi-LoRA serving, 2ms latency overhead.

## 核心论点

![[_attachments/punica_fig1_architecture.png]]
*论文 Figure 1: Punica 系统架构 — Runner 调度多租户请求到 GPU，GPU 只持有一份 base model，通过 SGMV kernel 同时处理多个不同 LoRA*



多租户场景下每个用户/任务挂载不同的 LoRA adapter，传统方案需为每个 adapter 单独部署一份模型，GPU 利用率极低。Punica 通过**新型 CUDA kernel 设计**，让单个 GPU 只保留一份 base model，同时为多个不同的 LoRA model 服务，实现 **12× 吞吐提升**。

## 问题

### 多租户 LoRA 推理的困境

以一个 GPU cluster 服务 100 个用户为例，每个用户有一个定制 LoRA adapter：

| 方案 | 问题 |
|------|------|
| 每用户部署一份完整模型 | GPU 显存 OOM，成本 ×100 |
| 串行加载 LoRA weights | 频繁 I/O 交换，延迟飙升 |
| 合并 LoRA 到 base weights | 无法动态切换 adapter，失去 LoRA 灵活性 |

### LoRA 的计算模式

$h = W_0 x + BAx$

- $W_0$: 预训练权重 (冻结，大)
- $B, A$: LoRA 低秩矩阵 (可训练，小，秩 r ≪ d)
- 额外开销: 每个 token 要多算一次 $BAx$

多租户场景中 batch 内每个 request 可能对应不同的 $(B,A)$ 对，**无法直接做 batch matmul**。

## 设计

### 核心洞察

> LoRA 的计算是"瘦矩阵乘法"（small GEMM），而 base model 是"胖矩阵乘法"（large GEMM）。两者应该用不同的 kernel 策略。

Punica 将推理拆成两层：

```
输入 x
  │
  ├──→ Base Model Forward (W₀ x)    ← 标准大 GEMM，batch 友好
  │
  └──→ LoRA Forward (BA x)          ← 多租户小 GEMM，需特殊 kernel
  │
  ↓
  输出 h = W₀ x + BA x
```

### Segmented Gather Matrix-Vector Multiplication (SGMV)

![[_attachments/punica_fig2_sgmv_kernel.png]]
*论文 Figure 2: SGMV kernel 设计 — 左为 SGMV Shrink（降维 $A_i x_i$），右为 SGMV Expand（升维 $B_i z_i$）。每个 CUDA block 处理一个 token，权重分段连续排列实现 coalesced access*

Punica 的核心贡献是 **SGMV kernel**，专门解决多租户 LoRA 场景下的 batch 计算问题。

#### 问题描述

Batch 中有 N 个 token，每个 token 挂载不同的 LoRA adapter，每个 adapter 有自己独立的 $(B_i, A_i)$：

```
Token 1: x₁ → A₁ → B₁
Token 2: x₂ → A₂ → B₂
...
Token N: xₙ → Aₙ → Bₙ
```

朴素实现：对每个 token 单独做 matmul → N 个小 GEMM → 占用大量 GPU 时间

#### SGMV 思路

将多个 LoRA 计算合并成一个**分段式矩阵-向量乘**：

```
标准 GEMM (batch = 1):
  Y = X @ W.T         ← 所有行用同一个 W

SGMV (batch = N, 每行不同 W):
  Y[i] = X[i] @ W_i.T ← 每行用独立的 W_i，其中 W_i = B_i A_i
```

关键优化：

- 所有 token 的 $X$ 拼接成一个大矩阵
- 所有 $W_i$ 按行分段排列
- 一个 kernel launch 完成所有 token 的 LoRA 计算，避免 N 次小 kernel launch 的开销
- GPU 的 warp 按 segment 划分，每个 warp 处理一个 token 的 LoRA 计算

#### 伪代码示意

```cuda
// 标准 batched GEMM
// 每个 token 用不同的 LoRA 矩阵
// N = batch size, r = LoRA rank, d = hidden dim

__global__ void sgmv_kernel(
    float* X,       // [N, d]
    float* W_seg,   // 分段排列的 LoRA 权重 [N, d, r]
    float* Y,       // [N, r]
    int N, int d, int r
) {
    int tid = blockIdx.x * blockDim.x + threadIdx.x;
    int token_id = tid / r;    // 每个 token 由 r 个线程处理
    int rank_id = tid % r;

    if (token_id >= N) return;

    float sum = 0;
    for (int i = 0; i < d; i += 32) {
        // 每个 token 访问自己对应的 LoRA 权重段
        sum += X[token_id * d + i] * W_seg[token_id * d * r + rank_id * d + i];
    }
    Y[token_id * r + rank_id] = sum;
}
```

#### 与 SGMV 互补的 kernel 设计

Punica 对 LoRA 的前后计算使用不同策略：

| 步骤 | 计算 | Kernel 策略 |
|------|------|-------------|
| 1. 降维投影 | $z = A x$ （$d \to r$） | SGMV — 分段 gather，每行独立 ABT |
| 2. 非线性 | $\text{SiLU}(z)$ | 逐元素，无特殊处理 |
| 3. 升维投影 | $h' = B z$（$r \to d$） | SGMV — 与步骤 1 对称 |
| 4. 合并 | $h = W_0 x + h'$ | 逐元素加 |

### Scheduler

Punica 的 scheduler 负责在共享 GPU cluster 中**合并多租户 LoRA 请求**：

1. **请求排队**: 每个 tenant 的 LoRA 请求进入队列
2. **合并调度**: 将挂载不同 LoRA 的请求编排到同一个 batch
3. **GPU 分配**: 考虑显存容量和计算资源，最大化 GPU 利用率
4. **Preemption**: 高优先级租户可抢占低优先级

与传统 scheduler 的区别：
- 传统 scheduler 尽量合并相同 LoRA 的请求（减少切换成本）
- Punica scheduler **主动混合不同 LoRA** 的请求，因为 SGMV 支持任意 LoRA 的 batch 计算

### System Architecture

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│ Tenant 1    │    │ Tenant 2    │    │ Tenant 3    │
│ LoRA: A₁B₁  │    │ LoRA: A₂B₂  │    │ LoRA: A₃B₃  │
└──────┬──────┘    └──────┬──────┘    └──────┬──────┘
       │                  │                  │
       └──────────────────┼──────────────────┘
                          │
                   ┌──────▼──────┐
                   │  Scheduler  │
                   │  (request   │
                   │  batching)  │
                   └──────┬──────┘
                          │
                   ┌──────▼──────────────────┐
                   │  GPU (Base Model Only)  │
                   │  ┌──────────────────┐   │
                   │  │  SGMV Kernel     │   │
                   │  │  (multi-LoRA     │   │
                   │  │   batch compute) │   │
                   │  └──────────────────┘   │
                   └─────────────────────────┘
```

## 结果

![[_attachments/punica_fig3_benchmark_1.png]]
*论文 Figure 3(左) & 4(右): 多 LoRA 吞吐对比（上）与端到端吞吐/SLO 达标率（下） — Punica 在不同 LoRA 数量 (16/32/64) 下均显著超越 vLLM 等基线*

![[_attachments/punica_fig4_benchmark_2.png]]
*论文 Figure 6(左) & 7(右): 左为不同 batch size 和 LoRA rank 的延迟表现，右为 FLOPs:I/O 比分析 — SGMV 在 rank 较小时 I/O-bound，rank 增大时转向 compute-bound*

| 指标 | 对比基线 | 改进 |
|------|---------|------|
| 多 LoRA 吞吐 | vLLM + 其他 SOTA | **12× 提升** |
| 额外延迟 | 每个 token | **仅 +2ms** |
| GPU 内存 | baseline 部署方案 | 仅需 **1 份 base model** |
| 调度效率 | naive batching | GPU 利用率显著提升 |

### 与 Naive 方案的详细对比

| 方案 | 部署方式 | 吞吐 (req/s) | 每 token 延迟 | GPU 数量 |
|------|---------|-------------|---------------|---------|
| 每 LoRA 独立部署 | N 份模型实例 | 低 | 低 | N |
| 动态加载 LoRA | 1 份模型 + 频繁切换 | 中 | 高 (含加载) | 1 |
| **Punica** | 1 份模型 + SGMV kernel | **12×** | 低 (+2ms) | **1** |

## 洞察

### 核心贡献

1. **SGMV kernel** 是真正的工程创新：将多 LoRA batch 计算从 "N 个小 GEMM" 变成 "1 个分段 GEMM"，消除了 kernel launch 开销和线程浪费
2. **计算与存储解耦**: LoRA adapter 的存储和 base model 的计算可以独立优化
3. **Scheduler 的逆向思维**: 不是尽量凑相同 LoRA 的请求，而是主动混合不同 LoRA，因为 SGMV 让其无额外成本

### 局限

- 主要优化 decoder 的 LoRA 计算，对 encoder 场景覆盖有限
- SGMV 的加速比受 LoRA rank 影响（rank 越大，加速越明显）
- 论文来自 2023 年，后续 vLLM 等系统也已支持多 LoRA serving

### 影响

Punica 的 SGMV kernel 设计影响了后续多个 LLM serving 系统的 LoRA 支持实现，是**多租户 LoRA serving 的基础工作**。

## 相关

- [[Tutti]] — GPU io_uring + SSD-backed KV cache
- [[Mooncake]] — PD 分离架构
- [[DistServe]], [[Splitwise]]
