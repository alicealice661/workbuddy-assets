---
name: local-browser-automation
display_name: "浏览器自动化"
display_name_en: "Browser Automation"
description: 调用本地默认浏览器（Chrome/Edge）自动执行网页任务，适用于网页自动化场景：用浏览器打开/操作网页、自动填表点击提交、网页截图、抓取网页内容或表格、自动登录后操作、复用现有登录态/会话/Cookie 免重复登录、并行批量处理多个网页任务（可配置并发）、任务队列管理与失败重试。触发词：浏览器自动化、用浏览器打开网页、自动操作网页、自动登录、批量打开链接、批量下载、批量填表、模拟点击、网页截图、抓取网页数据、复用登录态、复用 Cookie、并发浏览任务、网页任务队列、网页 UI 自动化、爬取网页。英文触发：browser automation, web scraping, login-state reuse, batch web tasks, automated form filling, headless browser, Playwright。
description_zh: 调用本地默认浏览器自动执行网页任务，复用现有登录态、支持并行批量与失败重试
description_en: Automate web tasks via the local default browser (Chrome/Edge) with reusable login state, parallel batch execution, and failure retry
examples_zh:
  - "用浏览器打开百度搜索关键词并截图保存结果"
  - "登录公司后台，批量导出本月所有报表"
  - "同时抓取 10 个已登录页面的标题，5 路并发"
examples_en:
  - "Open Baidu, search for a keyword, and save a screenshot of the results"
  - "Log into the company admin dashboard and batch-export all reports for this month"
  - "Fetch titles from 10 logged-in pages with 5-way concurrency"
version: "1.0.2"
visibility: "public"
agent_created: true
---

# 浏览器自动化（Browser Automation）

## 概述

本 skill 提供一套**复用本地默认浏览器登录态**的网页自动化引擎，核心脚本为 `scripts/browser_automation.py`。它解决三个高频痛点：

1. **免重复登录**：通过持久化 Profile / storage_state / CDP 连接三种方式复用已有登录态（Cookie、localStorage、会话）。
2. **并行批量**：`asyncio` 队列 + 信号量实现并发消费，`max_concurrency` 可配置。
3. **队列 + 重试**：任务入队 → 并发执行 → 逐任务结果（成功/失败/重试次数/耗时），失败按指数退避自动重试。

## 何时使用

- 用户要求"用浏览器自动做某事"（打开网页、填表、点击、抓取、截图）。
- 目标网站需要登录，且希望复用已有登录态而非重新登录。
- 需要同时处理多个网页任务（批量抓取、批量操作），并希望控制并发量。
- 需要任务队列、失败重试、结果汇总的能力。

不适用：桌面客户端 UI 自动化（应使用 Windows UI Automation）、非 Chromium 深度定制场景。

## 快速开始

1. 安装依赖（无需下载 Chromium，复用系统 Chrome/Edge）：
   ```bash
   pip install playwright pyyaml
   ```
2. 首次使用建议先有头模式跑一次，确认登录态落盘（默认 Profile 目录为 `~/.workbuddy/state/browser-automation/profile`）。
3. 两条使用路径：
   - **命令行（声明式任务）**：
     ```bash
     python scripts/browser_automation.py \
       --config assets/config.example.yaml \
       --tasks assets/example_tasks.json
     ```
   - **Python API**：
     ```python
     from browser_automation import BrowserAutomation, AutomationConfig
     ```

## 试试这样用

**场景：批量抓取多个网页，3 路并发，自动复用登录态。**

1. 安装依赖后，先用示例任务跑一次（无需登录也能立刻看到并发与结果汇总）：
   ```bash
   python scripts/browser_automation.py \
     --tasks assets/example_tasks.json \
     --concurrency 3
   ```
   控制台逐行打印 3 个任务的结果：`✅/⛔ 任务名 | success/failed | 尝试 N 次 | 耗时 X.XXs`。

