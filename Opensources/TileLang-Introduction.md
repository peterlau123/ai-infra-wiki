---
tags: [type/blog, entity/tilelang, domain/kernel, domain/compiler]
source: https://tilelang.tile-ai.cn/get_started/overview.html
version: 0.1.13
date: 2026-08-12
---

# TileLang 简介

> TileLang 是一种面向 GPU/加速器的高性能算子开发 DSL，以 **Tile（瓦片）** 为一等公民，让开发者在 Python 语法中显式控制内存层级与并行策略，同时支持自动编译到 CUDA/HIP/LLVM 等后端。

## 一、是什么？

TileLang 是 tile-ai 团队开源的 **Tile 级 GPU 编程语言**，核心定位：

| 维度 | 说明 |
|------|------|
| **语言形态** | Python 嵌入式 DSL（类似 Triton） |
| **核心抽象** | Tile —— 可被 warp/thread block 拥有的数据块 |
| **目标硬件** | NVIDIA CUDA / AMD ROCm / LLVM / Metal / WebGPU |
| **版本** | 0.1.13（2025） |
| **仓库** | [github.com/tile-ai/tilelang](https://github.com/tile-ai/tilelang) |

## 二、为什么？

### 解决什么问题

```mermaid
graph LR
    A["手写 CUDA/HIP"] -->|痛点| B["开发慢、难移植、难调优"]
    C["Triton"] -->|痛点| D["抽象层级固定，<br/>无法精细控制线程"]
    E["TVM Halide"] -->|痛点| F["调度与计算分离，<br/>学习曲线陡峭"]
    B --> G["TileLang"]
    D --> G
    F --> G
    G -->|优势| H["多层级抽象可混用<br/>显式内存控制<br/>Python 语法<br/>多后端"]
```

### 三层编程接口

| 层级 | 用户画像 | 硬件感知 | 核心能力 | 状态 |
|------|----------|----------|----------|------|
| **Beginner** | 算法工程师 | ❌ 不感知 | 纯逻辑描述，编译器全自动优化 | 🚧 未完全实现 |
| **Developer** | GPU 工程师 | ✅ 感知内存层级 | Tile Library 预定义算子，无需手写线程 | ✅ 可用 |
| **Expert** | 底层优化专家 | ✅ 感知线程模型 | 直接操作 thread primitives，极致性能 | ✅ 可用 |

> **关键特性**：三层接口可在同一 kernel 中混用，按需选择抽象层级。

## 三、怎样做？

### 编译流水线

```mermaid
graph TB
    TP["Tile Program<br/>（高层计算描述）"]
    TPL["+ Tile Library<br/>（预定义算子展开）"]
    TPT["+ Thread Primitives<br/>（线程级手优化）"]
    IR["IRModule<br/>（中间表示）"]
    CG["Source Code Gen<br/>C / CUDA / HIP / LLVM"]
    EXE["Hardware Executable<br/>运行时"]

    TP --> TPL --> TPT --> IR --> CG --> EXE

    style TP fill:#e1f5fe
    style IR fill:#fff3e0
    style EXE fill:#e8f5e9
```

### 核心 API 速查

| API | 作用 | 对应硬件 |
|-----|------|----------|
| `T.Kernel` | 定义执行上下文（block index, threads） | — |
| `T.alloc_shared` | 分配共享内存 | NVIDIA shared memory |
| `T.alloc_fragment` | 分配寄存器/fragment | NVIDIA register file |
| `T.copy` | 数据搬运（global ↔ shared/fragment） | — |
| `T.clear` / `T.fill` | 缓冲区初始化 | — |
| `T.Parallel` | 并行赋值 | — |
| `T.Fragment` | Layout Inference 推导的布局对象 | register 分配依据 |

### GEMM 示例要点

以矩阵乘法为例，TileLang 的核心编程模式：

```
T.Kernel(bx, by, threads)          # 执行上下文
  ↓
T.alloc_shared(A_tile, B_tile)      # shared memory 缓存
T.alloc_fragment(C_accum)           # register 累加器
  ↓
for k in range(K // block_K):       # K 维度循环
    T.copy(A_global → A_shared)     # global → shared
    T.copy(B_global → B_shared)
    T.gemm(A_shared, B_shared → C_frag)  # 调用 Tile Library
  ↓
T.copy(C_frag → C_global)           # 写回结果
```

**多级 tiling 策略**：

```
Global Memory (A, B)
    ↕ T.copy (block_M × block_K, block_K × block_N)
Shared Memory (A_shared, B_shared)     ← 线程块内共享
    ↕ Tile Library gemm
Fragment/Register (C_accum)             ← 每线程私有累加器
    ↕ T.copy
Global Memory (C)                       ← 最终结果
```

### Layout Inference Pass

```
T.alloc_fragment(shape, dtype)
    ↓ 编译期 Layout Inference Pass
T.Fragment (Layout 对象)
    ↓ 自动推导
每线程的 register file 分配方案
```

> 编译器自动推导 fragment → register 的映射，开发者无需手写每个线程访问哪个 register。

## 四、什么样的结果？

### 与同类方案对比

| 特性 | TileLang | Triton | CUDA C++ | TVM |
|------|----------|--------|----------|-----|
| 编程语言 | Python DSL | Python DSL | C++ | DSL + Python |
| Tile 抽象 | ✅ 一等公民 | ✅ 但层级固定 | ❌ 手动 | ✅ schedule |
| 显式内存控制 | ✅ shared/fragment | ❌ 编译器自动 | ✅ 完全手动 | ⚠️ schedule 间接 |
| 线程级控制 | ✅ Expert 层 | ❌ 不暴露 | ✅ 完全 | ❌ |
| 多后端 | CUDA/HIP/LLVM/Metal/WebGPU | CUDA/HIP | 各自原生 | 多后端 |
| 自动调优 | ✅ 内置 autotuner | ❌ | ❌ | ✅ |
| 学习曲线 | 中（三层渐进） | 低 | 高 | 高 |

### 适用场景

- ✅ **高性能 GEMM/GEMV/Attention 等核心算子开发**（如 FlashMLA on Hopper）
- ✅ **需要跨 NVIDIA/AMD 硬件移植的算子**
- ✅ **需要精细控制内存层级但不想手写 CUDA 的场景**
- ⚠️ Beginner 层尚未完全实现，纯硬件无关编程暂不可用

### 对我们的价值

> 作为 vLLM + MetaX GPU 工程师，TileLang 的价值点：
> 1. **算子开发提效**：用 Python DSL 替代手写 CUDA，同时保留内存层级控制
> 2. **MetaX 适配潜力**：如果 TileLang 支持 LLVM 后端，理论上可适配国产 GPU
> 3. **FlashMLA 参考**：文档中有 "Write High Performance FlashMLA with TileLang on Hopper" 的实例

## 参考链接

- 📖 [TileLang 官方文档](https://tilelang.tile-ai.cn/)
- 📦 [GitHub 仓库](https://github.com/tile-ai/tilelang)
- 📄 [Installation Guide](https://tilelang.tile-ai.cn/get_started/Installation.html)
- 📄 [Programming Guides](https://tilelang.tile-ai.cn/programming_guides/overview.html)
- 📄 [FlashMLA with TileLang](https://tilelang.tile-ai.cn/deeplearning_operators/deepseek_mla.html)
