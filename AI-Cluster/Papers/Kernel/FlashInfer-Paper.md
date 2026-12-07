---
tags: [domain/inference, domain/attention, domain/kernel, domain/inference/kv-cache, type/paper, entity/mlsys]
arxiv: 2501.01005
source: MLSys 2025
created: 2026-08-18
---

# FlashInfer: Efficient and Customizable Attention Engine for LLM Inference Serving — 论文笔记

**FlashInfer** | MLSys 2025 | [arXiv:2501.01005](https://arxiv.org/abs/2501.01005) | 作者: Zihao Ye (UW/NVIDIA), Lequn Chen (Perplexity AI), Ruihang Lai (CMU), Wuwei Lin, Yineng Zhang, Stephanie Wang, Tianqi Chen, Baris Kasikci, Vinod Grover, Arvind Krishnamurthy, Luis Ceze | 项目: https://flashinfer.ai

## 一句话核心

> FlashInfer 是一个 **代码生成（code-generation）驱动的注意力引擎**：用 **Block-Sparse 统一格式** 解决 KV-Cache 存储异构，用 **可定制 attention 模板 + JIT 编译** 支持快速演进的注意力变体，用 **动态负载均衡调度** 应对请求长度动态变化，同时保持 CUDAGraph 兼容。已被 vLLM、SGLang、MLC-Engine 三大推理框架集成，并在生产系统大规模部署。

---

## 一、提出动机

### 1.1 背景：为什么 attention 是 LLM serving 的性能关键

- Transformer 的注意力机制读取 KV-Cache（历史上下文）并基于当前 query 计算输出，**attention 算子的效率直接决定推理系统整体性能**
- 传统训练环境的 kernel 优化经验不能直接套用：**serving 是延迟敏感 + 高吞吐 + 动态负载**，与训练的固定形状批量计算截然不同

### 1.2 挑战一：LLM 应用工作负载多样且动态变化

| 维度 | 具体表现 |
|---|---|
| **计算模式多样** | Prefill（处理完整输入序列）vs batched decode（逐 token 生成），操作强度差异巨大（见 2.1 节公式） |
| **请求间复用** | 多请求共享 prefix → prefix reuse 机会；投机解码（speculative decoding）引入 tree attention 新模式 |
| **批内动态性** | query 长度和 KV-Cache 长度在批内、跨时间不断变化 → naive 实现负载不均衡，SM 空闲率高 |
| **调度需求** | 最优性能要求 kernel 能随输入动态调整调度策略 |

### 1.3 挑战二：现代硬件要求注意力算子定制化

- **存储侧**：paged attention（vLLM 的页表）、radix tree（SGLang 的 RadixAttention）等非连续 KV-Cache 存储格式，是管理不断增长的 KV-Cache 的关键，但每种格式需要专门优化
- **计算侧**：每种 GPU 架构需要专属计算流水线（FlashAttention-2 针对 Ampere、FlashAttention-3 针对 Hopper）
- **机制演进**：GQA（分组查询注意力）、滑动窗口 mask、自定义注意力 score 计算（soft-cap、sigmoid）、稀疏注意力、MLA（DeepSeek 低秩压缩）等新机制层出不穷

### 1.4 核心矛盾（论文的核心论点）

> 每个推理系统基于上述特征的一个**子集**各自实现专用 attention 方案 → **高维护开销 + 潜在低效**。没有现成的统一解决方案能同时覆盖 workload 多样性 + 硬件异构性 + 机制快速演进三个维度。

---

## 二、核心优势

### 2.1 性能数据（论文实验结果）

| 场景 | 对比对象 | 提升幅度 |
|---|---|---|
| LLM serving 基准（ShareGPT/Variable 工作负载） | SGLang + Triton 后端 | **ITL 降低 29-69%**，TTFT 全面降低 |
| 长上下文推理（Streaming-LLM，Vicuna-13B on MT-Bench） | 未融合 RoPE 的 kernel | **延迟降低 28-30%**（随 recent window 1000-4000 变化） |
| 并行生成（parallel generation, n=4 峰值） | 单格式 KV-Cache（MLC-Engine） | **ITL -13.7% (8B) / -17.4% (70B)；TTFT -16.4% (8B) / -22.9% (70B)** |
| 融合 RoPE kernel（kernel 级） | FlashAttention 未融合 RoPE | **带宽利用率提升 1.6-3.7x** |

**kernel 级带宽/FLOPs 利用率**（A100/H100，constant/uniform/skewed 三种序列长度分布）：
- **Decode**：FlashInfer 在 uniform 和 skewed 分布下显著优于 FlashAttention（最高 73% vs 29% 带宽利用率），源于负载均衡调度 + 多 tile 尺寸选择
- **Prefill**：FlashInfer 略优于或持平 FlashAttention，在 GQA 场景优势更明显

### 2.2 架构优势（四大贡献）

1. **统一存储格式**：BSR 统一 PageTable / RadixTree / SparseMask / TreeAttention 异构 KV-Cache 存储，一套 kernel 支持所有场景
2. **极致可定制性**：attention 变体通过 6 个 functor 描述 + JIT 编译，20 行代码实现 RoPE 融合；支持无 softmax 变体（FlashSigmoid）；支持融合 MLA 投影/归一化
3. **动态性处理**：确定性负载均衡调度在动态长度下最大化 SM 利用率，同时保持 CUDAGraph 兼容（Plan/Run 分离）
4. **生态集成**：vLLM、SGLang、MLC-Engine 三大主流框架集成，生产级部署

### 2.3 与同类工作的差异化

| 对比对象 | 差异 |
|---|---|
| **FlashAttention-2/3** | 仅支持固定 tile 尺寸（如 128×64）和稠密场景；FlashInfer 支持任意 block 大小 + sparse |
| **Triton 后端** | Triton 在多数用例下仍落后手写 CUDA/CUTLASS；FlashInfer 直接生成 CUDA 代码 |
| **FlexAttention** | FlashInfer 扩展其编程接口支持 Q/K 变换 + vector-sparsity + 负载均衡；且可直接作为 FlexAttention 的 forward 后端 |
| **RelayAttention / Hydragen / ChunkAttention / Parrot** | 这些共享 prefix 方案要求 prefix 和 suffix 分开管理 KV-Cache；FlashInfer 的 composable formats 支持多级、多 prefix 解码且**统一页表管理，无需改内存管理模块** |
| **Mirage** | 只优化 GEMM/FlashAttention tile 策略，不支持变长和稀疏结构，无 safe-softmax |
| **Stream-K / LeanAttention** | FlashInfer 借鉴其调度思想但**不用 atomic 聚合**（保证确定性输出），适配变长序列 |

---

## 三、实现机制

### 3.1 统一 KV-Cache 存储格式（Block-Sparse Matrix）

#### 3.1.1 BSR 作为统一抽象

**核心洞察**：PageTable（页表）与稀疏矩阵在概念上等价——非零块即 query 访问的 KV-Cache 页。

- **Query/Output**：ragged tensor（锯齿数组，无 padding），紧凑打包不同请求
- **KV-Cache**：BSR 格式，block 大小 (Br, Bc) 由应用需求决定：
  - Br = query tile 大小（编译期决定）
  - Bc = KV-Cache 管理算法决定（如 page size）
- **支持任意 (Br, Bc)**：突破了多数 attention 库限制在 (128,128) 倍数的局限
  - (16,1)/(1,16) 的 vector-level sparsity：先 gather 到连续共享内存，再用 dense tensor core（Tensor core mma 最小维度 16）

**统一表示范围**：PageTable、RadixTree、TreeAttention（投机解码）、importance mask（Quest 式 KV 稀疏）全部可用 BSR 表示

#### 3.1.2 Composable Formats（可组合格式）

**问题**：单一 block-sparse 格式受固定 block 大小约束——
- Br 大 → 块内请求共享内存/寄存器复用好，但碎片化严重
- Br 小 → 跨块请求无法共享高带宽存储，只能走全局内存/L2

**方案**：基于先验知识（如请求共享 prefix）将 KV 稀疏矩阵分解为多个不同 block 大小的 BSR 子矩阵：

```
共享 prefix 部分  →  大 Br（如 (3,1)）→ 共享内存/寄存器访问（高带宽）
独特 suffix 部分  →  小 Br（如 (1,1)）→ 全局内存/L2 访问
```

**关键特性**：
- **无需数据搬移**：只计算子矩阵的 indices 和 index pointer 数组
- 支持**多级、多 prefix** 解码（区别于 RelayAttention 等只能处理单级）
- 与统一页表管理共存，无需修改 serving 框架的内存管理模块

### 3.2 计算抽象（CUDA/CUTLASS 模板）

**模板范围**：Turing → Hopper（sm75-sm90a），FA2 算法（≤ Ada/sm89）+ FA3 算法（Hopper），同时支持 dense 和 block-sparse。

#### 3.2.1 Global→Shared 数据搬移

- **任意 block 大小与 tensor core 形状不对齐**：先 gather 到连续共享内存再做 dense tensor core 运算（稀疏用 indices 数组寻址，稠密用行索引仿射变换）
- **KV-Cache 最后一维（head dim, 128/256）保持连续** → 128B 对齐的 **LDGSTS 异步拷贝**，最大化带宽
- **TMA 策略**：Hopper TMA 不支持非仿射访问模式，因此**仅对连续 KV-Cache 用 TMA**，其他场景回退 Ampere 式异步拷贝

#### 3.2.2 多 tile 尺寸微内核

**动机**：传统 FA2 用有限 tile 尺寸（如 128×64），对 A100 prefill 最优但对短 query 的 decode 低效；且不同架构最优尺寸不同（Ada 共享内存有限，大 tile 影响 SM 占用）。

**FlashInfer 方案**：FA2 kernel 提供 **5 query tile × 3 KV tile** = 15 种组合：(1,16,32,64,128) × (32,64,128)，启发式选择：
1. 按平均 query 长度（GQA 时融合 head group 维度）选**最小满足的 query tile**
2. 把寄存器/共享内存约束建模为 KV tile 大小的函数，**最大化 SM 占用**

**Tile 类型**：
- query tile = 1 → CUDA Cores 模板（tensor core m 最小 16）
- query tile > 1 → Tensor Cores
- FA3 → row tile 为 64 的倍数（对齐 Hopper WGMMA）

#### 3.2.3 JIT 编译器（注意力变体定制）

**背景**：注意力变体数量快速增长，为每个变体手写专用 kernel 不可持续；但多数变体与标准 attention 结构相似，可用同一 kernel 骨架 + 小改动。

**编程模型**（受 FlexAttention 启发）：用户定义 6 个 functor：

| Functor | 作用 |
|---|---|
| `QueryTransform` / `KeyTransform` / `ValueTransform` | Q/K/V 变换（可融合 RoPE、归一化、投影） |
| `LogitsTransform` | softmax 前的 logits 变换（soft-cap、sigmoid） |
| `LogitsMask` | logits mask（滑动窗口、自定义 mask） |
| `OutputTransform` | 输出变换 |
| 可选 `use_softmax=false` | 支持无 softmax 变体（FlashSigmoid） |

**编译流程**：
1. 用户提供变体类（CUDA 代码字符串，可含 PTX 指令或自定义库）
2. JIT 编译器将变体类插入 kernel 模板 → 生成 CUDA 代码
3. PyTorch JIT 编译 → 注册为 custom op（`TORCH_LIBRARY_IMPL`）
4. 支持 DLPack 接口编译到其他运行时

**模板设计空间**（论文给出的统一表达式）：
```
f_epilogue( scan( f_logits( f_q(Q) · f_k(K) ) ) · f_v(V) )
```
覆盖绝大多数 attention 函数，包括 MLA（DeepSeek）和 Linear Attention 的 intra-attention 部分。

### 3.3 动态感知运行时（负载均衡调度）

#### 3.3.1 调度算法（Algorithm 1）

**目标**：最小化 SM 空闲时间，负载均匀分布到所有 CTA（Cooperative Thread Arrays）。

**输入**：每个请求的 {lqo(i), lkv(i)} 和 query tile 大小 Tq

**流程**：
1. 计算最大 KV chunk 大小：`Lkv ← Σ⌈lqo(i)/Tq⌉·lkv(i) / #CTA`
2. 每个 query tile 的 KV 按 Lkv 切成 chunk，每 chunk 分配 work index
3. Work 按长度**降序排序**（长任务先分配）
4. 贪心调度：PriorityQueue 按 CTA 当前 cost 选最小者，分配最长 chunk
5. 更新 CTA cost 后重新入队

**与 Stream-K 的关键区别**：**不用 atomic 聚合**（Stream-K 用 atomic 做部分结果聚合）→ 保证**确定性输出**（LLM serving 需要可复现），相同输入必然产生相同调度计划。

#### 3.3.2 Plan/Run 分离（Inspector-Executor 模型）

- **Plan（CPU）**：每 generation step 执行一次，根据当前序列长度计算调度计划（CTA work queue + 部分/最终输出映射）
- **Run（GPU）**：persistent attention kernel + contraction kernel 执行计算
- **Plan 复用**：同一步内所有层的 decode attention 共享同一计划 → CPU 开销被层数摊薄
- **长 KV 拆分**：长 KV 切成多 chunk，部分输出用 attention composition 算子（§2.2，log-sum-exp + 加权合并）收缩为最终输出
- **Workspace buffer**：用户分配的固定区域存储部分输出和计划信息，固定 offset

#### 3.3.3 CUDAGraph 兼容性

- **固定 grid size**：persistent kernel 编译后 grid 固定 → 每步同 grid 启动
- **固定 workspace offset**：每步传给 kernel 的指针相同
- **两阶段合并**：attention + contraction 合并为单一 persistent kernel，消除 kernel 间开销
- **多图选择**：不同平均 query 长度/组合格式配置编译捕获到不同 CUDAGraph，运行时按当前 KV 配置选择最优图

### 3.4 编程接口（PyTorch）

```python
workspace = torch.empty(...)          # 用户分配 workspace buffer
seqlen_info.init()
# Init: 按 spec JIT 编译 kernel
attn = AttentionWrapper(attn_spec, task_info, workspace)
# Compile: 捕获 CUDAGraph（不同配置→不同图）
for task_info in task_infos:
    g = torch.cuda.CUDAGraph()
    attn.plan(seqlen_info)            # dummy plan
    with torch.cuda.graph(g):
        attn.run(...)
    graphs.append(g)
# Runtime: 每步选择最佳 CUDAGraph
while not finished:
    seqlen_info.update()
    attn.plan(seqlen_info)            # 动态调度（CPU，不被图捕获）
    g.replay()                        # 回放（GPU）
```

**Composable formats 集成**：创建多个不同 block 大小的 AttentionWrapper，分别编译捕获到不同 CUDAGraph。

---

## 四、适用场景

### 4.1 场景矩阵

| 场景 | 为什么适合 | 关键机制 | 效果 |
|---|---|---|---|
| **在线 LLM serving**（vLLM/SGLang/MLC） | 请求长度动态变化，需要负载均衡 + 快速 kernel | 动态调度 + 多 tile 选择 | ITL 比 Triton 后端降 29-69% |
| **长上下文推理**（Streaming-LLM） | 需要融合自定义变换（RoPE）减少 kernel 启动和数据搬移 | JIT 定制 20 行代码 | 延迟降 28-30%，带宽利用率 1.6-3.7x |
| **并行生成**（OpenAI n 参数 / Agent 场景） | 共享 prefix + 各自 suffix，需要分离计算 | Composable formats | 中等级别 n(4-32) 加速 13-17%，n=4 峰值 |
| **投机解码**（speculative decoding） | tree attention 结构 | BSR 统一表示 | 支持 |
| **共享 prefix 解码**（multi-prefix） | 多请求共享长 prefix | Composable formats 多级分解，统一页表 | 无需改内存管理模块 |
| **新注意力机制快速落地** | 机制演进快，手写 kernel 不可持续 | 6 functor + JIT 编译 | 20 行代码实现新变体 |
| **多框架共享** | 避免每个框架重复造轮子 | 统一引擎 + DLPack 接口 | vLLM/SGLang/MLC 集成 |

### 4.2 不适合/局限的场景

| 局限 | 说明 |
|---|---|
| **仅支持 forward** | 没有自定义 backward 模板 → 不适用于训练（作者计划未来扩展） |
| **NVIDIA 专属** | 依赖 CUDA/CUTLASS/TMA/LDGSTS 指令 → 非 NVIDIA 平台需移植 |
| **Triton 生态** | 不生成 Triton 代码（性能考虑），与 Triton 生态的互操作受限 |
| **小 n 并行生成** | n<4 时 composable formats 收益不足（block size 增大不够） |
| **超大 n 并行生成** | n 很大时 attention 不再是瓶颈（尤其短序列），收益趋于平缓 |

### 4.3 对本机 MetaX / vLLM 适配工作的启示

- ✅ **JIT 定制模式可借鉴**：vLLM 0.13.0 集成 FlashInfer（flashinfer-python==0.5.3，48 个文件引用，覆盖 attention/MoE/quantization/collectives）——FlashInfer 是 vLLM 在 NVIDIA 上的关键注意力后端，MetaX 适配若要达到同等性能需评估 FlashInfer 国产化移植或自研等价 kernel
- ✅ **负载均衡调度思想**：MetaX C500X 上 decode 同样面临序列长度动态变化，Stream-K 式**确定性**调度（不用 atomic）可直接借鉴，注意保持输出可复现
- ✅ **BSR 统一格式**：vLLM 的 PagedAttention 在国产卡上的实现可用 BSR 抽象统一，避免每张卡各搞一套存储格式；vLLM 的 `KV_CACHE_LAYOUT` 抽象与 BSR 思路一致
- ✅ **Composable formats 思路**：共享 prefix 场景（Agent 多轮、并行生成）在国产卡上同样适用，无需搬移数据的设计对显存带宽宝贵的国产卡尤其有价值
- ⚠️ **指令依赖**：LDGSTS.128B / TMA 是 NVIDIA 特有指令，MetaX 需评估 MACA 是否有等价异步拷贝（`mx_memcpy` 异步版本）与 TMA 类机制
- ⚠️ **生态依赖**：vLLM 的 MLA/FP4/MoE 等高级特性深度依赖 FlashInfer（`flashinfer_cutlass_moe`、`flashinfer_fp4_moe` 等），国产化时这些功能会一并缺失，需要规划替代方案
- 💡 **可做的突破点**：参考 FlashInfer 的"模板 + JIT + 动态调度"架构，为 MetaX 构建一套设备无关的 attention 引擎抽象，底层 kernel 用 MACA 实现——这本身可以形成技术报告/论文素材

## 相关链接

- 论文: https://arxiv.org/abs/2501.01005
- 项目: https://flashinfer.ai | GitHub: https://github.com/flashinfer-ai/flashinfer
- [[FlashAttention-v1\|FlashAttention v1 笔记]]
- [[FlashInfer\|FlashInfer 已有笔记（vLLM 源码视角）]]
- [[Papers-Inference-PD-MOC\|Inference PD 论文索引]]
