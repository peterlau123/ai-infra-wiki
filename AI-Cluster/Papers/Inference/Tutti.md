---
tags: [type/paper, domain/inference, domain/inference/kv-cache, domain/storage]
source: https://arxiv.org/abs/2605.03375
created: 2026-07-12
---

# Tutti

## 核心论点

SSD-backed KV cache 的瓶颈不在 SSD 带宽，而在 **CPU 控制路径** 与 **碎片化 I/O**。Tutti 通过 GPU-centric 对象存储 + 异步 GPU io_uring，把 CPU 从关键 I/O 路径移除，使 SSD-backed KV cache 达到接近 DRAM 的性能。

![[_attachments/Pasted image 20260721210731.png]]

## 问题

- 长上下文 LLM 的 KV cache 远超 GPU HBM 和 CPU DRAM 容量，必须卸载到 NVMe SSD
- 现有方案（含 GDS-enabled LMCache）从 SSD 恢复 KV cache 时 GPU stall 达 70~80%
- 缓存复用反而比重新计算还慢

## 根因

- vLLM/SGLang 的 **paged KV layout** 把 KV cache 切成 16~32 tokens 的小块，SSD 上变成海量随机小 I/O
- 即使 GDS（GPU Direct Storage）也需 **CPU 介入** 发起每次 I/O，CPU 成为控制路径瓶颈

为解决这两个问题，设计中主要针对存储形式和I/0任务下发进行了设计

## 背景知识

### NVMe

![[_attachments/Pasted image 20260721212420.png]]

NVMe 是为高速度、低延迟的存储设备（如 SSD 固态硬盘）设计的高性能**通信协议**和**传输标准**。

### PCIe DMA

```
[阶段 1: CPU 参与]
  CPU 配置 DMA 参数（源/目的内存物理地址、传输字节数等）
  ↓
  CPU 发送启动信号（如写 NVMe 的 Doorbell 寄存器）
------------------------------------------------------
  (CPU 释放，去干别的)
[阶段 2: CPU 完全零参与 (DMA 零拷贝)]
  设备/DMA 控制器接管 PCIe 总线
  硬件自动将数据从 SSD 直接搬运到内存/GPU 显存 (HBM)
------------------------------------------------------
[阶段 3: CPU 参与（或轮询）]
  硬件发送 PCIe 中断信号给 CPU
  CPU 执行中断服务程序，确认"传输已完成"，收尾逻辑
```

## 设计

### GPU-native Object Abstraction

- 批量 KV cache 传输与管理，弥合 KV cache 粒度与 GPU 存储 I/O 粒度差距
- GPU file pool + NVMe file pool + P2P 内存映射表
- CPU 仅负责每层异步加载一次 I/O kernel

![[Pasted image 20260721211910.png\|564]]

### GPU io_uring (gio_uring)

- 在 GPU 侧重构存储栈，模拟 CPU io_uring 的异步提交/完成机制
- GPU 直接批量发起 I/O 到 SSD，无需 CPU 介入
- 划分 GPU 资源，使 I/O kernel 与计算 kernel 并行

![[_attachments/Pasted image 20260721211629.png]]

#### 核心部件说明

| 缩写 | 全称 | 说明 |
|------|------|------|
| SQ | Submission Queue | 提交队列，存放待执行的 I/O 请求任务 |
| CQ | Completion Queue | 完成队列，存放执行完毕的响应/完成事件（CQE） |
| IOCB | I/O Control Block | I/O 控制块，包含具体任务参数（如 `idx`, `num_ioctx`, `event` 等） |
| IOCTX | I/O Context | 上下文或数据描述符 |
| SM | Streaming Multiprocessor | GPU 流多处理器，分为 Storage SM 和 Compute SM |

#### 执行流程

1. **队列初始化（init_queue）**：CPU 传入 `queue_depth` 参数，在 GPU 侧初始化并创建 SQ 和 CQ。
2. **构建 I/O 控制块与上下文（get_iocb）**：
   - 根据 `nums` 和 `event` 参数在 GPU 显存中分配/获取 IOCB
   - 将具体的 I/O 上下文（IOCTX）填充到对应索引的 IOCB 中
3. **下发并执行 I/O 任务（issue_io）**：
   - CPU 调用 GPU Kernel，传入 `IOCB_ids` 和绑定的 SMs
   - 任务请求压入 SQ；Storage SM 从 SQ 拉取任务并执行存储/内存访问
   - 执行完毕后，将完成结果（CQE）写入 CQ
4. **任务完成与轮询（wait_cqe）**：CPU 持续轮询 GPU 侧的 CQ，检测任务是否完成

### Slack-aware I/O Scheduling

- 离线 profiling 估算每层计算的 I/O slack
- 将 KV cache 传输调度到计算间隙，最大化计算-I/O 重叠

## 结果（vs GDS-enabled SSD-backed LMCache）

| 指标 | 改进 |
|------|------|
| TTFT | ↓ 78.3%（严格 SLO） |
| 请求率 | ↑ 2× |
| 服务成本 | ↓ 27% |
| GPU stall | 接近零 |
| 性能 | ≈ DRAM-backed LMCache，容量几乎无限 |

## 洞察

> 让 SSD-backed KV cache 实用的关键不是更快 SSD，而是把 I/O 控制权从 CPU 移到 GPU，用异步批量 I/O 消除 CPU 瓶颈。

## 相关

- [[Mooncake]], [[DistServe]], [[Splitwise]]
