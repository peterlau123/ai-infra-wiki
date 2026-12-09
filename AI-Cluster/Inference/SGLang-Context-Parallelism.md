---
tags: [type/blog, domain/inference, domain/parallelism, entity/sglang]
source: SGLang 启动参数 --attention-context-parallel-size / --decode-context-parallel-size（--dcp-size）
created: 2026-12-09
---

# SGLang 上下文并行（Context Parallelism）参数深度解析

在 SGLang 中，`--attention-context-parallel-size` 与 `--decode-context-parallel-size` 均是针对**超长上下文（Long Context）**推理场景的并行优化参数。

## 核心结论

这两个参数都是沿着输入的**序列维度（Sequence / Context 维度）**进行切分并行的，而不是 Batch 维度（沿 Batch 维度拆分请求的是 Data Parallelism，即 `--dp-size`）。

针对大模型推理的两个不同阶段（Prefill 预填充与 Decode 自回归解码），SGLang 将上下文并行（CP）细分为以下两个参数：

---

## 1. 参数原理解析

### 1.1 `--attention-context-parallel-size`（Prefill 阶段 / 通用注意力上下文并行）

* **作用阶段与目标：** 主要作用于 **Prefill（预填充）阶段**的 Attention 计算（在部分配置中也作为 MoE Token 切分的基准维度），核心目标是**降低超长输入下的首字延迟（TTFT）**。
* **切分原理：**
  * 当输入一段极长的 Prompt（例如 128K 或 1M tokens）时，单张卡计算所有 Token 的 Attention 耗时极长。
  * 开启此参数（设为 $N$）后，SGLang 会沿着**序列长度（Sequence）维度**把输入的 Query、Key、Value 切分成 $N$ 份，分配给 $N$ 个 Rank。
  * 各个 Rank 之间通过通信（如 Ring Attention 或 AllGather）交换 KV 分片，并行完成整个长序列的 Attention 矩阵计算，再把结果汇总。
* **补充说明：** 在部分多机 MoE 架构配置中（`attn_cp_size`），当开启 `moe_dp_size > 1` 时，它还用于将输入的 Token 序列切分对齐到不同的 MoE 数据并行组上（即要求 `attn_cp_size == moe_dp_size`）。

---

### 1.2 `--decode-context-parallel-size`（别名 `--dcp-size`，Decode 阶段上下文并行）

* **作用阶段与目标：** 专门作用于 **Decode（自回归解码）阶段**，核心目标是**消除 KV Cache 的冗余存储、突破显存容量上限并降低单步解码延迟（TPOT）**。
* **为什么需要它（尤其是 MLA / GQA 架构）：**
  * 在传统张量并行（TP）中，如果 TP 组大小超过了 KV Head 的数量，或者在使用 DeepSeek 的 **MLA（Multi-Head Latent Attention）** 架构时（所有 Query Head 共享同一份压缩后的 Latent KV Cache），多张卡会**重复存储一模一样的 KV Cache**，造成巨大的显存浪费和显存带宽瓶颈。
* **切分原理：**
  * 开启 DCP（设为 $c$）后，SGLang 会在现有的 TP 组内部，沿着**序列的 Token 位置维度**对单个请求的 KV Cache 进行交错分片（Striping / Round-robin）：第 $p$ 个 Token 的 KV Cache 只存储在编号为 $r = p \bmod c$ 的 Rank 上，每张卡只需存储和读取约 $1/c$ 的历史上下文。
  * **计算过程：** 在 Decode 每生成一个新 Token 时，所有相关 Rank 拿到当前新生成的 Query 向量，各自在本地持有的 $1/c$ 历史 KV Cache 分片上计算局部的 Attention 输出和局部归一化因子（Log-Sum-Exp, LSE），最后通过一次跨卡集合通信（All-to-All 或 AllGather/ReduceScatter）合并还原出全局精确的 Attention 结果。

---

## 2. 实际业务场景案例

### 场景一：`--attention-context-parallel-size 4`（Prefill 阶段算力分摊）