2. 要复用登录态跑真实网站（后台、网盘、办公系统等），首次用**有头模式登录一次**，登录态即永久落盘：
   ```python
   import asyncio
   from browser_automation import BrowserAutomation, AutomationConfig

   async def main():
       async with BrowserAutomation(AutomationConfig(headless=False)) as engine:
           page = await engine.new_page()
           await page.goto("https://你的目标网站.com/login")
           input("登录完成后按回车继续……")
       print("登录态已保存，之后运行（含批量并发）无需再登录")

   asyncio.run(main())
   ```

3. 之后批量执行时登录态自动复用。例如并行抓取 10 个已登录页面：
   ```python
   async def grab(page, context, i):
       await page.goto(f"https://你的目标网站.com/page/{i}")
       return await page.title()

   async with BrowserAutomation(AutomationConfig(max_concurrency=5)) as engine:
       for r in await engine.run_batch([grab] * 10):
           print(r.status, r.result, f"重试{r.attempts}次")
   ```

## 核心工作流

### 步骤 1：确认登录态复用方式

三种模式按需选择（详见 `references/config_reference.md`）：

| 模式 | 适用场景 | 配置 |
|------|----------|------|
| 持久化 Profile（默认） | 登录一次、永久复用 | 不填或指定 `user_data_dir` |
| storage_state | Cookie 显式导入/导出、需要 context 隔离 | `storage_state` + `new_context_per_task=true` |
| CDP 连接 | 浏览器已打开且已登录 | `cdp_url` |

默认（持久化 Profile）即可满足绝大多数"复用登录态"需求，无需额外配置。

### 步骤 2：定义任务

任务二选一：
- **Python 可调用对象**：`async def task(page, context, index) -> Any`，最灵活。
- **声明式 dict**：`{"name", "url", "steps": [...]}`，支持 goto/click/fill/extract/screenshot 等 15 种 action，详见 `references/usage_examples.md`。

### 步骤 3：执行并处理结果

```python
async with BrowserAutomation(AutomationConfig(max_concurrency=4, max_retries=3)) as engine:
    results = await engine.run_batch(tasks, concurrency=4)
```

`run_batch` 返回与输入顺序一致的 `TaskResult` 列表，每个含 `status/result/error/attempts/duration`。

## 关键 API 速查

- `AutomationConfig`：全部配置项（并发、重试、登录态、浏览器路径），见 `references/config_reference.md`。
- `BrowserAutomation.start() / close()`：启动/关闭引擎；支持 `async with` 上下文管理器。
- `BrowserAutomation.new_page()`：从共享 context 新建 page（自动携带登录态）。
- `BrowserAutomation.run(task)`：单任务（带重试）。
- `BrowserAutomation.run_batch(tasks, concurrency=..., on_result=...)`：并行批量 + 队列 + 重试。
- `BrowserAutomation.save_storage_state(path)`：导出当前 Cookie。
- `load_config(path)` / `load_tasks(path)`：加载 YAML/JSON 配置与任务。

## 注意事项

- 复用的是系统 Chrome/Edge，**无需** `playwright install`。
- 复用登录态建议**有头模式**（`headless=false`），避免被反自动化识别；可加 `--disable-blink-features=AutomationControlled`。
- 不要指向日常浏览器真实的 `User Data` 目录（会被占用导致启动失败），使用专用 Profile 目录（默认目录即专用）。
- CDP 连接需目标浏览器以 `--remote-debugging-port=9222` 启动，且 `close_browser_on_exit=false`。
- 重试仅针对瞬态错误（超时/网络/导航失败等），业务错误直接失败，避免无谓重试。

## 资源

- `scripts/browser_automation.py` — 核心引擎（库 + CLI 一体，可独立运行）。
- `references/config_reference.md` — 全部配置项、三种运行模式、常见坑。
- `references/usage_examples.md` — Python API 与命令行完整示例、声明式 action 一览。
- `assets/config.example.yaml` — 可复制的示例配置。
- `assets/example_tasks.json` — 可复制的声明式任务示例。
- `assets/requirements.txt` — 依赖清单。
