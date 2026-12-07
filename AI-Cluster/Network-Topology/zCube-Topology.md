---
aliases: [zCube, Z-Cube, ZCube拓扑]
created: 2026-07-04
tags: [network-topology, sigcomm2025, cost-effective]
papers: "[[zCube-SIGCOMM2025]]"
related: ["[[ATOP-System]]", "[[Rail-Optimized-Fat-Tree]]"]
---

# zCube Network Topology

> SIGCOMM 2025 论文 "From ATOP to zCube" 提出的新型高性价比网络拓扑

## 核心特性

| 特性 | 数值 |
|------|------|
| 网络直径 | `ZCube(n,2)=2`, `ZCube(n,3)=3`, `ZCube(n,4)=4` |
| 成本节省 | 比 ROFT 减少 **26%~46%** |
| 性能提升 | LLM训练速度提升 **3%~7%** |
| 容错性 | 单ToR故障仅影响 **2.8%** (vs ROFT 46.9%) |

## 构造原理

**递归定义**: `ZCube(n, k+1) = n × ZCube(n, k) + 新增交换机`

- Level-0 和 Level-(k-1) 交换机: 2端口
- 中间层交换机: 3端口 (非对称设计)

### 可扩展性示例

| 配置 | GPU数量 | 网络直径 |
|------|---------|---------|
| `ZCube(128, 2)` | 16,384 | 2 |
| `ZCube(42, 4)` | 3,111,696 | 4 |
| `ZCube(84, 3)-partial` | 592,704 | 4 |

## 与主流拓扑对比

### 性能对比 (16384 GPU, GPT-3 175B)

| 拓扑 | 迭代时间 | 成本 |
|------|---------|------|
| **zCube(128,2)** | 10.34s | $45.35M |
| HPN | 11.42s | $57.28M |
| Rail-only | 11.98s | $84.03M |
| ROFT | 15.70s | $76.38M |

### 网络直径对比

| 拓扑 | 最大跳数 |
|------|---------|
| **zCube(n, 2)** | 2 |
| Rail-only / HPN | 3 |
| Dragonfly | 4 |
| 3-layer ROFT | 5 |

## 关键洞察

### Rail-Aligned 流量特征

LLM训练跨服务器通信主要发生在**相同GPU索引**间：
- `GPU_2@Server_1 → GPU_2@Server_64`
- NCCL PXN 先通过 NVLink 转发到同索引GPU

### 低直径优势

PP流量：
- zCube: 仅需 2 跳
- ROFT/Rail-only/HPN: 需要 3~5 跳

### 非对称设计突破

传统拓扑偏好对称，但ATOP发现**非对称拓扑**可获得更好性价比。

## 真实测试验证

ByteDance 测试床 (16 GPU, 32×200GbE):
- All-reduce / All-to-all 性能 = ROFT
- 硬件成本降低 **25%**

## 相关链接

- [[ATOP-System]] - 发现zCube的自动优化系统
- [[LLM-Training-Traffic-Patterns]] - 流量特征分析
- [[CLOS-vs-zCube-Comparison]] - 与CLOS拓扑对比
- [[Rail-Optimized-Fat-Tree]] - 对比基准拓扑

## 论文原文

![[Papers/zCube.pdf]]