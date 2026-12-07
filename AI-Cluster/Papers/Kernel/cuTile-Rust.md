---
tags: [type/paper, domain/kernel, domain/hardware, domain/languages, domain/systems/memory-safety, domain/inference]
arxiv: 2606.15991
source: Papers/Kernel/cuTile-Rust.pdf
created: 2026-08-04
---

# cuTile Rust (arXiv 2606.15991) — 要点笔记

**NVIDIA + HuggingFace**, 2026-06 | [论文链接](https://arxiv.org/abs/2606.15991) | 把 Rust 所有权纪律带到 GPU tile 内核，编译期消除数据竞争，性能不输手写。

---

## 一句话核心

Rust 在 CPU 上做到了安全系统编程，但写 GPU kernel 时被迫跳出所有权保证。cuTile Rust 把 **「别名 XOR 可变」映射到 tile 模型**：可变输出预分割为不相交子张量（partition）、kernel 启动保留 host 侧所有权契约、需要底层控制时局部 opt-out。**B200 上 GEMM 达 96.4% cuBLAS，安全机制零可测开销**。

## 核心问题

- GPU kernel = SPMD/SIMT：多线程共享数据 + 手动同步，**数据竞争靠程序员自觉**
- Rust-CUDA / rust-gpu 能把 Rust 编译成 GPU 代码，但 kernel 一律按 unsafe 处理
- GPU 上运行时检查代价高（在 per-tile/per-element 热路径上），必须在 **launch 前静态证明**

## 核心设计

### 1. Tile 模型 → Rust 所有权映射

| Rust 引用 | GPU 侧 | 语义 |
|---|---|---|
| `&mut Tensor<T,S>` | 独占 partition view（每个 tile program 1:1 子张量） | 互斥写，token 排序 |
| `&Tensor<T,S>` | 共享 broadcast view | 只读，编译器自由重排 |
| `MappedPartitionMut<T,S,M>` | 带 partition map 的独占视图 | 一个 program 拥有**有界输出子张量序列**（GEMM 复用 K 维操作数） |

### 2. 启动边界：KernelInput / KernelOutput 两阶段协议

```text
prepare()  → 交出 host 访问权，pointer + shape/stride/partition 元数据  →  GPU
recover()  ←  执行完成，原类型原样归还（same-type-in-same-type-out）    ←  GPU
```

- 借用检查器验证完整 launch-execute-return 生命周期
- `Arc<Tensor>` / `&Tensor` / `TensorView`（0-copy 借视图）各自映射为不同语义
- 生成式 `#[cutile::entry()]` 宏产出 typed host launch 接口 + device entry wrapper（raw pointer ↔ tile view 互转）

### 3. Token ordering（Tile IR 内存模型）

| 操作 | Token | 效果 |
|---|---|---|
| `&mut Tensor` 的 load/store | 链式 token `t0→load→t1→store→t2` | 建立 happens-before，保证顺序 |
| `&Tensor` 的 load | 无 token | 可任意重排、重叠，提升吞吐 |

### 4. 执行模型：DeviceOp（惰性类型化 GPU 工作）

组合子：`then`（数据依赖链）/ `zip!`（独立合并）/ `shared` / `map` / `first` / `boxed` —— 编译期静态组合，提交前类型系统检查整条 launch 序列。

| 模式 | 开销 | 适用 |
|---|---|---|
| `.sync()` | ~7.3 μs/op | 普通 host 代码 |
| `.await`（async） | ~3.4 μs/op（收敛后） | host 有并发工作（I/O、tool calling） |
| `.graph()`（CUDA Graph） | ~0.8 μs/op（GPU 派发极限） | 重复低延迟序列 |

Graph 捕获借安全：`CudaGraph::scope` 中 `record()` 只记录不执行，borrow 释放不竞争；`GraphNode` marker 限制捕获非分配操作（重放地址稳定）。

### 5. 实现路径（源码 → GPU）

```mermaid
flowchart LR
    K[kernel.rs<br>#[cutile::module]] --> M[proc macro]
    M --> R[desugared Rust<br>rustc 静态检查]
    M --> L[typed host launch 接口]
    M --> A[kernel AST<br>嵌入 host binary]
    A -. 首次 launch .-> J[运行时 JIT<br>AST → Tile IR → cubin]
    J --> G[(GPU)]
    L --> G
```

### 6. 逃生舱口（显式 opt-out）

- `unchecked_accesses`（unsafe fn 内关闭边界检查）
- `*mut T` 裸指针直接访问 Tile IR
- Grout 实践：简单 kernel 走安全面，attention / fused-norm 走 unsafe

## 安全性收益示例

cuTile Python 版 permute_heads kernel 有个经典 bug（store 时 `m`/`h2` 写反）→ 不同 h1 的 tile program 竞争同一 dst，**跨 run 17–35% 元素结果不确定**。同样的 bug 在 cuTile Rust 里**结构性不可表达** —— store 目标不是程序员选的 index，而是 partition view 本身（`dst.store(tile)`），没有 index 可以写错。附录 A 对 Tile IR 内存模型证明了安全 API 的数据竞争自由。

## 评估

### 微基准（B200，锁 SM 时钟）

| 负载 | Rust（安全） | unsafe Rust | cuTile Python | 基线 |
|---|---|---|---|---|
| GEMM f16 M=N=K=8192 | **2.07 PFlop/s**（96.4% cuBLAS） | +0.3% | 2.04 PFlop/s（94.9%） | cuBLAS |
| Element-wise add N=2²⁸ | **7.02 TB/s** | 7.02 TB/s | 7.01 TB/s | 7.68 TB/s 峰值 |

→ **安全 API 与 unsafe Rust 在测量噪声内无差**，安全机制零运行时开销。

### 端到端：Grout（Qwen3 推理引擎，与 HF 合作）

batch-1、单请求、prefix caching 关闭；decode 走 CUDA Graph 重放 + 设备端贪婪选 token + Qwen3 感知融合（QK-norm、RoPE、KV 写、GQA decode attention、split-K merge）。

| 平台 | Grout | vLLM | SGLang | HBM roofline |
|---|---|---|---|---|
| RTX 5090 / Qwen3-4B（tg=8192） | **154.7 tok/s**（74.7%） | 更低 | 更低 | 207 tok/s |
| B200 / Qwen3-32B（tg=8192） | **80.1 tok/s**（66.7%） | 77.5 | 76.5 | ~120 tok/s |

Roofline：`R = β / (W + K̄)` —— β=峰值带宽，W=权重字节，K̄=每 token 平均 KV 读取。Grout 优势来自紧凑单请求运行时 + 带宽受限 decode 路径的激进融合；**模型 GEMM 走 cuBLAS**（非通用 serving 栈，专注 batch-1 极限）。

## 相关 Work 定位

| 方向 | 代表 | 区别 |
|---|---|---|
| Rust→GPU 编译 | Rust-CUDA / rust-gpu / cuda-oxide | 能编译，但 kernel 仍是 unsafe |
| Tile 级编程 | Triton / Pallas / ThunderKittens | tile 模型无静态安全保证 |
| 异构安全语言 | Descend / Mojo | 新建语言；cuTile Rust 留在 Rust 生态内 |
| cuTile 系列 | cuTile Python / Tile C++ | 同 Tile IR 后端；Rust 版加编译期 shape+所有权检查 |

## 局限与未来

- tile 模型放弃 SIMT 级控制（warp 原语、共享内存管理）—— Tile IR 做隐式 warp 特化，但无法完全弥补
- 部分矩阵尺寸 GEMM 仍有 cuBLAS 差距；tensor API 年轻，尚未消灭所有裸指针
- 仅 batch-1 案例验证
- 未来：安全 API 吞并 unsafe 模式（attention/fused-norm 用 branded index）、异构异步调度（tool calling 重叠）、**跨设备 partition（每 GPU 持有一份 partition，P2P/collective 进借用系统）**

## 对本机（MetaX/vLLM）工作的启示

- **tile DSL 是 kernel 编程模型的方向**：Triton 普及后，NVIDIA 系（cuTile Python/Rust）与国产卡生态（vLLM-Metax 的 kernel 栈）都在向 tile 抽象收敛
- **Grout 是 lean 推理引擎的参照系**：batch-1 下 74.7% roofline 说明融合 + graph 重放可逼近带宽极限 —— 对 MetaX C500X 上的 batch-1 调优有直接参考价值（HBM roofline 公式可复用）
- Rust 所有权做 kernel 安全的路线，对国产 GPU 工具链（MACA/cu-bridge）未来的安全 DSL 设计有借鉴意义
