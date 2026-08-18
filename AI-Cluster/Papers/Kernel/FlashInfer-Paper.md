---
tags:
  - inference
  - attention
  - kernel
  - flashinfer
  - kv-cache
  - paper
arxiv: 2501.01005
source: MLSys 2025
created: 2026-08-18
---

# FlashInfer: Efficient and Customizable Attention Engine for LLM Inference Serving — 论文笔记

**FlashInfer** | MLSys 2025 | [arXiv:2501.01005](https://arxiv.org/abs/2501.01005) | 作者: Zihao Ye (UW/NVIDIA), Lequn Chen (Perplexity), Ruihang Lai (CMU), Tianqi Chen 等

## 一句话核心

> FlashInfer 是一个 **代码生成（code-generation）驱动的注意力引擎**：用 **Block-Sparse 统一格式** 解决 KV-Cache 存储异构，用 **可定制 attention 模板 + JIT 编译** 支持快速演进的注意力变体，用 **动态负载均衡调度** 应对请求长度动态变化，同时保持 CUDAGraph 兼容。已被 vLLM、SGLang、MLC-Engine 三大推理框架集成。

---

## 一、提出动机

### 两大挑战

**1. LLM 应用工作负载多样且动态变化**
- Prefill（长序列处理）vs decode（批式解码）计算模式差异巨大
- 多请求并发带来 prefix 复用机会；投机解码引入 tree attention 新模式
- 批内 query 长度和 KV-Cache 长度随时间变化 → naive 实现有负载不均衡问题

**2. 现代硬件要求注意力算子定制化**
- 存储侧：paged attention（vLLM）、radix tree（SGLang）等非连续存储格式需要高效管理
- 计算侧：每种 GPU 架构需要专属流水线（FlashAttention-2/3 等）
- 注意力机制本身在快速演进：GQA、特殊 mask、自定义 score 计算（FlashSigmoid、soft-cap）、滑动窗口、稀疏注意力

### 核心矛盾

> 每个推理框架各自实现一套专用注意力方案（基于上述特征的一个子集），导致 **高维护开销 + 潜在低效**。需要一个统一的、可定制的高性能注意力引擎。

---

## 二、核心优势

### 性能提升（论文实验结果）

| 场景 | 对比对象 | 提升 |
|---|---|---|
| LLM serving 基准 | Triton 编译后端 | **ITL 降低 29-69%** |
| 长上下文推理（Streaming-LLM） | 未融合 kernel | **延迟降低 28-30%** |
| 并行生成（parallel generation） | 单格式 KV-Cache | **加速 13-17%**（ITL 最多 -17.4%，TTFT 最多 -22.9%） |

### 架构优势

1. **统一格式**：Block-Sparse Row (BSR) 统一 PageTable / RadixTree / SparseMask / TreeAttention 等异构 KV-Cache 存储
2. **可定制性**：20 行代码实现 RoPE 融合 kernel（Streaming-LLM 场景），带宽利用率提升 1.6-3.7x
3. **动态性处理**：在均匀/偏斜序列长度分布下显著优于 FlashAttention（负载均衡调度）
4. **生态集成**：vLLM、SGLang、MLC-Engine 三大主流框架均已集成

---

## 三、实现机制

### 3.1 统一 KV-Cache 格式（Block-Sparse Matrix）

**核心洞察**：PageTable（页表）和稀疏矩阵在概念上等价（SPGrid 已探索）。

- **Query/Output**：用 ragged tensor（锯齿数组）紧凑打包，无 padding
- **KV-Cache**：BSR 格式存储，block 大小 (Br, Bc) 可任意配置
  - Br = query tile 大小（编译期决定）
  - Bc = KV-Cache 管理算法决定（如 page size）
- 支持任意 (Br, Bc)：如 (16,1)/(1,16) 的 vector-level sparsity（先 gather 到连续共享内存，再用 dense tensor core）

**Composable Formats（可组合格式）**：
- 单一 block-sparse 格式受固定 block 大小约束：Br 大 → 共享内存复用好但碎片化；Br 小 → 访问走全局内存
- **组合格式**：基于先验知识（如请求共享 prefix）将 KV-Cache 稀疏矩阵分解为多个不同 block 大小的子矩阵
  - 共享 prefix 用大 Br（访问走共享内存/寄存器，快）
  - 独特部分用小 Br（走全局/L2）
  - **无需数据搬移**，只计算 indices 和 index pointer 数组

### 3.2 计算抽象（CUDA/CUTLASS 模板）

**FlashAttention 模板**（Turing→Hopper, sm75-sm90a）：
- Ada 及以下用 FA2 算法，Hopper 用 FA3
- 支持 dense 和 block-sparse 矩阵

**关键设计**：
1. **Global→Shared 数据搬移**：任意 block 大小与 tensor core 形状不对齐时，先 gather 到连续共享内存；KV-Cache 最后一维（head dim, 128/256）保持连续 → 128B 对齐的 LDGSTS 异步拷贝；Hopper 用 TMA（仅连续场景，TMA 不支持非仿射访问）
2. **多 tile 大小微内核**：FA2 提供 (1,16,32,64,128)×(32,64,128) 的 tile 组合，根据平均 query 长度 + SM 资源约束启发式选择。query tile=1 用 CUDA Cores（tensor core m 最小 16），其他用 Tensor Core；FA3 用 64 倍数对齐 WGMMA
3. **JIT 编译器**：灵感来自 FlexAttention
   - 用户定义 6 个 functor：QueryTransform / KeyTransform / ValueTransform / OutputTransform / LogitsTransform / LogitsMask
   - 变体以 CUDA 代码字符串形式提供 → 插入 kernel 模板 → PyTorch JIT 编译 → 注册为 custom op
   - 支持不用 softmax 的变体（FlashSigmoid）；支持融合 RoPE/归一化/投影（DeepSeek MLA）
   - 支持 DLPack 接口编译到其他运行时

### 3.3 动态感知运行时（负载均衡调度）

**Algorithm 1（类 Stream-K，但确定性）**：
1. 计算最大 KV chunk 大小 Lkv = Σ⌈lqo(i)/Tq⌉·lkv(i) / #CTA
2. 每个 query tile 的 KV 按 Lkv 切成 chunk，按长度降序排序
3. 贪心分配：PriorityQueue 按 CTA 当前 cost 选最小者分配最长的 chunk
4. **不用 atomic 聚合**（Stream-K 用）→ 保证确定性输出

**CUDAGraph 兼容性**：
- Plan/Run 分离（Inspector-Executor 模型）：plan 在 CPU 上算调度计划，run 在 GPU 上执行
- persistent kernel + 固定 grid size；workspace buffer 固定 offset → 满足 CUDAGraph 静态配置要求
- plan 每 generation step 执行一次，**可跨层复用**（同一步所有 decode attention 共享计划）

### 3.4 编程接口

```
workspace = torch.empty(...)       # 用户分配 workspace buffer
attn = AttentionWrapper(attn_spec, task_info, workspace)  # init: JIT 编译
with torch.cuda.graph(g):          # 捕获 CUDAGraph
    attn.run(...)
g = select_graph(graphs)           # 运行时选择最佳图
while not finished:
    seqlen_info.update()
    attn.plan(seqlen_info)         # 每步动态调度（CPU）
    g.replay()                     # 回放（GPU）
```

---

## 四、适用场景

| 场景 | 为什么适合 | 效果 |
|---|---|---|
| **在线 LLM serving**（vLLM/SGLang） | 请求长度动态变化 + 负载均衡调度 | ITL -29~69% vs Triton |
| **长上下文推理**（Streaming-LLM 等） | 融合 RoPE/attention 的自定义 kernel | 延迟 -28~30%，带宽利用率 1.6-3.7x |
| **并行生成**（OpenAI n 参数 / Agent 场景） | Composable formats 分离共享 prefix 与独特 suffix | 中等级别 n (4-32) 加速 13-17% |
| **投机解码**（tree attention） | BSR 统一表示 tree structure | 支持 |
| **新注意力机制快速落地** | JIT 模板 + functor 定制，无需手写 kernel | 20 行代码实现新变体 |
| **多框架共享** | 统一引擎，避免每个框架重复造轮子 | vLLM/SGLang/MLC 集成 |

### 对本机 MetaX / vLLM 适配工作的启示

- ✅ **JIT 定制模式可借鉴**：vLLM 0.13.0 的 `vllm.platforms` 插件 + FlashInfer 集成（flashinfer-python==0.5.3，48 个文件引用）——FlashInfer 是 vLLM 在 NVIDIA 上的关键注意力后端，MetaX 适配若要达到同等性能，需要评估 FlashInfer 的国产化移植或自研等价 kernel
- ✅ **负载均衡调度思想**：MetaX C500X 上 decode 阶段同样面临序列长度动态变化，Stream-K 式确定性调度可直接借鉴（注意保持确定性输出）
- ✅ **Block-Sparse 统一格式**：vLLM 的 PagedAttention 在国产卡上的实现可直接用 BSR 抽象统一，避免每张卡各搞一套存储格式
- ⚠️ **TMA/LDGSTS 依赖**：FlashInfer 的搬移优化依赖 NVIDIA 特定指令（LDGSTS.128B / TMA），MetaX 需要评估 MACA 是否有等价异步拷贝指令

## 相关链接

- 论文: https://arxiv.org/abs/2501.01005
- 项目: https://flashinfer.ai
- [[FlashAttention-v1|FlashAttention v1 笔记]]
- [[FlashInfer|FlashInfer 已有笔记（vLLM 源码视角）]]
- [[Papers-Inference-PD-MOC|Inference PD 论文索引]]
