---
tags: [agent-frameworks, agent-skills, tools, index]
created: 2026-07-07
---

# Agent Frameworks, Skills & Tools

精选的开源 AI Agent 框架、技能和工作流工具集。

## Agent Frameworks

### Deep Agents (LangChain)
- **定位**: batteries-included agent harness - 开箱即用的 agent 框架
- **核心特点**:
  - Opinionated defaults - 针对长周期、多步骤任务优化
  - Extensible - 可覆盖或替换任何组件而不需要 fork
  - Model-agnostic - 支持任何支持工具调用的 LLM
  - Production-ready - 基于 LangGraph（流式、持久化、checkpointing）
- **主要功能**:
  - Sub-agents - 任务委托给独立上下文窗口的子 agent
  - Filesystem - 可插拔的本地/沙箱/远程文件系统操作
  - Context management - 自动总结长对话、卸载工具输出到磁盘
  - Shell access - 在沙箱中执行命令
  - Persistent memory - 跨会话记忆的持久化存储
  - Human-in-the-loop - 工具调用前的审批/编辑/拒绝
  - Skills - 按需加载的可复用行为
  - Tools - 支持自定义函数或 MCP server
- **使用场景**:
  - ✅ 长周期复杂任务（如研究、代码重构、数据分析）
  - ✅ 需要子任务委托的多步骤工作流
  - ✅ 需要 production 级别的 tracing/evaluation/monitoring
- **如何使用**:
  ```bash
  uv add deepagents
  ```
  ```python
  from deepagents import create_deep_agent

  agent = create_deep_agent(
      model="openai:gpt-5.5",
      tools=[my_custom_tool],
      system_prompt="You are a research assistant.",
  )
  result = agent.invoke({"messages": "Research LangGraph and write a summary"})
  ```
- **问题场景线索**:
  - 🎯 "我需要一个能自动管理上下文、拆分子任务的 agent" → Deep Agents
  - 🎯 "我要在生产环境部署 agent，需要 tracing 和监控" → Deep Agents + LangSmith
  - 🎯 "我的任务周期很长，上下文会超限" → Deep Agents 的 context management
- GitHub: https://github.com/langchain-ai/deepagents
- 文档: https://docs.langchain.com/oss/python/deepagents/overview

## Agent Skills & Workflows

### PPT Master
- **定位**: AI 生成原生可编辑 PPTX - 不是填充模板，不是图片打包
- **核心特点**:
  - Native editable - 生成的 PPT 每个元素可在 PowerPoint 中编辑
  - Transparent cost - 工具免费开源，仅消耗 AI model usage
  - Data stays local - 除了 AI 模型通信，全流程本地运行
  - No platform lock-in - 支持 Claude Code、Cursor、VS Code Copilot 等多种 IDE
- **主要功能**:
  - 从 PDF/DOCX/网页生成完整 PowerPoint
  - 支持多种设计风格（Editorial Magazine、Data Journalism、Swiss Grid 等）
  - 原生 slide transitions 和 entrance animations
  - Speaker notes 可转为 audio narration
  - 可复用已有 .pptx 模板（填充文本/表格/图表）
  - AI 图片生成（gpt-image-2）或网页图片搜索
- **使用场景**:
  - ✅ 从技术文档/研究报告快速生成演示 PPT
  - ✅ 需要后续在 PowerPoint 中继续编辑和打磨
  - ✅ 设计风格多样的演示需求（商务、学术、创意）
  - ✅ 已有模板，只需填充新内容
- **如何使用**:
  1. 安装 Python 3.10+
  2. 下载项目: `git clone https://github.com/hugohe3/ppt-master.git`
  3. 安装依赖: `pip install -r requirements.txt`
  4. 在 AI IDE（Claude Code/Cursor 等）中打开项目目录
  5. 在聊天面板输入: "Please create a PPT from projects/q3-report/sources/report.pdf"
  6. AI 会确认设计规格后生成 `.pptx` 到 `exports/` 目录
