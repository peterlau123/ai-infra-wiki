---
tags: [type/paper, domain/inference, domain/systems, domain/agent, domain/systems/performance]
arxiv: 2612.05815
source: https://arxiv.org/abs/2612.05815
created: 2026-12-30
---

# RSInfer (arXiv 2612.05815) — 要点笔记

**Tianyuan Wu, Wei Gao, Ruibo Fan, Chaokun Chang, Hanfeng Lu, Yuechen Tao, Yinghao Yu, Wei Wang**, 2026-12 (v3) | [论文链接](https://arxiv.org/abs/2612.05815) | 面向 Agent 驱动递归自改进（RSI）的可热更新多卡 LLM 推理引擎：通过稳定微内核解耦 GPU 常驻状态与无状态服务逻辑、类型化 GPU 绑定 + TLA+ 验证的多卡 epoch 事务、规范状态身份 + 异步冷启动验证，实现 1–2s 级安全热更新。

---

## 核心问题：为什么现有推理引擎不适合 Agent 驱动的 RSI

在 RSI 闭环中，Coding Agent 每 **~2.5 分钟** 修改一次全栈代码（4h 内 **95 次变更**，跨前端/调度器/Worker/Kernel/CUDA Graph/缓存），且频繁出现回退与数值漂移。

| 设计目标 | 现有引擎痛点（vLLM / SGLang / DeepInfer） | RSInfer 核心解法 |
|---|---|---|
| **R1 速度（Fast）** | 易变控制逻辑与数百 GB 权重/内存池/NCCL 通信器/CUDA Graph 绑定同一进程，重启耗时 **1–15.5 min**（1–4 GPUs） | 稳定微内核解耦常驻状态单元与无状态逻辑单元，逻辑热重载仅 **1–2s** |
| **R2 安全（Safe）** | 直接热补丁/宿主动态更新会重放过期 CUDA Graph、触发多卡集合通信死锁、遗留 `.pyc` 时间戳竞争或静默数值损坏 | 静态 AST 检查 + 类型化 GPU 绑定 + TLA+ 验证的 epoch 对齐两轮事务 |
| **R3 可追责（Accountable）** | 未版本化热状态与 HBM 泄漏（**1.36 GiB/reload**）导致回滚 OOM，预热残余状态掩盖冷启动缺陷 | 规范状态身份哈希 + 逆序无残留回滚 + 异步冷启动验证（Cold Verifier） |

---

## 整体架构与三项核心设计

```mermaid
flowchart TB
    subgraph RSI["RSI 平面（外部）"]
        AGENT["Coding Agent"]
        COLD["Cold Verifier（异步冷启动验证，里程碑 I_k）"]
    end

    subgraph CTRL["控制面（Off-Path）"]
        S1["Stage 1: 静态 AST 检查"]
        S2["Stage 2: 绑定驱动行动阶梯 (r0–r6)"]
        S3["Stage 3: Epoch 对齐 2PC 协调器 & 状态身份 (I_0 → I_1)"]
        S1 --> S2 --> S3
    end

    subgraph DATA["服务路径（Data Plane）"]
        FE["Frontend"]
        SCH["Scheduler (Request / Radix State Units)"]
        SHM["微内核零拷贝 POSIX 共享内存 IPC"]
        FE <--> SCH <--> SHM
    end

    subgraph WORKER["GPU Worker 进程内"]
        MK["稳定微内核（仅加载/重载时介入）"]
        STATE["常驻 State Units (by-address): Weights / KV·Slot Pools / NCCL / Expert Maps"]
        LOGIC["可重载 Logic Units (by-value): Scheduler / Model Wiring / Kernels"]
        GRAPH["CUDA Graphs + O(1) Replay Guard"]
        MK --- STATE
        MK --- LOGIC
        STATE --> GRAPH
        LOGIC --> GRAPH
    end

    subgraph HOST["每节点守护"]
        NA["NodeAgent（内容寻址只读快照 + 进程外 CUDA 编译）"]
    end

    AGENT -->|"apply 变更"| S1
    AGENT -->|"提交里程碑 I_k"| COLD
    S3 --> NA
    S3 --> WORKER
    SHM <--> WORKER
```

---

## 核心机制拆解（§4）

### 4.1 微内核单元隔离（Microkernel-Based Unit Isolation）

| 子机制 | 核心设计 | 解决的问题 |
|---|---|---|
| **声明式清单 (`unit.toml`)** | 区分 `state`（在 Worker CUDA 上下文一次性初始化，仅允许固定虚拟地址的显式变更）与 `logic`（无持久字段，随时重建），声明 host process、提供/依赖服务与配置绑定 | 明确状态归属与跨模块依赖 |
| **事务型运行时上下文** | 每单元上下文注册服务与自定义算子（放入版本化 Kernel Catalog，避开 `torch.library` 追加式 C++ 全局注册表），在 LIFO 栈记录 undo 动作；服务引用经代理句柄在 `O(1)` 时间内重定向并使旧句柄失效 | 避免重载残留、闭包泄漏与 C++ 全局冲突 |
| **跨重载零拷贝共享内存 IPC** | POSIX 共享内存环形通道归微内核所有，Scheduler/Worker 在静止点重载时通道不断开，以扁平二进制数组零拷贝传递 step 记录 | 消除跨进程断连与 Python 序列化开销，支撑 one-step overlap |
| **Schema-Open 契约（防模型锁死）** | 可扩展命名二进制 map step 记录（携带 EAGLE/MTP/DFLASH 元数据）、按字节布局和预算账本分配的内存池（GDN/FP8 MLA/SWA/Expert Map/L2）、按并行域索引的 batch（统一 TP1/DP4+EP4/TP4+EP4） | 跨模型架构与并行策略复用接口 |

### 4.2 类型化 GPU 绑定与七级行动阶梯（`r0–r6`）

**三类 GPU 绑定模式：**

| 绑定模式 | 含义 | 最小安全动作 |
|---|---|---|
| `live` | CPU 每步读取的配置/参数 | 无需重载或重抓图（`r1`） |
| `by-address` | CUDA Graph 捕获的设备指针 | 地址代数不变时固定地址变更停留在 `r4`；重分配推进代数时叠加 `r3` |
| `by-value` | 冻结在 CUDA Graph 中的代码、Kernel 或分支 | 必须触发 `r3` 重抓 CUDA Graph |

**七级行动阶梯（`r0–r6`）：**

| 层级 | 阶梯 | 动作 | 典型变更 |
|---|---|---|---|
| **Tier 1 原地替换**（不重抓图、不重启） | `r0` | 无暂停暂存 | 未使用/独立单元 |
| **Tier 1 原地替换** | `r1` | 下一步生效，不排空 | `live` CPU 参数调整 |
| **Tier 1 原地替换** | `r2` | 排空请求并重载逻辑单元 | 调度/无图逻辑修改 |
| **Tier 2 GPU 图与状态更新**（保活 Worker） | `r3` | 重抓失效 CUDA Graph | `by-value` 代码/Kernel/分支变更 |
| **Tier 2 GPU 图与状态更新** | `r4` | 显式状态单元操作 | 权重 refit、池扩容、专家迁移 |
| **Tier 3 进程重启** | `r5` | 重启受影响角色进程 | 不可卸载原生扩展或拓扑变更 |
| **Tier 3 进程重启** | `r6` | 拒绝热更新，整机重启 | 微内核本身修改 |

> Stage 1 静态 AST 检查在导入/执行前拦截跨单元直接 import、可变模块全局变量、未声明配置/服务读取与非法图捕获（**0 ms** Worker 暂停）；无法静态证明更窄范围时保守向上升级阶梯。

### 4.3 Epoch 对齐的多卡四阶段事务与 TLA+ 验证

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant NA as NodeAgent
    participant S as Scheduler
    participant W as "GPU Workers (Rank 0..N-1)"

    Note over C,W: "Phase 1: Prepare (I_0 持续服务)"
    C->>NA: 生成内容寻址只读快照 + 进程外编译 CUDA 扩展
    NA-->>C: Ready

    Note over C,W: "Phase 2: Drain & Pause"
    C->>S: 排空在途请求并在退休 epoch E 暂停
    C->>W: 等待 one-step overlap 完成 E 并执行设备同步后暂停

    Note over C,W: "Phase 3: Execute"
    C->>W: 按 r2–r5 执行更新（先毁失效 Graph → 再放缓冲 → flush allocator）
    W-->>C: OK（异常则全员逆拓扑序回滚）

    Note over C,W: "Phase 4: Two-Round Commit / Resume"
    C->>W: Round 1 持久化决策并广播 Commit（Rank 保持暂停）
    W-->>C: All Ranks ACK
    C->>W: Round 2 广播 Resume（切换至 I_1；失败则 fail-closed → recovery_required）
```

**TLA+ 形式化验证要点：**

| 指标 | 结果 |
|---|---|
| 模型规模 | 4 个有界 TLA+ 模型（450 行）：Coordinator / Worker / 连续事务 / 重启状态机 |
| TLC 状态空间 | 穷举 **4,743** 个可达状态，**0** 安全违例 |
| 变异体与回放 | 捕获 **17/17** 植入协议变异体；**59** 个 trace-replay 测试捕获 4 个 Python 实现竞态 bug |

### 4.4 规范状态身份与异步冷启动验证（§4.3）

```text
Identity(I) = SHA256[:16]( Encode(F_src, C_cfg, D_lock, T_topo, A_weights, P_hw) )
```

六项输入依次覆盖：源码与单元清单哈希、有效配置、依赖锁、并行拓扑、权重/产物清单、硬件元数据。

仅对指标提升的里程碑候选 `I_k` 异步触发冷启动验证器（含 5 个 batch-invariant 数值等价门禁），不阻塞主循环探索，同时捕获预热态掩盖的冷启动缺陷。

---

## 实现规模与核心稳定性（§5 & §6.5）

| 维度 | 规模与结果 |
|---|---|
| **代码总量** | ~**64.6k** LoC Python + CUDA C++ / Triton / TileLang / FlashInfer |
| **稳定重启核心** | ~**10.1k** LoC（~5.4k 微内核/平台适配/POSIX 共享内存 IPC + ~4.7k 控制面监督器/事务协调器/NodeAgent） |
| **热重载单元** | ~**54.5k** LoC，**50** 个单元（12 个 `state` + 38 个 `logic`） |
| **跨模型复用** | 3 大模型间 **24/50** 个 `@1` 契约单元原封不动复用，单模型专属仅 **6–12** 个单元 |
| **自动化测试** | 450 行 TLA+ + 59 个 replay + **630+** 自动化测试（235 框架故障注入 + 67 GPU 缺陷植入） |
| **核心改动次数** | 全周期仅 **1 次**（`coordinator.py` `+19/-13` 行并发拉起多 Rank，避免 rendezvous 死锁） |

---

## 关键实验数据（§6）

### 端到端自主 RSI 演化收益（§6.1–6.2）

| 模型与配置 | 对比基线 | 关键收益 |
|---|---|---|
| **Qwen3.8**（27B, 55.6 GiB BF16, 1×SM100 TP1, 4h ~75 updates） | SGLang 0.5.23 | HTTP decode **+7.1%–7.7%**（峰值 3,832 tok/s）；3K 前缀中位 TTFT 降 **1.6×–3.0×**；EAGLE/MTP 吞吐 **+6.4%–10.8%**；拦截 **12** 个静默损坏 Kernel |
| **DS4.1**（552B MoE + 196B Engram, 475.2 GiB FP8/NVFP4, 4×SM100 DP4+EP4, 4h 95 updates） | DeepInfer / DI+ | 131K prefill 领先 DeepInfer **+7.2%–13.0%**；未见 256K AgentX 输出吞吐 **+19.0%–31.8%**、中位 TTFT 降 **1.7×–4.1×**（131K 验证集 +25.6%–26.5%，256/256 bit-exact）；Host 步间空闲 10.3 ms → **4.4 μs** |
| **MiMo2.6**（1.0T MoE + SWA, 550 GiB FP8/MXFP4, 4×SM103 TP4+EP4, 12h 26 waves） | SGLang（DFLASH + 110 GiB/rank HiCache L2） | 127K+4K 缓存 prefill **1.98×**（211.4 ms）；混部 100K/1K P99 TTFT 降 **5.2×–12.4×**（4.50–55.12 s → 0.59–4.45 s）；峰值吞吐 **2,997 tok/s**（**1.74×** SGLang 峰值，4.9 req/s 时 **2.67×**，交互度 **1.22×–3.11×**） |

### 热更新延迟与稳态开销（§6.3）

| 场景 | RSInfer 延迟 | 加速比 / 备注 |
|---|---|---|
| 1-GPU 配置热切换 (`r1`) | **1.00 s** | 无排空，较暖重启 SGLang/vLLM 快 **72×–99×** |
| 1-GPU 全类代码/配置更新 (`r1–r3`) | **1.00–2.22 s** | 快 **32×–72×** vs SGLang、**44×–99×** vs vLLM（300/300 bit-exact） |
| 1-GPU 磁盘权重 refit (`r4`, 55.6 GiB) / 核心重启 (`r6`) | **26.6 s** / **37.6 s** | `r6` 仍较基线快 1.8×–2.6× |
| 4-GPU 轻量配置/非图重载 (`r1–r2`) | 中位 **2.60 s** | 较 325.9 s 暖盘启动快 **125×** |
| 4-GPU 全 Worker 重载 + 16 桶 Graph 重抓 (`r3`) | 中位 **5.18 s** | 快 **63×**（含 2.64 s 重抓图，barrier ~10 ms）；4.2h 95 次更新总计 **10.7 min**（较暖重启省 **6.7h**，冷+JIT 省 **11.0h**） |
| 稳态微内核开销 | **3.41 μs/step** | 分发 0.50 μs + 轮询 2.91 μs（< 5–50 ms decode 步的 **0.07%**）；overlap 下 GPU 空闲仅 **3.0–4.4 μs** |

### 安全性与可追责验证汇总（§6.4, Table 3）

| 失效模式 | 防护机制 | 实测结果 |
|---|---|---|
| 未声明状态、过期图、`.pyc` 竞争 | AST 静态检查 + `O(1)` 守卫 + 哈希快照 + logits 检查 | **0 ms** 暂停拦截非法 import/global；**0** 过期图重放 |
| 多卡不同步、集合通信死锁 | Epoch 对齐 2PC + TLA+ + fail-closed | **4,743** TLC 状态 0 违例，sticky trap 自动进入 `recovery_required` |
| 图池泄漏与回滚 OOM | 先毁图后放池 + 断开循环引用 + flush allocator | **0 GiB** 泄漏（vs 基线 1.36 GiB/reload），85% HBM 下安全回滚 |
| 预热态掩盖冷启动缺陷 | 规范状态身份 + 异步冷验证（5 个 batch-invariant 门禁） | 捕获 1 例 Qwen3.8 预热通过但冷启动 **0/355** 全败的改动 |

---

## 局限与边界（§7）

| 维度 | 限制说明 |
|---|---|
| **适用范围** | 面向协作式单机多卡 RSI，非无损（hitless）、非对抗沙盒、非跨机集群服务 |
| **更新中断** | `r2+` 需排空在途请求；`r5`（原生扩展/拓扑）重启角色进程，`r6`（微内核/未声明状态）重启整机 |
| **安全模型** | 静态 AST 检查防协作 Agent 误耦合，不防恶意代码或共享 CUDA 上下文内的越界 GPU 写入 |
| **硬件故障** | 单 Rank 不可恢复 CUDA trap/OOM 会阻塞硬件集合屏障，协调器 fail-closed 进入 `recovery_required` 需重启通信组 |
| **通信平面** | POSIX 共享内存限于单节点；跨节点 EP 与 PD 分离留作未来工作 |