* **业务场景：** 超长代码库/财报一次性分析（128K 长输入，200 Token 短输出）。
* **痛点：** Prefill 阶段需要一次性计算 $128,000 \times 128,000$ 规模的注意力矩阵，属于极度**计算密集型（Compute-bound）**。单份算力串行处理会导致用户等待十几秒才能看到第一个字（TTFT 极高）。
* **配置方式：** 在 4 张 GPU 上开启 `--attention-context-parallel-size 4`。
* **实际执行流：**
  1. **输入切分：** 128K 的输入序列按顺序被连续切成 4 块（每块 32K），分别交给 GPU 0 ~ GPU 3。
  2. **并行计算（Ring Attention）：** 每张卡先计算本地 32K Query 与本地 32K KV 的局部注意力；随后 4 张卡通过高速互联（NVLink/IB）以接力方式循环传递各自的 KV 分片，每张卡用固定的 32K Query 依次与其他分片计算（遵守 Causal Mask）。
  3. **实际效果：** 巨量矩阵乘法被 4 张卡并行消化，**首字延迟（TTFT）直接缩短为原来的约 $1/3 \sim 1/4$**。

---

### 场景二：`--decode-context-parallel-size 4`（Decode 阶段消除 KV 冗余）

* **业务场景：** 8 卡 H200 部署 DeepSeek-V3 (671B)，面向长文本多轮对话（100K 历史上下文）。
* **痛点：** DeepSeek 采用 MLA 架构，所有注意力头共用同一份 Latent KV Cache。纯 `TP=8` 下，8 张卡显存里存了 8 份一模一样的完整 KV Cache（单个 100K 请求占 7GB/卡，共消耗 56GB），且每步生成都要全量读取 7GB 历史缓存，严重浪费显存容量与带宽。
* **配置方式：** 保持 `TP=8`，组内开启 `--dcp-size 4`。
* **实际执行流：**
  1. **交错分片存储：** 按 Token 位置取模 `4`（`pos % 4`）将 100K 历史 KV Cache 打散存进 4 张卡，每张卡仅存储 25K 长度（**显存占用从 7GB 降至 1.75GB**）。
  2. **Decode 单步生成：** 生成第 100,001 个 Token 时，4 张卡共享当前新生成的 Query 向量，各自仅读取本地 1.75GB 的 KV 分片算出局部 Attention 输出与局部 LSE，随后通过一次轻量级的集合通信合并为全局精确输出。
  3. **实际效果：** 同样的显存容量下，**长文本并发上限直接翻 4 倍**；单卡访存量降至 $1/4$，显著降低单步解码延迟（TPOT）。

---

## 3. 架构执行流程图示

### 3.1 `--attention-context-parallel-size 4`（Prefill 连续分块与环形接力）

```text
原始长输入序列 (128K Tokens)
[ Token 1~32K ] [ Token 32K~64K ] [ Token 64K~96K ] [ Token 96K~128K ]
       │                 │                 │                  │
       ▼ (沿 Sequence 维度连续切分成 4 块)                       ▼
┌─────────────┐   ┌─────────────┐   ┌─────────────┐   ┌──────────────┐
│    GPU 0    │   │    GPU 1    │   │    GPU 2    │   │    GPU 3     │
│ 持有: Q0,KV0│   │ 持有: Q1,KV1│   │ 持有: Q2,KV2│   │ 持有: Q3,KV3 │
└──────┬──────┘   └──────┬──────┘   └──────┬──────┘   └──────┬───────┘
       │                 │                 │                 │
       ├──► Step 1: 计算本地局部注意力 (Q_i × KV_i) ◄──────────┤
       │                 │                 │                 │
       ├──► Step 2: KV 分片在环形网络 (NVLink/IB) 中接力传递 ──►│
       │    (GPU 0 ─► GPU 1 ─► GPU 2 ─► GPU 3 ─► GPU 0)      │
       │    每张卡用固定的 Q_i 依次与收到的 KV_j 计算局部注意力   │
       │                 │                 │                 │
       ▼                 ▼                 ▼                 ▼
  输出 O0 (1~32K)   输出 O1 (32~64K)  输出 O2 (64~96K)  输出 O3 (96~128K)
```

---

### 3.2 `--decode-context-parallel-size 4`（Decode 交错存储与局部规约）

#### A. 显存存储结构对比（消除 4 倍冗余）

