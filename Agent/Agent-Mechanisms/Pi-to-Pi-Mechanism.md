---
tags: [type/source-analysis, domain/agent, entity/pi, domain/agent/mechanism, domain/agent/orchestration, domain/agent/multi-agent]
created: 2026-08-05
---

# Pi-to-Pi Agent-to-Agent Communication — 要点笔记

**来源**: [disler/pi-vs-claude-code](https://github.com/disler/pi-vs-claude-code)（Pi Coding Agent 定制实例合集）| 📺 [演示视频](https://youtu.be/PIdETjcXNIk) | 机制：`coms` / `coms-net` 扩展

---

## 一句话核心

两个**对等**的 Pi agent 直接互相发消息（同机走 Unix socket，跨网走 HTTP/SSE hub），打破 subagent / chain 的单向层级流 —— 信息**双向流动**，最佳想法获胜，而不是被层级过滤。

## 定位：层级 vs 对等

```mermaid
flowchart LR
    subgraph 单向层级（subagent/dispatch/chain）
        O[Orchestrator] --> A[Agent 1]
        O --> B[Agent 2]
        A -. 结果回流 .-> O
    end
    subgraph 对等（pi-to-pi）
        P1[Pi Agent A] <-->|prompt/response| P2[Pi Agent B]
    end
```

Subagent / dispatch queue / agent chain 的共同形状：信息**单向**沿层级下行（结果回流也是单向流）。Pi-to-Pi 翻转成 **prompt → response → prompt → response**，agent 是**平等的、无父子的**，默认获得双向信息流。

## 两种版本

| 维度 | `coms`（本地） | `coms-net`（网络） |
|---|---|---|
| **传输** | Unix socket / Windows named pipe | HTTP + Server-Sent Events |
| **范围** | 单机 | 同机 / LAN / 远程 URL |
| **发现** | 文件注册表 `~/.pi/coms/projects/<proj>/agents/*.json` | 共享 hub `~/.pi/coms-net/projects/<proj>/server.json` |
| **Server** | 无 —— agent 直接互听 | `bun scripts/coms-net-server.ts`（Bun HTTP hub） |
| **工具** | `coms_list/send/get/await` | `coms_net_list/send/get/await` |
| **认证** | OS 文件权限 | `PI_COMS_NET_AUTH_TOKEN`（localhost 自动生成，LAN/远程必须） |

## 四个工具，零魔法

| 工具 | 功能 |
|---|---|
| `*_list` | 列出池中对等 agent（名字、模型、实时上下文占用） |
| `*_send` | 给对等 agent 发 prompt；接收方 ack 后返回 `msg_id` |
| `*_get` | 非阻塞轮询 `msg_id`：`pending` / `complete` / `error` |
| `*_await` | 阻塞等回复（默认 30 min，`PI_COMS_*_TIMEOUT_MS` 可调） |

回复走同一通道：入站 prompt 触发一次 turn，接收方的**最后一条 assistant 消息自动打包为回复**。fire-and-forget / 轮询 / 阻塞等待三种风格都由这四个原语覆盖。

## 快速开始

**同机（coms）：**
```bash
# 终端 1
just local-coms --name planner --purpose "Plans the work" --color "#36F9F6"
# 终端 2
just local-coms --name coder   --purpose "Writes the code" --color "#FF7EDB"
```
双方看到 live pool widget，可 `coms_send target:"planner"` + `coms_await` 互问。

**联网（coms-net）：**
```bash
# 终端 1 — hub
just coms-net-server          # 绑定 127.0.0.1
just coms-net-server-lan      # 绑定 0.0.0.0（需 PI_COMS_NET_AUTH_TOKEN）
# 终端 2/3 — 客户端（自动发现 server.json）
just coms --name dev
just coms2 --name prod        # 可钉不同模型: coms1=gpt-5.5, coms2=opus-4-7, coms3=deepseek
```
跨 LAN：`.env` 设 `PI_COMS_NET_SERVER_URL` + `PI_COMS_NET_AUTH_TOKEN`；超出可信 LAN 建议套 TLS。

## 内置安全护栏

| 机制 | 说明 |
|---|---|
| **Hop 限制** | 每条消息带 `hops`，默认 `MAX_HOPS=5` —— 防 A→B→A→B 死循环转发 |
| **审计日志** | 每次收发记入 `coms-log`（只含 msg_id/sender/hops，**不含 prompt 正文**） |
| **自愈** | coms 每次 list 探测 stale socket 并清理死 PID；coms-net 每 10s 心跳，miss 则标 `stale`/`offline` |
| **默认本机** | hub 拒绝绑定非 127.0.0.1，除非显式设置 auth token |

## 适用场景

- **跨设备工作**：生产 agent 在一台机器（保留 PII 脱敏），开发 agent 在笔记本 —— 只让消息过线，数据不迁移
- **异构模型池**：`claude-opus` / `gpt-5.5` / `deepseek` 同一池子里跑，不同 RL 训练互相补盲区
- **聚焦上下文**：每个 agent 只守自己的切片，而不是一个臃肿 agent 装所有问题（上下文越杂错误率越高）
- **扁平组合**：本质还是「agent + extension」，想用层级时照样能组合回 orchestrator 模式

## 权衡

**Pro**：双向信息流；扁平无 lead agent（贴近工件/数据的 agent 有最清晰的视角，直接说给 peers 听，信息不打折）；即插即用（起/杀/加一个 agent 无仪式）；异构模型混池。

**Con**：协议要自己设计 + prompt 工程（prompt 草率 → A→B→A 循环）；成本随 agent 数 + 弹跳次数线性涨（三个好 agent 胜过十个吵的）；部分工作形态 orchestrator 仍是对的工具 —— **这不是 agent-team / agent-chain 的替代品，而是可并列组合的另一种原语**。

## 对本机（Pi + Hermes）的启示

- 你的 wiki 里已有 `.pi/`（skill-shiori 缓存）—— 本机 Pi agent 已在用，加装 `coms`/`coms-net` 扩展即可实验
- 与 Hermes 的 `delegate_task`（单向下发、汇总回传）互补：Pi-to-Pi 适合**需要持续对话协商**的对等协作（如 planner↔coder 迭代），delegate 适合一次性子任务
- 安全护栏设计（hop 限制 + 无正文审计日志 + localhost 默认）值得借鉴到自建多 agent 基础设施

## Related

- [[Agent-Mechanisms/MOC]] - Claude Code 机制（Subagent / Workflow / Agent Teams）
- [[Agent-Frameworks-Skills]] - Agent 框架与技能枢纽
