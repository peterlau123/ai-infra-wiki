---
tags: [type/blog, domain/communication]
created: 2026-12-09
source: 示意图由 Gemini 生成（"Collective Communication Primitives"）
---

# NCCL 基础通信原语（Collective Primitives）

一句话：集合通信就是「一组 GPU 按同一份规则交换数据」；NCCL 把这套规则固化成 **4 个集合原语 + 2 个点对点原语**，上层框架（DDP / FSDP / TP / EP / PD 分离）都是它们的组合。

![[nccl-collective-primitives.jpg]]

## 1. 四原语速查

| 原语 | 每卡输入 | 每卡输出 | 有归约？ | NCCL API |
|------|----------|----------|:--:|----------|
| **Broadcast** | root 持 1 份完整数据，其余为空 | 全体持有同一份 | ❌ | `ncclBcast` |
| **Reduce** | 各卡各 1 份完整数据 | 仅 root 拿到归约结果 | ✅ | `ncclReduce` |
| **AllGather** | 各卡各持 1/N 分片 | 每卡拿到 N 份拼接的完整结果 | ❌ | `ncclAllGather` |
| **ReduceScatter** | 各卡各 1 份完整数据 | 先归约、再按 rank 切片，每卡只留自己那 1/N | ✅ | `ncclReduceScatter` |
| **AllReduce** | 各卡各 1 份完整数据 | 每卡都拿到完整归约结果 | ✅ | `ncclAllReduce` |
| *(点对点)* Send / Recv | 单卡发 / 单卡收 | 点对点搬运，不参与集合语义 | ❌ | `ncclSend` / `ncclRecv` |

> 记法：**Gather 是「拼」，Scatter 是「切」，Reduce 是「算」**。All-* = 结果人人有份；不带 All 的 Reduce/Bcast = 只有 root 是终点/起点。

## 2. 原语之间的等价关系

```mermaid
graph LR
  AR["AllReduce<br/>人人拿到归约结果"] -->|等价于| RS["ReduceScatter<br/>先算再切"]
  RS --> AG["AllGather<br/>再拼回完整"]
  R["Reduce<br/>只有 root 拿结果"] -->|等价于| AR2["AllReduce + 只留 root"]
  AR --> AR2
  B["Broadcast<br/>root 广播"] -.->|对偶：一个出 / 其它进| R
```

工程意义：Ring AllReduce 就是 **ReduceScatter → AllGather** 两段流水，每卡搬运约 `2(N-1)/N × S`（S 为数据量），与卡数 N 弱相关——这是它比「参数服务器式 Reduce + Broadcast」省带宽的根本原因。

## 3. 谁在用哪个原语

| 场景 | 主用原语 | 说明 |
|------|----------|------|
| **DDP** 梯度同步 | AllReduce | 反向传播完，每卡对梯度做 sum |
| **ZeRO / FSDP** | ReduceScatter + AllGather | 梯度切分归约、前向再把参数拼回来 |
| **TP 张量并行** | AllReduce | 每个 Transformer 层 2 次（attn / MLP 后） |
| **序列并行** | AllGather + ReduceScatter | LayerNorm/attention 处对 seq 维交换 |
| **EP / MoE** | AllToAll（`ncclAllToAll`）+ Send/Recv | 按 token 路由到对应 expert |
| **PP 流水并行** | Send / Recv | 相邻 stage 点对点传激活值 |
| **PD 分离推理** | Send / Recv | KV Cache 跨实例搬运 |

## 4. 底层怎么跑

| 层次 | 机制 | 备注 |
|------|------|------|
| 算法 | Ring / Tree / CollNet / NVLS | 小包走 Tree 降延迟，大包走 Ring 吃满带宽 |
| 域内互联 | **NVLink**（P2P、NVLS 硬件归约） | 图中标注的 `NVLINK` 边 |
| 跨节点 | **RDMA / RoCE**、InfiniBand | 图中标注的 `RDMA` 边；QoS 链路见 [[RoCE-QoS-Chain]] |
| 语义 | 每个原语都是**异步**的，真实完成以 `cudaStream` 上后续同步为准 | 忘记同步是最常见的「数据不对」来源 |

## 5. 常见坑

| 现象 | 根因 | 排查 |
|------|------|------|
| 卡住不返回 / hang | 各 rank 调用顺序或 count 不一致 | 打开 `NCCL_DEBUG=INFO`，比对每个 rank 的调用序列 |
| Illegal memory access | `sendbuff` / `recvbuff` count 或 dtype 不匹配 | 检查 `datatype`、`count`、in-place 用法 |
| 结果偶发错误 | 没等通信完成就读 recvbuff | 检查 stream 顺序 / `cudaStreamSynchronize` |
| 带宽远低于线速 | 拓扑未对齐（跨 NUMA / 跨 leaf 交换机） | `NCCL_TOPO_DUMP_FILE` + `nvidia-smi topo -m` |
| root 指定不一致 | Broadcast/Reduce 的 `root` 各 rank 不同 | 统一 `root` 参数 |

## 6. 延伸

| 主题 | 笔记 |
|------|------|
| 集合通信算法论文 | [[Papers-Communication-MOC]]（Megatron-LM / ZeRO-DeepSpeed / FlashCommunicationV2） |
| RoCE 链路 QoS（DSCP → TC → PFC） | [[RoCE-QoS-Chain]] |
| 训练流量特征 | [[LLM-Training-Traffic-Patterns]] |
| 训练并行与 Context Parallel | [[Papers-Training-MOC]] |
