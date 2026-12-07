---
aliases: [CLOS vs zCube, 拓扑对比]
created: 2026-07-04
tags: [type/comparison, domain/network]
---

# CLOS vs zCube 拓扑对比分析

## 拓扑结构对比

### CLOS/Fat-Tree

![[CLOSE.png]]

- 三层对称：Leaf → Spine → Core
- 所有交换机相同端口数
- 追求全连接带宽

### zCube

![[_attachments/zCube.png]]

- 递归嵌套结构
- **非对称设计**：边缘2端口，中间3端口
- 针对LLM流量优化

---

## 核心差异

| 维度 | CLOS | zCube |
|------|------|-------|
| 网络直径 | 5跳 | **2跳** |
| 成本 | 100% | **54%** |
| 设计理念 | 通用对称 | LLM专用非对称 |

---

## 流量路径对比

```
CLOS: GPU → Leaf → Spine → Core → Spine → Leaf → GPU = 5跳
zCube: GPU → L0 → L1 → GPU = 2跳
```

---

## 适用场景

| 场景 | 推荐 |
|------|------|
| 通用HPC | CLOS |
| **LLM训练** | **zCube** |
| MoE模型 | zCube |

---

## 结论

> CLOS通用但贵；zCube针对LLM优化，成本省46%，速度快7%

---

## 相关

- [[zCube-Topology]]
- [[ATOP-System]]
- [[LLM-Training-Traffic-Patterns]]