- **模型推荐**:
  - 最佳: Claude Opus (大上下文窗口 ~1M tokens) + gpt-image-2
  - 高性价比: Gemini 3.5 Flash
- **问题场景线索**:
  - 🎯 "我需要从 PDF 报告快速生成 PPT，还要能在 PowerPoint 里改" → PPT Master
  - 🎯 "AI 生成的 PPT 都是图片，没法编辑文字" → PPT Master (原生 DrawingML shapes)
  - 🎯 "我有模板，只想填充新数据" → PPT Master 的 template-fill workflow
  - 🎯 "不想上传文件到第三方服务器" → PPT Master (本地运行)
- GitHub: https://github.com/hugohe3/ppt-master
- 文档: https://hugohe3.github.io/ppt-master/

### Browser-BC (Journey Forge Local)
- **定位**: 浏览器任务记录 → 能力提炼 → 可复用技能
- **核心特点**:
  - Single-user local - 单用户本地产品，数据不离开本机
  - Capability buckets - 每个网站积累能力桶（如 github.com/login-with-credentials）
  - Distill to SKILL.md - 每个能力桶提炼成一个可复用 skill
  - Claude Desktop/Code 集成 - 自动安装生成的 skill
- **主要功能**:
  - 浏览器扩展记录自由形式的任务
  - 本地服务器接收和存储轨迹
  - 后台 pipeline: atomize → classify → bucket → distill → install
  - 生成 SKILL.md + TRACE_GUIDE.md
  - Claude Desktop/Code 自动安装技能
  - Playwright MCP 配置（用于实际浏览器执行）
- **使用场景**:
  - ✅ 记录重复性浏览器操作并自动化
  - ✅ 为特定网站创建可复用的操作技能
  - ✅ 在 Claude Desktop 中使用提炼的技能执行浏览器任务
- **如何使用**:
  1. 配置并运行本地服务器:
     ```bash
     cp config.example.env .env.local  # 设置 SF_LLM_KEY=sk-ant-...
     ./scripts/start.sh  # 或: python entry/main.py
     ```
  2. 构建并加载浏览器扩展:
     ```bash
     cd extension && pnpm install && pnpm build
     ```
     Chrome → `chrome://extensions` → Load unpacked → `extension/dist/chrome-mv3`
  3. 用扩展录制任务 → 停止 → 标记 → 上传
  4. 等待 ~1-3 分钟，skill 自动生成并安装：
     - Claude Code: `~/.claude/skills/<domain>-<capability>/SKILL.md`
     - Claude Desktop: 从面板下载 `.zip` 并上传到 Settings → Skills
  5. （可选）配置 Playwright MCP 以实际执行浏览器操作
- **问题场景线索**:
  - 🎯 "我要记录某个网站的重复操作，然后让 AI 自动执行" → Browser-BC
  - 🎯 "我想为 Claude Desktop 创建浏览器操作技能" → Browser-BC + Playwright MCP
  - 🎯 "我需要在特定网站（如 GitHub、Jira）上自动化流程" → Browser-BC 的 capability buckets
  - 🎯 "数据隐私重要，不想上传到云端" → Browser-BC (纯本地)
- GitHub: https://github.com/Einsia/Browser-BC
- 文档: `docs/claude-desktop-setup.md`

---

## Related Notes

- [[Agent-Mechanisms/MOC]] - Claude Code Subagent / Workflow / Agent Teams 机制分析
- [[Agent-Cognition/Global-Workspace-J-Space]] - LLM 内部涌现的全局工作空间（Anthropic J-space，可解释性）
- [[Deep Agents Usage Patterns]]
- [[PPT Master Templates Guide]]
- [[Browser Automation Workflows]]
- [[Agent Skills Development Guide]]
- [[../AI-Cluster/Papers/Agent-Skills/Agent-Workflow-Survey|Agent Workflow 综述要点笔记]] - 24个系统能力/架构对比 + 标准化缺失分析
