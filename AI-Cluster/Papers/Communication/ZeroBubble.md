---
tags: [paper, communication, pipeline-parallelism, zero-bubble]
arxiv: 2401.10241
source: Papers/Communication/zero_bubble_pipeline_parallelism.pdf
created: 2026-07-04
---

# Zero Bubble Pipeline Parallelism

## 核心论点

首次在同步训练语义下实现零 pipeline bubble。核心创新：将 backward 计算分为 B（输入梯度）和 W（参数梯度）两部分，通过更细粒度减少顺序依赖，让 W pass 灵活调度填充 bubble。

## 设计方案

### 1. Backward Pass 拆分
- B: 计算输入梯度，F 和 B 保持顺序依赖
- W: 计算参数梯度，可在 B 后灵活调度

### 2. 手工调度
- **ZB-H1**: 内存高效，bubble 大小为 1F1B 的 1/3
- **ZB-H2**: 零 bubble（需更多内存）

### 3. 自动调度算法
- 输入: stages(p), microbatches(m), 内存限制, 运行时间
- 输出: 最优调度
- 可用 ILP 形式化

### 4. 优化器同步绕过
- Post-validation 策略替代 before-hand 同步
- 保持同步语义 + rollback 能力

## 主要结果

| 指标 | 数值 |
|------|------|
| 相比 1F1B | 最高 31% throughput 提升 |
| Bubble rate | <1% (vs 12-26% 1F1B) |
| 内存 | ZB-V 可达零 bubble + 与 1F1B 相同内存 |

## 关键洞察

1. **Pipeline bubble 曾被认为不可避免** - 本论文证明可消除
2. **传统 backward 过粒度太粗** - B/W 分离解耦依赖
3. **TB > TF > TW** - 创造调度机会

## 相关论文

- [[Megatron-LM]] - 1F1B baseline
- [[GPipe]] - Pipeline parallelism 基础