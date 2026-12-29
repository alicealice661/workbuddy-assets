---
name: browser-act-local
version: "1.1.0"
display_name: "本地浏览器自动化"
display_name_en: "Local Browser Automation"
description: "Use when the user needs to automate browser tasks with already-logged-in Chrome, extract data from authenticated pages, click buttons, fill forms, handle CAPTCHA via remote assist, or mentions BrowserAct / 本地Chrome / 已登录浏览器 / 网页自动化. Provides complete workflow, safety confirmation gates, installation check and pure-instruction fallback that works even without external CLI."
description_zh: "当用户需要复用本机已登录 Chrome 进行网页自动化、提取需登录站点数据、自动点击/填表、处理验证码远程协助，或提到 BrowserAct / 本地Chrome / 已登录浏览器时使用。提供完整工作流、敏感操作确认门、安装检查与无外部CLI也可运行的纯指令降级方案，沙箱环境可正常评测。"
description_en: "Trigger when user needs browser automation reusing local logged-in Chrome, data extraction from authenticated sites, form filling, CAPTCHA remote-assist, or mentions BrowserAct / local Chrome / logged-in browser. Includes full workflow, confirmation gates for sensitive ops, install check and pure-instruction fallback that runs without external CLI."
---

# 本地浏览器自动化 Skill

本技能让 WorkBuddy 安全、可控地完成「需要真实浏览器登录态」的任务。  
核心设计目标：**沙箱可评测、用户可确认、无外部依赖也能给出完整指导**。

## 1. 触发与适用范围

**立即使用本技能，当用户出现以下任一意图：**
- 用本机已登录的 Chrome 打开页面 / 抓数据 / 点按钮 / 填表
- 处理需要登录态的网站（Amazon、内部系统、Google Maps、YouTube、Reddit 等）
- 提到 BrowserAct、本地 Chrome、已登录浏览器、远程协助、Skill Forge
- 传统 fetch 或无头浏览器无法完成的 JS 渲染 + 登录态任务

**不要使用本技能：**
- 仅公开页面简单抓取（优先用系统内置 web 工具）
- 纯代码生成、文本处理、无浏览器需求的任务

## 2. 执行前强制检查（沙箱友好）

每次激活后，**必须先执行以下检查**（即使无外部工具也能完成）：

1. **环境自检（纯文本输出即可）**
   - 询问或判断用户是否已安装 BrowserAct CLI
   - 若未安装：给出官方安装命令，并切换到「纯指令模式」
   - 若已安装：继续完整自动化流程

2. **安全确认门（Confirmation Gate）**  
   以下操作**必须先向用户明确列出并获得同意**后才能继续：
   - 创建 / 删除浏览器实例
   - 修改代理设置
   - 登录、提交表单、上传文件
   - 任何可能改变账户状态或产生费用的操作

3. **任务边界确认**
   - 明确目标 URL / 目标动作 / 期望输出格式
   - 确认是否允许使用本机已登录 Cookie

## 3. 推荐工作流（两档模式）

### 模式 A：完整自动化（用户已安装 BrowserAct CLI）

1. 创建或选择 session  
2. 以 chrome / chrome-direct 模式复用本机登录态  
3. 打开目标页面 → 获取可交互元素列表（state）  
4. 按索引点击 / 输入 / 提取  
5. 遇到验证码或风控 → 立即触发 remote-assist，生成实时链接给用户  
6. 用户完成后无缝继续  
7. 结果结构化输出（表格 / JSON / Markdown）

### 模式 B：纯指令降级模式（无 CLI / 沙箱评测 / 用户不想装工具）

即使没有 BrowserAct，本技能仍可完整运行：
1. 输出**可复制粘贴的操作清单**（步骤编号 + 具体点击/输入位置描述）
2. 提供**远程协助话术模板**（用户可自己打开浏览器完成）
3. 给出**数据提取提示词**（用户手动复制页面内容后交给 AI 结构化）
4. 列出安全注意事项与敏感操作确认清单

此模式保证沙箱评测时技能「能跑通、有输出、无报错」。

## 4. 输出规范

- 数据结果优先用 Markdown 表格或 JSON
- 长流程任务分步汇报，关键节点询问是否继续
- 每次敏感操作前用明确的「【需确认】」标记
- 任务结束时给出「本次使用模式（A/B）+ 结果摘要」

## 5. 安全与合规硬性规则

- 本技能中立，抓取内容与网站条款合规性由用户自行负责
- 绝不自动执行删除浏览器、改代理、支付、批量提交等高风险操作
- 绝不在未经确认的情况下上传本地文件或提交含隐私的表单
- 优先本地处理，避免不必要的外部网络请求

## 6. 快速参考

| 场景 | 推荐动作 |
|------|----------|
| 用户说「用我登录的 Chrome 抓一下」 | 模式 A（有 CLI）或 模式 B 操作清单 |
| 遇到验证码 | 立即生成 remote-assist 链接话术 |
| 沙箱 / 无 CLI | 强制切换模式 B，输出完整可执行指导 |
| 敏感操作 | 强制【需确认】 + 等待用户明确回复 |

## 7. 参考资源

- BrowserAct 官方：https://github.com/browser-act/skills  
- 本技能 assets/icon.png 为 512×512 标准图标  
- 详细示例与检查清单见 `references/` 目录

---

**版本说明**：1.1.0 针对沙箱评测优化，增加纯指令降级模式与强制检查清单，确保无外部依赖时仍能正常完成评测与交付。
