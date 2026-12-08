---
aliases: [RoCE QoS, RoCE QoS 链路, PFC]
created: 2026-12-07
tags: [type/insight, domain/network, domain/communication, domain/hardware, domain/systems/performance, domain/inference/pd-disaggregation, entity/nvidia]
---

# RoCE QoS 链路：从 NCCL_IB_TC 到 PFC

> 场景：sglang 推理调优（PD 分离 KV 传输、TP/EP 通信）时，跨机 RDMA 跑不满、延迟抖动。
> 排查入口之一：`cat /sys/class/infiniband/mlx5_1/tc/1/traffic_class`

## 目录

- [一、链路概览](#一链路概览)
  - [1. 应用往包头写优先级](#1-应用往包头写优先级)
  - [2. 网卡查表：进哪个 TC](#2-网卡查表进哪个-tc)
  - [3. TC → 以太网优先级 + PFC](#3-tc--以太网优先级--pfc)
  - [4. 交换机查表：DSCP → 队列 → PFC](#4-交换机查表dscp--队列--pfc)
  - [一句话总结](#一句话总结)
- [二、QP（Queue Pair，队列对）是什么](#二qpqueue-pair队列对是什么)
  - [关键性质](#关键性质)
  - [与本文主链路的关系](#与本文主链路的关系)
  - [调优视角：QP 数量与状态](#调优视角qp-数量与状态)
- [三、PFC（Priority Flow Control）是什么](#三pfcpriority-flow-control是什么)
- [四、常见症状与对照命令](#四常见症状与对照命令)
- [五、注意事项](#五注意事项)
- [六、补充疑问解答](#六补充疑问解答)
  - [Q1：网卡与网口是什么关系？](#q1网卡与网口是什么关系)
  - [Q2：一个完整的 RoCE 包，从发送端到接收端经过哪些步骤？](#q2一个完整的-roce-包从发送端到接收端经过哪些步骤)
  - [Q3：同一个网口，为什么 RDMA 侧带宽比以太网侧大？](#q3同一个网口为什么-rdma-侧带宽比以太网侧大)
  - [Q4：GPUDirect RDMA 里“网卡通过 PCIe P2P 直接读写 GPU 显存”到底是什么意思？](#q4gpudirect-rdma-里网卡通过-pcie-p2p-直接读写-gpu-显存到底是什么意思)
  - [Q5：服务器内部 CPU/GPU/网卡都走 PCIe 吗？“南北向”具体指什么？](#q5服务器内部-cpugpu网卡都走-pcie-吗南北向具体指什么)
  - [Q6：TC 到 802.1p 的映射是在网卡还是交换机做的？](#q6tc-到-8021p-的映射是在网卡还是交换机做的)
  - [Q7：priority 0~7 是数值越小优先级越高吗？](#q7priority-07-是数值越小优先级越高吗)
  - [Q8：TC 的 0~7 与 priority 0~7 对应吗？](#q8tc-的-07-与-priority-07-对应吗)
  - [Q9：ib p2p 打流 + NCCL all-reduce 带宽正常，能认为 TC/PFC 正常吗？](#q9ib-p2p-打流--nccl-all-reduce-带宽正常能认为-tcpfc-正常吗)

## 一、链路概览

一个包从应用走到交换机，四步：

```mermaid
flowchart LR
    A["应用<br/>NCCL_IB_TC / UCX_TOS<br/>DSCP=26"] --> B["网卡查表<br/>DSCP → TC"]
    B --> C["TC → 802.1p 优先级<br/>只有部分优先级开了 PFC"]
    C --> D["交换机<br/>DSCP → 出口队列 → PFC"]
    D --> E["拥塞时发 PAUSE<br/>不丢包"]

    B -.->|映射表就在 tc/traffic_class| B2[("mlnx_qos / sysfs")]
    D -.->|映射必须与主机侧一致| C
```

### 1. 应用往包头写优先级

RDMA 建 QP 时，应用可指定 IPv4 头 TOS 字段；其高 6 bit 就是 DSCP。

```
NCCL_IB_TC=106  →  106 >> 2 = DSCP 26
UCX_TOS=106     →  同上
```

不设则为 0（best effort，没人保障）。

### 2. 网卡查表：进哪个 TC

网卡按自身配置决定该包属于哪个 traffic class（TC，0~7）。配置来源：

- `mlnx_qos -i <if>` 中的 **trust mode**（trust pcp / trust dscp）
- `/sys/class/infiniband/<dev>/tc/<n>/traffic_class` 与 `dscp_ecn`
  —— 即"哪个 DSCP 归哪个 TC"的映射表

第 1 步的 DSCP 与这层表**必须对得上**，否则包落到 TC 0。

### 3. TC → 以太网优先级 + PFC

TC 再映射为 802.1p 优先级（VLAN tag 中的 3 bit，亦称 PCP / 队列号）后发出。

关键点：**PFC 是按优先级生效的**。交换机端口只有部分优先级开了 PFC；落在未开启的优先级上，拥塞即丢包，只能靠上层重传 —— 这正是 RoCE"看着能跑、一上量就抖"的根因。

### 4. 交换机查表：DSCP → 队列 → PFC

交换机按 DSCP 查到出口队列；该队列若开启 PFC，拥塞时发 PAUSE 帧（或打 ECN 标记），发送端减速而非丢包；未开启则普通丢包。

主机 / 网卡 / 交换机三处的 DSCP↔优先级映射**不一致**，是最常见的坑。

### 一句话总结

```
应用声明要"贵宾通道"(DSCP 26)
  → 网卡按表确认该 DSCP 属于 TC 3
  → TC 3 映射到 PFC 使能的优先级 3
  → 交换机同样把 DSCP 26 送进开了 PFC 的队列
  → 全程不丢包
```

任何一环数字对不上，包就走成 best effort，RDMA 退化为"丢包 + 重传"，跨机 KV 传输与 TP 通信随之变慢。

## 二、QP（Queue Pair，队列对）是什么

**QP 是 RDMA 通信的基本单位**：一对队列，由**发送队列 SQ** 和**接收队列 RQ**组成，两端各一个 QP，通过 QPN（QP 号）+ LID/GID 标识。

> **GID**（Global Identifier）= 端口的 128 bit 全局地址，形如 `fe80::...`，本质是把 IP 地址映射成 IB 地址：RoCEv2 下就是用 GID 找到对端（`show_gids` 可看每个端口的 GID 表，一个口可能有多条，对应 RoCEv1/v2、VLAN、IPv4/IPv6 不同组合）。**建 QP 时选错 GID（如选了 RoCEv1 或 IPv6 的条目）= 包发不出去或走到不通的网络**，是 RoCE 只通一半的典型原因。

```mermaid
flowchart LR
    subgraph A["主机 A"]
        AP["应用 / verbs"] --> SQ["SQ 发送队列"]
        RQ["RQ 接收队列"] --> AP
        SQ --> CA["网卡 HCA"]
        CA --> RQ
    end
    subgraph B["主机 B"]
        CB["网卡 HCA"] --> RQ2["RQ 接收队列"]
        SQ2["SQ 发送队列"] --> CB
        RQ2 --> AP2["应用 / verbs"]
        AP2 --> SQ2
    end
    CA -->|链路| CB
    CB -->|链路| CA
```

### 关键性质

| 项 | 说明 |
|---|---|
| 谁干活 | 应用只把 WQE（工作请求）挂到 SQ 就返回；**网卡自己 DMA 收发**，CPU 不参与数据搬运 |
| 方向 | SQ 发、RQ 收；一次 send 需要对端 RQ 里有已 post 的 recv buffer |
| 类型 | **RC**（可靠连接，最常用，一对一、保证顺序不丢）/ **UC**（不可靠连接）/ **UD**（不可靠数据报，一对多） |
| 状态机 | `RESET → INIT → RTR → RTS`，只有 **RTS** 状态能真正收发数据 |
| 语义 | WRITE / READ（单边，对端无感知，可 RDMA 直写显存）+ SEND / RECV（双边，对端要 post buffer） |

### 与本文主链路的关系

QP 是**优先级参数的落脚点**：建 QP 时（`ibv_create_qp` / NCCL 内部）把 **TOS/DSCP 写进该 QP 的地址句柄**，此后这个 QP 发出的所有包都用这个优先级。所以：

```
QP (携带 DSCP)  →  网卡 TC 表  →  PFC 优先级
```

**同一台机器上不同业务的 QP 可能带不同 DSCP**（例如存储流量 best effort、推理 KV 流量高优先级），这也是为什么第一步要查 `NCCL_IB_TC` / `UCX_TOS` 到底把这个值写进了哪个 QP。

### 调优视角：QP 数量与状态

- **QP 数量**：NCCL 默认 `NCCL_IB_QPS_PER_CONNECTION=1`，可调到 4/8 提升单连接带宽（多队列并行，也更容易压满链路）；sglang 的 KV 传输（Mooncake / NIXL）同样按连接建 QP。
- **QP 数过多**：网卡 QP 缓存（`mlxconfig`/`QP` context）耗尽、内存占用升高，报 `Failed to create QP`。
- **QP 状态异常**：`local QP operation err`、`IB timeout`、`transport retry exceeded` 基本都是 QP 被置为 ERROR 状态 —— 常见诱因就是**丢包**（即 PFC 没生效）或 MTU 不一致。
  - **MTU** = 单个 RDMA 包的最大载荷（不含头），RoCE 常用 `1024` 或 `4096`。两端 QP 协商的 MTU **必须一致**，否则报文被丢、QP 直接进 ERROR；同时全链路（网卡、交换机、对端）都要能承载，否则大包被分片或丢弃，带宽大打折扣。
- 排查工具：`ibv_devinfo -v`（设备能力）、`ibv_rc_pingpong -d mlx5_1`（链路连通性）、交换机侧 `ibdiagnet` 看 QP/端口错误计数。

> 一句话：**QP 是"谁在通信、用什么优先级通信"的载体**；包丢不丢由 TC/PFC 决定，但"用哪个优先级"是在建 QP 时定下的。

## 三、PFC（Priority Flow Control）是什么

**PFC = 基于优先级的流控**，IEEE 802.1Qbb 定义。

- 传统以太网是"尽力而为"：端口队列满了就丢包。
- PFC 让接收端在某个**优先级**的队列快满时，向对端发 **PAUSE 帧**（只暂停该优先级，其他优先级不受影响），对端暂停发送、等恢复再发。
- 效果：该优先级上不再丢包 → 链路"无损"，RDMA 的重传机制不必被触发。

```
发送端 ──── 大流量 ────▶ 交换机/接收端
                          │ 队列水位超阈值
       ◀──── PAUSE(prio=3) ┘
       暂停 prio 3 的发送，prio 0/1/2 继续
```

要点：

| 项 | 说明 |
|---|---|
| 粒度 | 按优先级（0~7），不是整口暂停（那是老式 802.3x PAUSE） |
| 前提 | 全链路每一跳的**同一优先级**都要开启 PFC，一跳没开即失效 |
| 代价 | 可能引发 HOL 阻塞、PFC 风暴、死锁；需配合 ECN 使用更稳 |
| 依赖 | 0 层优先级配置：即本文件第一部分那条链路 |

所以"确认 DSCP/TC/优先级取值"是 PFC 生效的**前置条件**；PFC 生效又是 RoCE 无损的前提。三者是同一条链上的不同环节（QP 定优先级 → 网卡/交换机按优先级做流控）。

## 四、常见症状与对照命令

症状（常与"配置看着都对，就是跑不满"同时出现）：

- 吞吐抖动、KV 传输变慢、PD 分离 TTFT 飙高
- `dmesg` 出现 `mlx5_core ... miss on ...`、`IB timeout`、`local QP operation err`
- 计数器 `port_xmit_discards` / `rx_discards` 上涨

```bash
# 网卡侧完整 QoS 视图：PFC 使能位、trust mode、DSCP 优先级表
mlnx_qos -i enp1s0f1

# IB 设备名与 netdev 的对应
ls /sys/class/infiniband/mlx5_1/device/net/

# RoCE 版本 / GID（GID = 端口 128bit 全局地址，RoCEv2 靠它找对端）
cma_roce_mode -d mlx5_1 -p 1 -m
show_gids

# IB 环境交换机侧：SL→VL 映射与丢包计数
iblinkinfo
ibdiagnet --sl 3
```

典型约定：`NCCL_IB_TC=106`（= DSCP 26）、`NCCL_IB_SL=3`，交换机对应队列开 PFC。若 sysfs 读到 `0`（默认），说明未做优先级配置，大流量下 PFC 基本未起作用。

## 五、注意事项

- `tc/<n>/traffic_class` 与 `dscp_ecn` 是**可写**的；先读确认，勿直接 `echo` 修改 —— 会影响同机所有 RoCE 流量（含存储），配错可能"改完更慢"或整口静默丢包。
- 修改 QoS 建议用 `mlnx_qos` + 驱动参数持久化。
- 本文为链路与原理梳理，省略 RoCEv2 的 GID / ECN 细节及交换机厂商差异；实际排查以 `mlnx_qos -i <if>` 与交换机配置输出为准。

## 六、补充疑问解答

### Q1：网卡与网口是什么关系？

一句话：**一块物理网卡（芯片）上可以有多个「口（port）」；每个口在系统里同时暴露两个身份 —— 一个 netdev（以太网侧）和一个 IB device（verbs/RDMA 侧）**。

```
物理卡 ConnectX-x（一张 HCA / 一块芯片）
  ├─ PCI function 0000:3b:00.0  →  port 1
  │     ├─ netdev    : enp59s0f0      ← ifconfig / ping 看到的名字
  │     └─ IB device : mlx5_0         ← verbs / NCCL / ibv_* 用的名字
  └─ PCI function 0000:3b:00.1  →  port 2
        ├─ netdev    : enp59s0f1
        └─ IB device : mlx5_1         ← 你查 tc/traffic_class 的就是这个
```

要点：

| 项 | 说明 |
|---|---|
| 粒度 | RDMA 是**按 port** 的：一个 port 一个 IB device，一套 GID、一套 TC/PFC 配置 |
| `mlx5_N` 编号 | 由驱动 probe 顺序决定，**不保证**等于物理口顺序，也不保证跨机器一致；换机器/换卡后要重新确认 |
| 多形态 | PF、VF（SR-IOV）、Subfunction（SF）、bond 都会各出一个 IB device，于是 `mlx5_0..mlx5_15` 很常见 |
| 关键含义 | `NCCL_IB_HCA`、UCX 的 `MLX5_*`、Mooncake/NIXL 选的都是 **IB device 名**；而 `mlnx_qos`、`ethtool`、PFC 配置用的是 **netdev 名**。两者搞混 → 「配了但没生效」 |

查对应关系：

```bash
ibdev2netdev -v                       # 一张表：IB device ↔ netdev ↔ 端口状态
ls /sys/class/infiniband/mlx5_1/device/net/   # 反查：mlx5_1 对应哪个 netdev
ls /sys/class/net/enp59s0f1/device/infiniband/ # 正查：netdev 对应哪个 IB device
ethtool -i enp59s0f1                  # 看驱动 / PCI BDF
lspci -s 3b:00.0 -vv | grep -i mlx       # 看物理卡与链路速率
```

### Q2：一个完整的 RoCE 包，从发送端到接收端经过哪些步骤？

以 RoCEv2 + RC（可靠连接）+ RDMA WRITE 为例（sglang 的 KV 直写、NCCL 大包都是这条路）：

```mermaid
sequenceDiagram
    participant APP as 应用 verbs
    participant NIC1 as 发送网卡
    participant SW as 交换机
    participant NIC2 as 接收网卡
    participant MEM as 接收端内存显存

    Note over APP,NIC2: 建链阶段（仅一次）
    APP->>NIC1: ibv_create_qp → QP 进入 RTS，选定 GID / TOS(DSCP)
    APP-->>NIC2: 交换 QPN + GID + rkey（带外，如 TCP/控制通道）

    Note over APP,MEM: 数据阶段（每个请求）
    APP->>NIC1: ibv_reg_mr 注册内存(pin) → lkey/rkey
    APP->>NIC1: post_send(WRITE) → WQE 入 SQ + 敲门铃
    NIC1->>NIC1: 硬件读 WQE，查 lkey 做地址转换
    NIC1->>NIC1: DMA 读源内存 → 组 BTH(含 QPN/PSN) + RETH(rkey/远端地址)
    NIC1->>NIC1: 套 UDP/IP 头（dport 4791，TOS=DSCP）→ 按 TC 表标记 PCP
    NIC1->>SW: 以太帧发出（可选 VLAN tag）
    SW->>SW: 按 DSCP 查出口队列；拥塞时 ECN 打 CE 标记 / 发 PFC PAUSE
    SW->>NIC2: 转发到目的口
    NIC2->>NIC2: 校验 ICRC / 按 QPN 找到 QP / 检查 PSN 连续性
    NIC2->>MEM: DMA 直接写入目标地址（无需对端 CPU 参与）
    NIC2->>NIC1: 回 ACK（RC 模式，可能聚合）
    NIC1->>APP: SQ 完成 → CQE 入 CQ
    APP->>APP: poll_cq 拿到完成，可复用 buffer
```

分步文字版：

1. **建链（一次）**：创建 QP，状态推到 `RTS`；此时定下 **GID（走哪个口、RoCE 版本）**和 **TOS/DSCP（优先级）**。双方交换 QPN + GID + rkey。
2. **注册内存**：`ibv_reg_mr` 把 buffer pin 住并拿到 `lkey`（本地）/`rkey`（对端可用），后续网卡必须靠它才知道「哪个虚拟地址对应哪块物理内存」。GPU 场景下这块就是 HBM（GPUDirect RDMA），网卡直接 DMA 显存，**不过 CPU / 不拷到 host 内存** —— 这是 sglang KV 传输快的根本原因。
3. **提交请求**：应用 `post_send` 写一个 WQE 到 SQ 并敲门铃（doorbell 写 UAR），**立即返回**，不阻塞。
4. **网卡组包（硬件，无 CPU 参与）**：读 WQE → 用 lkey 做地址转换 → DMA 读源数据 → 加传输头 **BTH**（含 QPN、PSN 序号）+ 操作头 **RETH**（远端地址 + rkey）→ 再套 **UDP/IP**（RoCEv2 固定 dport 4791，TOS 就是前面那个 DSCP）。
5. **按优先级发出**：网卡按 TC 映射表把包标上 802.1p 优先级（PCP），送进对应队列发出；此队列的 PFC 是否开启，决定了后面会不会丢。
6. **交换机转发**：逐跳按 DSCP 查出口队列；拥塞时队列打 **ECN（CE）** 标记，或对开启 PFC 的优先级发 **PAUSE**。
7. **接收网卡处理**：校验 → 按 **QPN** 找到目标 QP → 检查 **PSN** 是否连续（乱序则缓存等补齐，缺包则 NAK 请求重传）→ 按 RETH 里的地址 **DMA 直写**目标内存/显存。
8. **回 ACK**：RC 模式下接收端回 ACK（可聚合），发送端据此释放 SQ 条目、生成 **CQE** 到 CQ。
9. **应用确认**：`poll_cq` 拿到完成事件 → 这块 buffer 可以安全复用。
10. **出错时**：丢包 → 超时 → 重传（`retry_cnt`）；超过 `transport retry exceeded` → QP 进 ERROR，应用侧看到 `local QP operation err`。**而丢包的第一嫌疑仍是第 5、6 步的优先级/PFC 没对齐。**

> 与本文主链路的关系：第 1 步定优先级，第 5 步按优先级发包，第 6 步按优先级流控 —— 全对上了，第 10 步的报错就不会出现。

### Q3：同一个网口，为什么 RDMA 侧带宽比以太网侧大？

**先搅清一个误区：物理带宽是同一个，RDMA 不会凭空变宽。** 一个 400G 口，以太侧和 RDMA 侧跑的是同一块芯片、同一个 SERDES，`ibstat` 里的 rate 和 `ethtool` 里的 speed 是同一个数。

差别在 **“能不能把线速真正跑满”**：以太侧是「物理 400G，实际能到多少看 CPU」；RDMA 侧是「剔除软件开销，让线速成为瓶颈」。

```
以太 TCP 路径（内核协议栈）
  应用 → syscall → 内核 TCP/IP → skb 分配 → 内存拷贝 → 驱动 → 网卡
         ↑ 上下文切换  ↑ 协议处理  ↑ 至少两次拷贝  ↑ 中断/软中断

RDMA 路径（内核旁路）
  应用 → 写 WQE + 敲门铃 ────────▶ 网卡直接 DMA 读内存 → 发出
         ↑ 一条 MMIO 指令，无 syscall、无拷贝、无中断
```

具体差在五个地方：

| 开销项 | 以太 TCP | RoCE (RDMA) |
|---|---|---|
| **内核旁路** | 每包 syscall / 软中断 / 上下文切换 | 用户态写 doorbell，**完全不进内核** |
| **拷贝次数** | 用户 → 内核 skb → 网卡（≥ 2 次） | **0 次**，网卡直接 DMA 用户 buffer |
| **内存注册** | 页表随包查，page fault 风险 | 提前 `ibv_reg_mr` pin 住，硬件用 lkey 直接转地址 |
| **协议开销** | TCP 握手/窗口/ACK 处理/SACK/拥塞控制，每包几十字节 + CPU 计算 | RoCEv2 只多一层薄头（BTH 12B + RETH 16B + UDP/IP），**可靠性交给硬件（PSN/ACK）+ 链路 PFC/ECN** |
| **单流上限** | 受单核处理能力 + RTT + 窗口限制，**单流很难跑满高带宽口** | 硬件多队列多 QP 并行，单 QP 就能逼近线速 |

**数量级参考**（400G 口，具体值强依赖 CPU 型号/核数/包大小，仅示意）：

| 场景 | 可达带宽 | CPU 占用 |
|---|---|---|
| 内核 TCP 单流 | 几十 ~ 一百多 Gb/s | 1~2 核跑满 |
| 内核 TCP 多流（调优后） | 二三百 Gb/s | **多核全部打满** |
| RoCE 单 QP | 三百 Gb/s 以上 | 一个核跑满即可 |

**对 sglang 最要紧的一点**：大包（4KB MTU）下这五个差异几乎就是「能否跑满」的分界线，而跨机 KV 传输、TP/EP all-to-all 恰好都是大包、持续、对 CPU 敏感 —— 用 TCP 就等于把 GPU 等待时间花在 CPU 拷数据上。

还有一层 RDMA 特有的：**GPUDirect RDMA** —— 网卡通过 PCIe P2P 直接读写 GPU 显存（HBM），数据不落 host 内存；以太侧就算用上 `io_uring`/`AF_XDP`、`sendfile`，也必须过 CPU 搬运。这是 Mooncake / NIXL 这类 KV 传输层必须用 RDMA 的根本原因。

> 补充：以太侧的极限也能很高 —— DPDK、AF_XDP、io_uring、内核 TCP 调优（`GRO`/`TSO`/`RSS`/大 MTU）能把 TCP 推到接近线速，但代价是大量 CPU 核和复杂调优；RDMA 是「生来就这么快」。反过来说，如果 RDMA 侧的带宽反而比 TCP 低，那就是本文前五节说的优先级/PFC/GID/MTU 问题，不是 RDMA 本身不行。

### Q4：GPUDirect RDMA 里“网卡通过 PCIe P2P 直接读写 GPU 显存”到底是什么意思？

「PCIe P2P」很容易误解为“绕过 PCIe”，其实**恰恰相反：数据仍然走 PCIe 总线，只是少走一段路、少一次搬运，且 CPU 完全不碰数据。**

**关键背景**：GPU 和网卡是同一块主板上的**两个 PCIe 端点**。显存（HBM）里的数据要发出去，物理链路只能是「网卡通过 PCIe 总线去读那块内存」。区别在于：那块内存在哪、谁去搬。

```
传统路径（不用 GPUDirect）
  GPU HBM ──PCIe──▶ Host DRAM ──PCIe──▶ 网卡 ──▶ 网络
           拷贝①(CPU/引擎发起)  拷贝②(DMA)
  数据穿过 PCIe 两次，占 host 内存带宽，还要 CPU 参与调度

GPUDirect RDMA（PCIe P2P）
  GPU HBM ────────PCIe───────▶ 网卡 ──▶ 网络
           一次 DMA 读，CPU 只在建链时登记地址
  数据穿过 PCIe 一次，不占 host 内存，不需要 CPU 参与
```

所以 **P2P（peer-to-peer）** = 两个 PCIe 端点（网卡 ↔ GPU）之间直接做 DMA，**不经过 CPU、也不落户 host 内存**。发起方仍是网卡（它是 bus master），只是 DMA 的目标地址被翻译成了 GPU 显存的物理地址。

#### 软件上是怎么“让网卡认路”的

1. 应用用 `cudaMalloc` 拿到显存指针；
2. 把该指针交给 `ibv_reg_mr` 注册 —— 内核里 NVIDIA 驱动（`nvidia-peermem` 或较新的 **dma-buf** 导出）把 GPU 显存的物理页**钉住并导出**；
3. 网卡驱动拿到这份地址映射，从此这块显存对网卡而言就是“合法可 DMA 的目标”；
4. 之后 `RDMA WRITE` 的 RETH 里填的就是这个 GPU 虚拟地址，**对端网卡直接写进你的 HBM**。

```mermaid
flowchart LR
    subgraph GPU["GPU"]
        HBM[("HBM 显存")]
    end
    subgraph KERN["内核驱动"]
        PM["nvidia-peermem / dma-buf"]
        NICD["mlx5 驱动"]
    end
    subgraph NIC["网卡"]
        DMA["DMA 引擎"]
    end
    APP["应用<br/>cudaMalloc → ibv_reg_mr"] --> PM
    PM -->|pin 并导出物理页| NICD
    NICD -->|地址映射| DMA
    HBM -->|PCIe P2P| DMA
    DMA -->|PCIe P2P| HBM
    DMA --> NET((网络))
```

> ⚠️ 兼容性坑：不满足前提条件（PCIe ACS / IOMMU 配置、拓扑距离）时，很多库**不会报错，而是静默 fallback 到 host 中转** —— 这正是性能腰截的主要原因。诊断时不是看能不能通，而是看有没有走到 P2P。

这也是 sglang 里 Mooncake / NIXL-CUDA 为何要预分配、缓存 MR 的原因：`ibv_reg_mr` 对显存很贵（要 pin + 建映射，还有 GPU MMU 地址转换开销），不能每个请求注册一次。

#### 为什么对跨机 KV 传输重要

Prefill 的 KV cache 本来就在 GPU 显存里。如果走 TCP，或走“没生效 P2P 的 RDMA”：

```
GPU → host DRAM → 网卡 → 网络 → 网卡 → host DRAM → GPU
```

每个 token 的 KV 都要搬两次、占两份 host 内存带宽，还要和计算抢 CPU 核 —— decode 侧就在干等。P2P 路径下是：

```
GPU → 网卡 → 网络 → 网卡 → GPU
```

**GPU 显存直通网络**，CPU 只在建链与注册时露个面。

验证 GPUDirect 是否真的生效：

```bash
# 1. 看网卡是否能识别 GPU 显存（经典工具）
/usr/local/cuda/gds/tools/gdscheck 2>/dev/null || lsmod | grep -E 'nvidia_peermem|nv_peer_mem'

# 2. 拓扑：GPU 与网卡是否在同一 PCIe switch / 同一 NUMA
nvidia-smi topo -m          # 看 GPU↔NIC 是 PIX / PXB / SYS / NODE

# 3. 实测：显存直发（应看到接近线速，且 host 内存带宽不涨）
ib_write_bw -d mlx5_1 --use_cuda=0 -F <peer>        # 旧版参数
# 新版 perftest 用 CUDA buffer 方式，具体参数以本机 perftest 版本为准
```

> `nvidia-smi topo -m` 里 GPU 与网卡标记为 **PIX / PXB** 才是性价比高的 P2P 路径；显示 **SYS** 表示要跑过跨 socket 的 QPI/UPI 链路，P2P 可能不通或很慢。

### Q5：服务器内部 CPU/GPU/网卡都走 PCIe 吗？“南北向”具体指什么？

#### 一、不是全部走 PCIe

PCIe 只覆盖“CPU ↔ 外设”这一类。链路类型按对端不同而不同：

| 连接 | 实际总线/链路 | 备注 |
|---|---|---|
| CPU ↔ 内存 | **DDR** 内存通道 | 不经过 PCIe |
| CPU ↔ CPU（双路/四路） | **UPI / Infinity Fabric**（AMD） | 不是 PCIe，带宽远高于 PCIe |
| CPU ↔ GPU | **PCIe**（x16 Gen4/Gen5） | 每卡一根，CPU 根复合体直连 |
| GPU ↔ GPU（同机多卡） | **NVLink / NVSwitch** | 不是 PCIe；单卡带宽是 x16 PCIe 的数倍 |
| GPU ↔ 网卡（P2P） | **PCIe**（部分平台为 NVLink，如 GB200） | 即 Q4 讲的 GPUDirect 通路 |
| 网卡 ↔ CPU | **PCIe** | RDMA 走这里；走 P2P 时数据可绕开 CPU |
| NVMe SSD | **PCIe**（直连 CPU 或经 PCH） | |
| USB / SATA / 串口 / 管理口 | 挂在 **PCH（芯片组）** 下 | PCH 自己再经一条 PCIe 上行链路接 CPU，**带宽共享** |
| BMC（带外管理） | LPC/eSPI/SMBus + 独立网口 | 与主机 OS 基本隔离 |

```mermaid
flowchart TB
    CPU["CPU 0<br/>根复合体 Root Complex"]
    CPU2["CPU 1（双路）"]
    MEM[("DDR 内存")]
    PCH["PCH 芯片组"]
    SW["PCIe Switch"]
    GPU0["GPU 0"]
    GPU1["GPU 1"]
    NIC["网卡"]
    NVME["NVMe SSD"]
    USB["USB / SATA / BMC"]

    CPU --- MEM
    CPU -->|UPI / Infinity Fabric| CPU2
    CPU2 -->|UPI / Infinity Fabric| CPU
    CPU -->|PCIe x16 直连| GPU0
    CPU -->|PCIe x16 直连| NIC
    CPU -->|PCIe 上行 通常 x4| PCH
    PCH --> NVME2["NVMe"]
    PCH --> USB
    GPU0 ---|NVLink| GPU1
    CPU -->|PCIe| SW
    SW --> GPU0b["GPU 0/1（视拓扑）"]
```

两个容易踩的点：

1. **“直连 CPU” vs “经 PCH”**：同为 PCIe，带宽可能差 10 倍以上。x16 Gen5 直连约 128 GB/s，而 PCH 上行常常只有 x4 Gen4（约 8 GB/s），还要和 USB/SATA/管理网口共享。**网卡、GPU 一定要确认插在 CPU 直连的槽位。**
2. **PCIe Switch**：多卡机器里 GPU/网卡常挂在一颗 PCIe Switch 下。同一 switch 内 P2P 只走 1 跳；跨 root complex 要上到 CPU 再下来（NUMA 距离变大）——这正是 `nvidia-smi topo -m` 里 **PIX / PXB / SYS** 的区别。

#### 二、“南北向 / 东西向”有两套语境

**语境 A：数据中心网络**（AI 集群调优最常用）

```mermaid
flowchart TB
    U["用户 / 客户端（互联网）"] -->|南北向| LB["负载均衡 / API 网关"]
    LB -->|南北向| S1["推理服务器 A"]
    LB --> S2["推理服务器 B"]
    S1 -->|东西向 KV 传输| S2
    S2 -->|东西向 KV 传输| S1
    S1 -->|东西向| S3["推理服务器 C"]
    S3 -->|东西向| S1
```

- **南北向（North-South）**：集群与外部世界之间的流量。对 sglang 就是 **HTTP / OpenAI 兼容 API 的请求与响应** —— 包小、QPS 高、总带宽不大。
- **东西向（East-West）**：服务器之间、GPU 之间的横向流量。对 sglang 就是 **TP/EP 的 all-reduce、all-to-all，以及 PD 分离的 KV cache 传输** —— 包大、持续、带宽吃满。

**这就是为什么 PD 分离 / KV 传输必须走 RDMA 而不是普通以太**：它属于东西向，走的是“服务器之间”这条路；用 TCP 等于把东西向流量硬塞进南北向那套协议栈。

**语境 B：PCIe / SoC 内部**

- **北向（northbound / upstream）**：朝 CPU、内存、根复合体方向，即“往上游走”
- **南向（southbound / downstream）**：从 CPU 朝外设方向，即“往下游走”

沿用的是早年主板 **北桥**（接 CPU/内存/显卡）/**南桥**（接 USB/SATA/网卡）的叫法；如今北桥功能已并入 CPU，但方向词还在用。

#### 三、一句话区分

- 问“**流量从哪到哪**” → 南北向 = 进出集群，东西向 = 集群内部横向
- 问“**链路上游下游**” → 北向 = 朝 CPU，南向 = 朝外设
- 两者不冲突：同一块网卡上，接收用户请求是南北向、转发 KV 给别的节点是东西向，而这两类流量在 PCIe 上走的是同一条链路。

### Q6：TC 到 802.1p 的映射是在网卡还是交换机做的？

**两边都做，但是同一张表的两份拷贝，方向相反；而写进帧里的 802.1p（PCP）是主机网卡干的。**

#### 分工

```mermaid
flowchart TB
    subgraph HOST["主机网卡（发送端）—— 决定帧带什么优先级"]
        QP["QP 里的 TOS / DSCP"] --> D2P["dscp2prio 表<br/>trust mode = dscp 时生效"]
        D2P --> PRI["内部 priority 0~7"]
        PRI --> P2T["prio_tc 表"]
        P2T --> TC["TC → 发送队列"]
        P2T --> TAG["若帧打 VLAN tag<br/>把 PCP 写进 tag 的 3 bit"]
    end
    subgraph SW["交换机 —— 决定进哪个队列、要不要 PFC"]
        IN["收到帧：看 PCP<br/>或 trust dscp 时看 DSCP"] --> STC["交换机自己的<br/>DSCP/PCP → TC 表"]
        STC --> Q["出口队列"]
        Q --> PFC["该队列的 PFC 使能位"]
    end
    TAG --> IN
```

**关键点：802.1p（PCP）是帧里的字段，由发送端网卡填，交换机只是读它。** 所以“TC → 802.1p 映射”这个动作发生在**主机网卡**上。

#### 主机侧的配置入口

| 表 | 配置命令 | 含义 |
|---|---|---|
| `dscp2prio` | `mlnx_qos -i <if> --dscp2prio ...` | DSCP → 内部 priority（trust mode 为 dscp 时生效） |
| `prio_tc` | `mlnx_qos -i <if> --prio_tc` | 802.1p priority(0~7) → TC(0~7) |
| trust mode | `mlnx_qos -i <if> --trust dscp\|pcp` | 到底信 DSCP 还是信 PCP |
| PFC 使能 | `mlnx_qos -i <if> --pfc 0,0,0,1,0,0,0,0` | 哪个 priority 开 PFC |
| QP 的 TOS | `NCCL_IB_TC` / `cma_roce_tos` | 建 QP 时写进包的 DSCP |

以上最终都落到网卡硬件寄存器；前面查的 `/sys/class/infiniband/mlx5_1/tc/<n>/traffic_class` 就是这套表在驱动侧的只读视图。

#### 容易混的两件事

1. **没打 VLAN tag 的帧里没有 PCP**。此时交换机只能靠 **trust dscp**（看 IP 头 TOS）分队列。所以“RoCE 无损”的两种典型配法：
   - 打 tag（如 VLAN 100），由 PCP 承载优先级，交换机 trust pcp；
   - 不打 tag，交换机 trust dscp，直接按 DSCP 分队列。
2. **DCBX 可以自动协商**（LLDP 把主机侧 prio_tc / PFC 配置推给交换机），但生产上多数是主机与交换机**两侧静态手工配一致** —— 自动协商出问题极难排查。

#### 一句话

- **主机网卡**：DSCP → priority → TC → 队列，并把 PCP 写进帧；
- **交换机**：读 PCP（或 DSCP）→ 自己的 TC → 出口队列 → PFC；
- 两边的表**必须一致**，不一致就是“优先级配了，流量却跑到 best-effort 队列”。

### Q7：priority 0~7 是数值越小优先级越高吗？

**不是。802.1p 的 PCP 是“数值越大优先级越高”：7 最高，0 最低（0 也是默认的 best-effort）。**

#### 依据

- PCP 是 VLAN tag 里 3 bit 字段，取值 0~7，语义完全按数值排序；
- 交换机默认的 **strict priority（SP）** 调度：队列 7 空了才发 6，6 空了才发 5……所以 7 最优先、0 最后；
- 实际交换机常用 **ETS / 混合调度**（如 7 严格优先 + 其余按权重 25/25/25/25），此时数值仍表示优先级高低，但出口带宽会按权重分配。

#### 常规约定（RoCE 场景）

| PCP | DSCP | 典型用途 |
|---|---|---|
| 7 | 56 (CS7) | 网络控制协议（STP/BGP），**别放业务流量** |
| 6 | 48 (CS6) | 控制面 |
| 5 | 46 (EF) | 低延迟业务 |
| **3** | **26 (AF31)** | **RoCE 最常用**（NVIDIA 推荐 `NCCL_IB_TC=106` → DSCP 26 → priority 3） |
| 2 / 1 | 18 / 10 | 一般业务 |
| 0 | 0 | best-effort，默认 |

#### 两个实践上的注意

1. **别把 RoCE 放到 7**：7 常留给控制协议；且 strict priority 下高优先级队列会把低优先级饿死（starvation），配错会连带管理面出问题。
2. **数值只是“排序”，实际行为看调度器配置**：交换机给每个队列分配的带宽/缓冲、以及是否开 PFC，才是决定因素；同一 priority 在不同厂商设备上的默认队列可能不同。

> 易错点：这与 DSCP 的“数值大 = 优先级高”不完全等价 —— DSCP 里 46(EF) 高于 26(AF31) 是**约定俗成**的排队惯例，而 802.1p 的 PCP 是**协议层面**就按数值排序。

#### 和前面几问串起来

```
应用定 DSCP（Q1）
  → 网卡查 dscp2prio 表得到 priority，PCP 写进帧（Q6）
  → 交换机按 PCP/DSCP 进队列，数值大的先发（本题）
  → 该队列开了 PFC 就不丢包（Q3）
```

### Q8：TC 的 0~7 与 priority 0~7 对应吗？

**默认 1:1 对应，但它们是两个不同层的概念，对应关系是配置出来的，不是天生的。**

链路上其实有三层“优先级”名词，容易混：

| 概念 | 取值 | 在哪 |
|---|---|---|
| **802.1p priority / PCP** | 0~7 | 帧的 VLAN tag 里（3 bit），**数值大 = 优先** |
| **以太网 TC（traffic class）** | 通常 0~7 | 交换机/网卡内部的转发队列 |
| **IB SL（service level）** | 0~15 | IB 传输层，映射到 VL；`NCCL_IB_SL` 指的是这个 |

- `/sys/class/infiniband/mlx5_1/tc/<n>/` 里的 `n` 是**以太网侧的 TC 索引（0~7）**，即网卡内部的 8 个转发队列编号 —— **它是“TC 视角”，不是 PCP**（两者区别见下一节）；
- `mlnx_qos -i <if> --prio_tc` 定义 **PCP(0~7) → TC(0~7)** 这张表：默认常是 `0,1,2,3,4,5,6,7`（1:1），但可以配成 `0,0,0,3,3,3,0,0`（多个 priority 挤进同一 TC）；
- **IB 的 SL 0~15 是另一套**，只对 InfiniBand 网络有意义；RoCEv2 走 UDP/IP，实际靠 DSCP/PCP，`NCCL_IB_SL` 在 RoCE 环境下基本不起决定作用。

#### 别把 PCP 和 TC 当成同一层

上一问的「PCP / DSCP」表里那一列是 **PCP**；sysfs 路径里的 `n` 是 **TC 索引**。**它们只是默认配置下数值巧合相等**，这才是最容易看混的地方。

| | PCP / 802.1p priority | TC 索引（traffic class） |
|---|---|---|
| 在哪 | 帧的 VLAN tag 里（3 bit 字段） | 网卡/交换机内部的队列编号 |
| 作用 | 线上“优先级标记”，给对端和交换机看 | 本机内部“走哪个队列、用哪块缓冲” |
| 谁产生 | 发送端网卡按配置写进帧 | 网卡按 `prio_tc` 表把 PCP 映射过来 |

一个比喻：**PCP 是快递面单上盖的“加急”红章，TC 是分拣中心内部的通道编号。** 红章等级和通道号可以一一对应，也可以多个等级共用同一个通道。

```mermaid
flowchart LR
    A["帧里的 PCP<br/>0~7"] -->|"prio_tc 表<br/>可恒等也可重映射"| B["内部 TC<br/>0~7"]
    B --> C["发送队列 / 缓冲区"]
    A -.->|"交换机侧同样再查一次表"| D["交换机内部 TC"]
    D --> E["交换机出口队列 / PFC"]
```

默认恒等映射时数值恰好相同：

```
prio_tc = 0,1,2,3,4,5,6,7     # mlnx_qos 默认
PCP 3  →  TC 3                 # 数值相同，纯属巧合
```

一旦被改成非恒等：

```
prio_tc = 0,0,0,3,3,3,0,0
PCP 2  →  TC 0
PCP 3  →  TC 3
PCP 5  →  TC 3                 # 三个 PCP 挤进同一个 TC
```

此时 **PCP 2/3/5 共享同一个 TC 的队列与缓冲**，行为与恒等映射完全不同，数值也对不上了。

#### 实际影响（排查时最关键的三点）

1. **PFC 是按 priority 配的**（`mlnx_qos --pfc 0,0,0,1,0,0,0,0` 是 8 个 priority 的位图），但**最终落在映射后的那个 TC 队列上**。“给 priority 3 开 PFC”与你以为的“第 3 个队列”，只有在恒等映射时才一致。
2. **sysfs 的 8 个目录是 TC 视角**：每个 TC 有自己的 PFC 状态、缓冲区、丢弃计数；PCP 视角的配置在 `mlnx_qos` 输出里，不在这条路径下。
3. **排查顺序**：`mlnx_qos -i <if>` 看 `prio_tc`（PCP→TC）→ sysfs 看 per-TC 状态（TC→队列）→ 交换机侧按 PCP/DSCP 分队列。

#### 一次确认清楚

```bash
mlnx_qos -i <if>        # 看 prio_tc 与 pfc 位图，确认 PCP→TC 是否恒等
for i in 0 1 2 3 4 5 6 7; do
  echo "TC $i: $(cat /sys/class/infiniband/mlx5_1/tc/$i/traffic_class 2>/dev/null)"
done
```

两边数字对不上，就说明存在重映射。

> 提醒：**不能假设 priority 3 一定进 TC 3** —— 映射可被改写，必须查表。

### Q9：ib p2p 打流 + NCCL all-reduce 带宽正常，能认为 TC/PFC 正常吗？

**不能这么推断。** 这两个测试覆盖的范围比想象中窄得多：

#### 1. 你测的优先级可能根本不是推理流量的优先级

`ib_write_bw` 默认 **TOS/DSCP = 0（best effort）**。best-effort 流跑得好，只说明“TC 0 没被丢”，与推理流量用的 DSCP 26 / priority 3 **是两套队列**。

```bash
ib_write_bw --tos=106 -d mlx5_1 -F <peer>   # 必须带业务一致的 TOS
```

#### 2. PFC 不拥塞就不触发，等于没被测到

PFC 只在拥塞时发 PAUSE。单流、短时、两两对打，链路根本不拥塞 → PFC 一次都没触发 → 测的是“没超载”，不是“PFC 生效”。真正的压力场景是 **incast（多打一）** 和 **oversubscription（收敛比 > 1）**。

#### 3. 计数器才是证据，带宽只是结果

```bash
# 每优先级 PAUSE 是否真的在发（PFC 生效的直接证据）
ethtool -S <if> | grep -iE 'pause|prio.*discard'
mlnx_perf -i <if>            # 实时看 per-priority pause/discard
cat /sys/class/infiniband/mlx5_1/ports/1/counters/port_rcv_errors
cat /sys/class/infiniband/mlx5_1/ports/1/hw_counters/*discard* 2>/dev/null

# 交换机侧（Cisco NX-OS 形式）
show interface Ethernet1/1 priority-flow-control
show queuing interface Ethernet1/1
```

拥塞下 **PFC 计数不涨**，说明流量压根没进无损队列（优先级映射错），只是恰好没丢包。

#### 4. all-reduce 正常 ≠ KV 传输正常

这是 sglang 场景最实际的一条：

| 维度 | NCCL all-reduce | PD 分离 KV 传输 |
|---|---|---|
| 走哪块网卡 | `NCCL_IB_HCA` 指定 | Mooncake/NIXL 自己选，**可能是另一个口** |
| DSCP / TOS | `NCCL_IB_TC` | 生产环境常年是**库默认值 0** |
| 流量模式 | 对称、规则 | prefill→decode 多打一，**incast 更严重** |
| 包大小 | NCCL 已调优 | 取决于 KV 块大小 |

所以“all-reduce 好好的，decode 就是慢”极常见 —— 不是矛盾。

#### 想真正下结论，至少做齐这 5 条

- [ ] **同 DSCP** 打流：`ib_write_bw --tos=106 -d <dev> -F <peer>`
- [ ] **incast 压测**：多个 prefill 同时打 1 个 decode，压到线速
- [ ] **per-priority PAUSE 计数在涨**（涨 = PFC 在工作）
- [ ] **Rx/Tx discard 为 0**
- [ ] **用 sglang 真实负载**：`NCCL_DEBUG=INFO` 查它实际用的 TOS/SL/网卡口，与 KV 传输库配置对齐

全部通过才算“TC/PFC 正常”；只有前两条通过而无 3、4 的证据，结论只能是“**目前没拥塞**”，而不是“**PFC 配对了**”。

