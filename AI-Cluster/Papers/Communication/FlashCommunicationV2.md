---
tags: [type/paper, domain/communication, domain/inference]
source: Papers/Communication/FlashCommunicationV2.pdf
arxiv: N/A (待查找)
created: 2026-07-04
---

# FlashCommunication V2

## 核心论点

通过 bit splitting 和 spike reserving 实现任意位宽（INT8 到 INT2）的高效跨 GPU 通信，AllReduce 最高 3.2x 加速。

## 设计方案

### 1. Bit Splitting
- 将不规则位宽（INT5, INT3）分解为 4-bit/2-bit 部分
- 独立部分单独存储，硬件兼容

### 2. Spike Reserving
- 识别数值 outlier（minima/maxima）
- 单独存储为 BF16，压缩动态范围
- INT2 可用，内存减少 75%

### 3. 分层 Pipeline Parallelism
- PCIe 系统（如 L40）使用 NUMA 分组
- ReduceScatter + cross-NUMA + AllGather 微块化

## 主要结果

| 指标 | 数值 |
|------|------|
| AllReduce | 最高 3.2x (L40 INT4) |
| TTFT | L40: 2.28x 提升 |
| INT5 perplexity | 8.89 → 9.07 (轻微损失) |

## 关键洞察

1. **不规则位宽减少 30-40% 通信** - 准确度损失可忽略
2. **Spike 是 INT2 的主要障碍** - 移除后可量化
3. **高带宽系统收益有限** - 计算开销抵消通信收益

## 相关论文

- [[DeepSeekV3]] - FP8 mixed precision
- [[DistServe]] - PD disaggregation