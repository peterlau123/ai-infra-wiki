---
tags: [type/source-analysis, domain/inference, domain/inference/kv-cache, entity/mooncake, domain/storage, domain/inference/pd-disaggregation, entity/kimi]
source: kvcache-ai/Mooncake 仓库 design/store/mooncake-store.md + 源码
created: 2026-08-19
rating: ⭐⭐⭐⭐⭐
---

# Mooncake Store：分布式 KV Cache 存储引擎机制分析

> Mooncake 是 Kimi（Moonshot AI）的 LLM serving 平台，开源于 kvcache-ai/Mooncake（⭐6.3k）。**Mooncake Store** 是其核心的分布式 KV Cache 存储引擎，vLLM 官方已深度集成（2026-05 vLLM blog 专题介绍），SGLang 用它做分层 KV caching 后端。

## 一句话核心

> Mooncake Store 是一个**以 KV Cache 为对象的分布式键值存储引擎**：Master 集中管理元数据与空间分配，Client 既是使用者又是存储节点，数据在 Client 之间直接传输（绕过 Master），配合 Transfer Engine 实现零拷贝、带宽饱和的跨节点 KV 共享，支撑 PD 分离、prefix caching、跨实例缓存复用。

## 定位：不是通用缓存，是分布式 KV Cache

