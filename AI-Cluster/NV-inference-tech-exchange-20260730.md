---
tags: [type/insight, domain/inference, domain/inference/pd-disaggregation, domain/inference/kv-cache, entity/nvidia]
---

# NV 推理技术交流会 2026/07/30

- **时间：** 09:36 - 11:05 GMT+8
- **主题：** NVIDIA 推理技术交流
- **参会方：** NVIDIA × 客户方

---

## 一、PD（Prefill-Decode）分离架构

### 架构方案
- KV cache 管理方案集成
- 推理引擎：**vLLM + SGLang + TensorRT-LLM（TRT-LLM）**
- Group 分组调度部署在 K8S 上，实现 PD 分离
- Planner 统一管理 **TTFT / TPOT**，基于 K8S 保障 SLA
- KV cache 优化使用 **NIXL** 方案
- **AI Configurator** 做 GPU profiling

### 硬件配置与性能

| 项目 | 配置 |
|------|------|
| GPU | **NVIDIA RTX PRO 6000D** × 4，NVLink P4 互联 |
| Prefill | H20 HBM |
| 模型 | **GLM 5.2**，**4P4D**（4 Pipeline + 4 Data），80K KV cache |
| GPU 利用率 | 90% |
| 吞吐 | **1800 token/s** |
| H800 | Prefill FP8，Decode **NVFP4** |
| 量化 | **W4A16**，**FP8 KV cache** |
| 网络 | 6000D × 4 CX7 → PCIe Switch → **RDMA** |
| Leaf 交换机 | **31 台** |
| SLA | PD KV 按 SLA 保障，支持 KV cache offload |

---

## 二、MTP（Multi-Token Prediction）推测解码

- **AI Perf** 做 Prefill / Decode profiling
- MTP 适配 GLM 5.2，SLA PD 分离
- MTP 每次可推测 **2-3** 个 token
- MoE 架构下结合 **EP（Expert Parallelism）+ TP（Tensor Parallelism）**
- MTP 下 SLA 约 **1.5 token** 延迟预算
- **MTP3** 与 **MTP5** 两种配置对 SLA 影响不同
- MTP 与 speculative decoding 结合使用

---

## 三、KV Cache 优化

### 方案矩阵

| 方案 | 说明 |
|------|------|
| **KVBM** | KV Block Manager，管理 KV cache 内存 |
| **PVCC** | 保留方案 |
| **FlashKV** | KV cache 加速方案 |
| **Mooncake Store** | KVCache.AI 项目 |
| **LMCache** | LLM cache 方案 |
| **Radix** | RadixAttention，KV 共享 |
| **NIXL** | KV cache 通信优化 |
| **Dynamo** | 整体调度框架 |

- Decode 阶段 KV cache 是关键瓶颈
- Radix 树结构做 KV cache 共享，提升命中率
- 多方案对比评估中

---

## 四、评估与 Benchmark

- **Speculative decoding** 评测工具：**EvalScope + lm-eval**
- 测试模型：**GLM 5.2** 在 **RTX PRO 6000D + H20** 与 **Kimi-K3** 上分别测试
- 6000D：Prefill 用 **PP（Pipeline Parallelism）**，Decode 用 **EP（Expert Parallelism）**
- 结合 **TP（Tensor Parallelism）**
- Kimi-K3 在 6000D / H800 上
- KV cache 优化贯穿全流程
- MoE 模型场景下评估

---

## 五、论文参考

- **DeepSeek-R1**
- EP + TRT-LLM 相关论文
- Dynamo / PD 分离相关论文

---

## 备注

> 原文为 AI 会议纪要工具自动生成，导出时部分交互内容受限。  
> 已修正：Denemo → Dynamo，Nexo → NIXL，GLM K3 → Kimi-K3 等。
