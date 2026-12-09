# AI Infra Wiki

[![build](https://img.shields.io/github/actions/workflow/status/peterlau123/ai-infra-wiki/ci.yml?branch=main&label=build&logo=github&logoColor=white)](https://github.com/peterlau123/ai-infra-wiki/actions/workflows/ci.yml)
[![deploy](https://img.shields.io/github/actions/workflow/status/peterlau123/ai-infra-wiki/pages.yml?branch=main&label=deploy&logo=githubactions&logoColor=white)](https://github.com/peterlau123/ai-infra-wiki/actions/workflows/pages.yml)
[![site](https://img.shields.io/website?url=https%3A%2F%2Fpeterlau123.github.io%2Fai-infra-wiki%2F&label=site&up_message=online&down_message=offline)](https://peterlau123.github.io/ai-infra-wiki/)
[![updated](https://img.shields.io/github/last-commit/peterlau123/ai-infra-wiki/main?label=updated)](https://github.com/peterlau123/ai-infra-wiki/commits/main)

AI 基础设施知识库 — GPU 集群架构、网络拓扑、分布式训练/推理系统、论文阅读笔记。

## 目录结构

| 目录 | 内容 |
|------|------|
| `AI-Cluster/Papers/` | 论文笔记，按子领域分目录（Inference / Kernel / Models / Communication / Decoding / Training / RL / GPU / Benchmark / Agent-Skills） |
| `AI-Cluster/Inference/` | 推理**机制分析**（源码/仓库视角，非论文） |
| `AI-Cluster/Network-Topology/` | 网络拓扑与组网方案 |
| `AI-Cluster/Training-Infrastructure/` | 训练基础设施 |
| `AI-Cluster/Industry-Insights/` | 行业洞察与交流纪要 |
| `Agent/` | AI Agent 框架、机制、认知 |
| `Opensources/` | 开源项目源码分析 |
| `Soft-Skills/` | 软技能读书笔记（与技术内容隔离） |

> 论文笔记（`Papers/`）与机制分析（`Inference/` 等）**分目录存放**：前者读论文，后者读源码。

## 标签规范

所有笔记使用 `type/` `domain/` `entity/` `skill/` 四层命名空间标签，详见 [[标签规范]]。

## 使用

基于 [Obsidian](https://obsidian.md/) 管理，支持双向链接、图谱视图、Canvas 等功能。