| 维度 | Redis/Memcached | Mooncake Store |
|---|---|---|
| Key 来源 | key = hash(value) | **应用指定 key**（如 prompt hash / KV 对象名） |
| Value 可变性 | 不可变 | 不可变（Put 后直到 Remove） |
| 数据单元 | 通用字节 | **Tensor 对象**（KVCache / 模型权重 / hidden states） |
| 传输 | 网络栈 | **Transfer Engine 零拷贝 RDMA** |
| 典型场景 | 通用缓存 | LLM 推理加速（缓存复用/PD 分离） |

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    Master Service                        │
│  集中管理存储空间池：节点加入/离开、对象空间分配、元数据    │
│  内存分配策略 + 驱逐策略（为 LLM 负载专门优化）           │
│  只提供元数据，不接管数据流！                             │
└──────────────────────┬──────────────────────────────────┘
                       │ RPC (GetReplicaList / PutStart / PutEnd / ...)
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌───────────────┐             ┌───────────────┐
│   Client A    │◄──数据面────►│   Client B    │
│  (推理引擎)    │  Client→Client│  (存储节点)    │
│  双角色:       │  直接传输      │  持有 segment  │
│  - 发起 Get/Put│  (绕过 Master) │  贡献内存/SSD  │
│  - 贡献内存    │              │               │
└───────────────┘             └───────────────┘
```

### 双角色 Client

**Client 是唯一的客户端类，但承担两个角色**：
1. **客户端**：上层应用调用 Put/Get
2. **存储服务器**：持有内存 segment，贡献给分布式 KV cache，供其他 Client 读写

配置控制角色：
- `global_segment_size = 0` → 纯客户端（只发请求不贡献内存）
- `local_buffer_size = 0` → 纯服务器（只提供存储）

### 三种使用方式

| 模式 | 说明 |
|---|---|
| **Embedded** | 与推理程序同进程（vLLM 实例），直接发请求，可贡献内存 |
| **Embedded + dummy/real** | 每个 rank 一个 dummy client（无资源），每个 instance 一个 real client（持资源）——TP=8 时 8 dummy + 1 real，dummy 转发给 real，共享内存零拷贝 |
| **Standalone store service** | 独立存储服务进程，embed client 只贡献 NIC，store service 持有内存/SSD |

### 两种部署模式

| 模式 | Master | 可用性 |
|---|---|---|
| **默认** | 单 Master | 单点故障，Master 挂了系统停止服务 |
| **HA** | Master 集群 + etcd 协调 | etcd 选主，leader 挂了自动重新选举 |

## 核心机制

### 1. 对象生命周期：PutStart → 写数据 → PutEnd

**两步写入防脏读**：
1. **PutStart**：Client 向 Master 请求分配空间（key + 长度 + 副本配置）→ Master 通过 AllocationStrategy 分配 replica 位置 → 返回 replica_list
2. Client 直接向存储节点写数据
3. **PutEnd**：通知 Master 标记 `COMPLETE` → 对象可读

> 中间状态的对象（INIT/PROCESSING）不可被其他 Client 读到——防止读到半写数据。

### 2. 副本机制

- **多副本**：同一对象多个 replica，缓解热点访问
- **分片隔离**：对象每个 slice 必须放在不同 segment；不同对象的 slice 可共享 segment
- **尽力而为**（best-effort）：空间不足时能分配几个算几个，至少 1 个
- 副本状态机：`UNDEFINED → INITIALIZED → PROCESSING → COMPLETE → REMOVED/FAILED`

### 3. 内存分配：OffsetBufferAllocator

- 基于 [OffsetAllocator](https://github.com/sebbbi/OffsetAllocator)（bin-based 分配），**O(1) 实时分配，最小碎片**
- 针对 LLM 推理负载特征（对象大小集中、生命周期短）专门优化
- CacheLib slab allocator 已废弃（对大小波动大的对象不友好）

### 4. AllocationStrategy（副本放置策略）

| 策略 | 适用场景 | 机制 |
|---|---|---|
| `random`（默认） | 稳定集群、最大吞吐 | 随机起点 + 顺序扫描，preferred segment 优先 |
| `free_ratio_first` | 动态扩容、负载均衡 | **Best-of-N 采样**：采样 min(6N, total) 个 segment，按空闲率排序选最空的 |
| `ssd_free_ratio_first` | SSD offload 开启时 | 按 SSD 空闲率排序 |
| `cxl` | CXL 内存硬件 | 指定 CXL segment 单副本 |
| `local_first` | 推理与存储同机 | 优先写本机 segment，再回退其他主机 |

> Best-of-N 关键洞察：新加入的空 segment 一旦被采样，空闲率最高必然排第一 → 新节点快速吸收负载。

### 5. 驱逐策略（Eviction）

- **触发**：PutStart 分配失败 或 空间使用率超过 high watermark（默认 90%）
- **量**：每次驱逐 5% 对象（`-eviction_ratio`）
- **策略**：近似 LRU（最久未用优先）
- **保护**：有 lease 的、未 PutEnd 的对象不驱逐
- **组对象**：驱逐时尝试回收同组成员

### 6. Lease 机制（防数据竞争）

- 每次 `ExistKey` / `GetReplicaList` 成功 → 授予对象 lease（默认 TTL 10s）
- Lease 有效期内：对象受保护，`Remove` 会失败，驱逐跳过
- Lease 过期前 Get 未完成 → 操作失败（防损坏）

### 7. Pin 机制（对象保活）

| 类型 | 语义 | 驱逐行为 | 过期 |
|---|---|---|---|
| **Soft Pin** | 重要对象（如 system prompt）优先保活 | 无其他候选时才驱逐 | 固定 TTL（默认 30min，读不续期） |
| **Hard Pin** | 绝不驱逐（模型权重/关键元数据） | 完全跳过 | **永不过期**，只能显式 Remove |

### 8. Zombie 对象清理（PutStart 崩溃恢复）

- Client 在 PutStart 后崩溃 → 对象进入 zombie 态（不可用不可删）
- 两个超时：
  - `put_start_discard_timeout`（30s）：后续 PutStart 可**抢占**该 key（新分配空间，旧空间待回收）
  - `put_start_release_timeout`（10min）：未 PutEnd/Revoke 的 replica 空间被优先回收

### 9. 多级存储（Multi-layer）

| 模型 | 介质 | 说明 |
|---|---|---|
| Memory | DRAM | 默认主存储 |
| NoF | RDMA 网络 | Network-of-Files 副本 |
| `LOCAL_DISK` | 本地 SSD | 异步 SSD offload（客户端持有，心跳协议） |
| `DISK`（legacy） | 共享文件系统 | `--root_fs_dir` 启用，异步写 |
| `DFS`（descriptor-based） | 共享分布式文件系统 | Master 分配 shard 文件 range，descriptor 定位，支持 POSIX/HF3FS adapter |

### 10. 快照与恢复（Master 重启快速热身）

- 后台线程用 **fork COW**（写时复制）定期对内存元数据做一致性快照
- 子进程序列化为紧凑二进制 → SerializerBackend 写后端
- 启动时读最新快照重建元数据 → 减少缓存热身时间
- ⚠️ 快照是周期性的，最后一次快照后的变更可能丢失

### 11. 多租户配额（可选）

- `enable_multi_tenants` 开启后按租户强制执行内存配额
- 租户请求超出注册容量 → 按比例缩放分配
- 配额失败 → 租户内驱逐重试（最多 2 次）

### 12. 对象分组（Object Groups）

- 一个逻辑缓存项拆成多个对象（K/V 张量、并行分片）→ 通过 `group_ids` 标记
- 分组影响生命周期（lease 刷新、驱逐）为**尽力而为**，非事务保证
- 路由：`hash(group_id)` 到同一 metadata shard

## 与 Transfer Engine 的关系

Mooncake Store **构建在 Transfer Engine 之上**：

- `TransferEngine::registerLocalMemory` 完成本地内存注册（MountSegment 前置）
- 零拷贝：数据从 Client A 的 GPU/内存直接 RDMA 到 Client B，不经过 CPU/内核
- 多 NIC GPUDirect RDMA 聚合 → 带宽饱和
- 大对象 striping + 并行 I/O → 多 NIC 聚合带宽

## 生态集成

| 框架 | 集成方式 |
|---|---|
| **vLLM** | MooncakeStoreConnector（PD 分离 + 跨实例 KV 共享），2026-05 官方 blog 专题 |
| **SGLang** | Hierarchical KV caching 后端（RadixAttention 扩展，device→host→remote 多级） |
| **LMCache** | Remote connector |
| **vLLM-Ascend** | 分布式 KV pool 后端 |
| **RL 训练** | P2P 权重传输（1T 参数 Kimi-K2 全量更新 53s → 7.2s） |

## 对本机 MetaX / vLLM 适配工作的启示

- ✅ **Client 双角色设计**可借鉴：国产卡上做 PD 分离时，prefill/decode 节点各自贡献/消费 KV，dummy/real client 模式避免每 rank 重复注册
- ✅ **两步写入（PutStart/PutEnd）**防脏读 + **lease** 防竞争：分布式 KV 共享的正确性模板
- ✅ **SSD offload**：国产卡显存宝贵（C500X 64GB），KV 多级存储（DRAM→SSD）可显著提升 cache 容量
- ✅ **对象分组**：M3 等模型的 K/V 张量天然是"一个逻辑缓存拆两个对象"的场景
- ⚠️ **依赖 RDMA**：Mooncake 的带宽优势建立在 GPUDirect RDMA 上，MetaX 需确认 MACA/RDMA 栈支持情况（用户周报中 RDMA RoCE 已在用）
- 💡 **与本机 MiniMax-M3 结合**：M3 的 1M 上下文 KV 巨大（1M×4KV×128dim×2×2bytes ≈ 2GB/请求），Mooncake Store 的跨节点 KV 共享 + SSD offload 是支撑长上下文部署的关键路径

## 相关链接

- 仓库: https://github.com/kvcache-ai/Mooncake
- 设计文档: docs/source/design/store/mooncake-store.md
- vLLM 集成 blog: https://vllm.ai/blog/mooncake-store
- 本机克隆: /tmp/mooncake（分析用）
- [[MiniMax-M3\|MiniMax-M3 模型笔记]]
- [[FlashInfer-Paper\|FlashInfer 论文笔记]]
