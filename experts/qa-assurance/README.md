# 质量保障专家团（QA Assurance Team）

由七位质量专家组成的端到端质量把关团队，转化自 GitHub 开源项目 [darcyegb/ClaudeCodeAgents](https://github.com/darcyegb/ClaudeCodeAgents)（MIT License）。

## 类型

Team 型（多角色协作团队）· 行业分类：10-ProjectQuality（项目质量）

## 功能

主理人「关检之」（质量把关总监）负责编排调度，七位成员各自独立输出专业结论，主理人汇总为最终质量报告：

| 成员 | 职业 | 职责 |
|------|------|------|
| 关检之 | 质量把关总监（主理人） | 编排调度、信息中转、汇编最终报告 |
| 贾核真 jenny | 规格符合审计师 | 核对真实实现与书面规格的差距并给出证据 |
| 严循规 claude-md-compliance-checker | 规范合规审查员 | 审查改动是否遵守 CLAUDE.md 项目规范 |
| 简去繁 code-quality-pragmatist | 代码质量评审师 | 识别过度设计、不必要复杂度与糟糕开发体验 |
| 康核实 karen | 现实核查官 | 实际运行代码，戳穿"标注完成但实际没完成" |
| 毕验成 task-completion-validator | 完成度验证工程师 | 裁决声称的完成是否真正端到端可用（APPROVED/REJECTED） |
| 全测之 ui-comprehensive-tester | UI 测试工程师 | 自动选型 Puppeteer/Playwright/Mobile 做全面 UI 测试 |
| 溯究根 ultrathink-debugger | 根因调试专家 | 对复杂缺陷做深度根因分析与最小修复 |

内置四条 SOP 工作流：完整质量把关（A）、完成度专项核验（B）、缺陷根因排查（C）、UI 专项测试（D）。完整保留了原仓库设计的跨成员协作链路与验证顺序。

## 使用示例

- 我刚完成一个功能，请帮我做一次端到端质量把关：核对是否符合需求规格、代码是否过度设计、是否遵守项目规范，并验证完成度是否真实。
- 这个任务标记为已完成，但我不确定是否真的能用。请端到端核验它的真实完成度。
- 请评审我最近写的代码是否存在过度设计和不必要的复杂度，并给出具体简化建议。
- 生产环境有个 bug 时好时坏查不出原因，请做根因分析。

## 头像

头像已自动生成于 `avatars/` 目录（9 张，512×512 PNG，单张 <500KB），统一漫画插画风格与绿色调背景（对应项目质量分类）。如需替换为自定义头像，要求：PNG/JPG、512×512、单张 ≤500KB。文件名需与 `.codebuddy-plugin/plugin.json` 中声明的一致。

## 安装与注册

专家包已放置在专家目录：

```
~\.workbuddy\plugins\marketplaces\my-experts\plugins\qa-assurance/
```

重新注册命令（修改内容后需执行）：

```bash
python3 scripts/register_expert.py ~/.workbuddy/plugins/marketplaces/my-experts/plugins/qa-assurance
```

## 打包分享

```bash
python3 scripts/package_expert.py ~/.workbuddy/plugins/marketplaces/my-experts/plugins/qa-assurance
```