```text
【传统纯 TP=4 模式】每张卡都存全量 100K KV Cache（冗余 4 份，极度浪费显存）
GPU 0: [ T0, T1, T2, T3, T4, T5, T6, T7 ... T99,999 ]  (占用 7.0 GB)
GPU 1: [ T0, T1, T2, T3, T4, T5, T6, T7 ... T99,999 ]  (占用 7.0 GB)
GPU 2: [ T0, T1, T2, T3, T4, T5, T6, T7 ... T99,999 ]  (占用 7.0 GB)
GPU 3: [ T0, T1, T2, T3, T4, T5, T6, T7 ... T99,999 ]  (占用 7.0 GB)

【开启 DCP=4 模式】按 Token 位置取模 (pos % 4) 交错切分（每卡仅存 1/4）
GPU 0 (pos%4==0): [ T0, T4, T8,  ... T99,996 ]  (仅占 1.75 GB)
GPU 1 (pos%4==1): [ T1, T5, T9,  ... T99,997 ]  (仅占 1.75 GB)
GPU 2 (pos%4==2): [ T2, T6, T10, ... T99,998 ]  (仅占 1.75 GB)
GPU 3 (pos%4==3): [ T3, T7, T11, ... T99,999 ]  (仅占 1.75 GB)
```

#### B. 单步生成执行流（生成第 100,001 个 Token 时）

```text
                   新生成的当前 Token Query (Q_new)
             ┌──────────────┬──────────────┬──────────────┐
             ▼ (广播/共享)   ▼              ▼              ▼
      ┌─────────────┐┌─────────────┐┌─────────────┐┌─────────────┐
      │    GPU 0    ││    GPU 1    ││    GPU 2    ││    GPU 3    │
      │  本地 KV0   ││  本地 KV1   ││  本地 KV2   ││  本地 KV3   │
      │  (25K长度)  ││  (25K长度)  ││  (25K长度)  ││  (25K长度)  │
      └──────┬──────┘└──────┬──────┘└──────┬──────┘└──────┬──────┘
             │              │              │              │
             ▼              ▼              ▼              ▼
       局部结果 O_0    局部结果 O_1    局部结果 O_2    局部结果 O_3
       + 局部 LSE_0    + 局部 LSE_1    + 局部 LSE_2    + 局部 LSE_3
             │              │              │              │
             └──────────────┴──────┬───────┴──────────────┘
                                   ▼
                 跨卡集合通信 (All-to-All / Reduce)
             根据各卡局部 Softmax 归一化因子 (LSE) 加权合并
                                   │
                                   ▼
                    全局精确注意力输出 O_global (100K)
```

---

## 4. 综合对比速览

| 对比维度 | `--attention-context-parallel-size` | `--decode-context-parallel-size` (`--dcp-size`) |
| :--- | :--- | :--- |
| **切分维度** | **序列维度**（按连续分块 Chunk 切分输入序列） | **序列维度**（按 Token 位置 `pos % dcp_size` 交错切分 KV Cache） |
| **主要针对阶段** | **Prefill（预填充）** | **Decode（自回归解码）** |
| **计算/访存特征** | **计算密集型（Compute-bound）** | **访存与显存容量密集型（Memory-bound）** |
| **跨卡通信内容** | 传递体积较大的 **KV 分片**（计算可掩盖通信开销） | 仅传递极小的 **局部 Attention 输出与 LSE 标量** |
| **核心业务收益** | 分摊超长 Prompt 计算量，大幅降低**首字延迟（TTFT）** | 消除 MLA/GQA 下的 KV Cache 冗余，提升**高并发上限**与**解码速度（TPOT）** |
| **拓扑约束条件** | 开启 `moe_dp_size > 1` 时需满足 `attn_cp_size == moe_dp_size` | 嵌套在 Attention TP 组内部，需满足 `attn_tp_size % dcp_size == 0` |

---

## 延伸

| 主题 | 笔记 |
|------|------|
| 集合通信原语（AllGather / ReduceScatter / AllReduce） | [[NCCL-Communication-Primitives]] |
| Context Parallel 论文与并行策略 | [[Papers-Training-MOC]] |
| PD 分离与 KV Cache 传输 | [[Papers-Inference-PD-MOC]] · [[Mooncake-Store-Mechanism]] |
| 跨机 KV 传输的 RoCE 链路调优 | [[RoCE-QoS-Chain]] |
