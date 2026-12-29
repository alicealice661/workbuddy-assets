# 使用示例（Usage Examples）

以下示例覆盖两种使用方式：**Python API**（推荐）与**命令行 + 声明式任务**。所有示例默认已 `pip install playwright`。

## 0. 安装

```bash
pip install playwright pyyaml
```

无需 `playwright install` —— 引擎直接复用系统里已安装的 Chrome/Edge。

---

## 一、Python API

### 示例 1：复用登录态 + 并行批量（核心场景）

```python
import asyncio
from browser_automation import BrowserAutomation, AutomationConfig

async def fetch_title(page, context, index):
    # page 已处于共享 context 中，自动携带登录态
    await page.goto(f"https://example.com/page/{index}")
    return await page.title()

async def main():
    # 不传 user_data_dir 时，默认使用 ~/.workbuddy/state/browser-automation/profile
    config = AutomationConfig(max_concurrency=5, max_retries=3)
    tasks = [fetch_title for _ in range(10)]   # 10 个任务，5 路并发

    async with BrowserAutomation(config) as engine:
        results = await engine.run_batch(tasks)  # 默认并发取配置值

    for r in results:
        print(r.status, r.name, r.result, f"{r.attempts}次", f"{r.duration:.2f}s")

asyncio.run(main())
```

### 示例 2：首次登录后导出 Cookie，之后复用

```python
import asyncio
from browser_automation import BrowserAutomation, AutomationConfig

async def main():
    # 第一段：有头模式下人工登录，随后导出 storage_state
    async with BrowserAutomation(AutomationConfig(headless=False)) as engine:
        page = await engine.new_page()
        await page.goto("https://example.com/login")
        print("请在浏览器中完成登录，登录后按回车继续...")
        await asyncio.to_thread(input)  # 阻塞等待人工登录
        await engine.save_storage_state("./storage_state.json")
        print("Cookie 已导出到 ./storage_state.json")

    # 第二段：后续任务通过 storage_state 复用登录态（可多 context 隔离）
    cfg = AutomationConfig(
        storage_state="./storage_state.json",
        new_context_per_task=True,   # 每任务独立 context
        max_concurrency=3,
        headless=True,
    )
    async with BrowserAutomation(cfg) as engine:
        results = await engine.run_batch([fetch_data for _ in range(6)])
        print(sum(1 for r in results if r.status == "success"), "成功")

asyncio.run(main())
```

### 示例 3：CDP 连接已登录浏览器（零改动复用会话）

```python
import asyncio
from browser_automation import BrowserAutomation, AutomationConfig

async def main():
    # 前提：先完全退出 Chrome，再用如下命令启动一次（之后保持运行即可）：
    #   chrome.exe --remote-debugging-port=9222
    cfg = AutomationConfig(
        cdp_url="http://127.0.0.1:9222",
        close_browser_on_exit=False,   # 不要关掉用户正在用的浏览器
        max_concurrency=2,
    )
    async with BrowserAutomation(cfg) as engine:
        page = await engine.new_page()
        await page.goto("https://example.com/dashboard")
        print(await page.title())

asyncio.run(main())
```

### 示例 4：声明式任务 dict（与 CLI 同源）

```python
import asyncio
from browser_automation import BrowserAutomation

tasks = [
    {
        "name": "搜索",
        "url": "https://www.baidu.com",
        "steps": [
            {"action": "fill", "selector": "#kw", "value": "hello"},
            {"action": "click", "selector": "#su"},
            {"action": "wait_for_selector", "selector": "#content_left"},
            {"action": "extract", "selector": "#content_left", "attr": "innerText", "name": "结果"},
        ],
    },
]

async def main():
    async with BrowserAutomation() as engine:
        results = await engine.run_batch(tasks, concurrency=2)
        print(results[0].result)

asyncio.run(main())
```

### 示例 5：实时回调（逐任务汇报 / 落盘）

```python
async def on_result(result):
    print(f"完成: {result.name} -> {result.status}")

results = await engine.run_batch(tasks, on_result=on_result)
```

### 示例 6：显式指定浏览器（不依赖自动探测）

```python
cfg = AutomationConfig(
    executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    user_data_dir=r"C:\Users\me\.workbuddy\state\browser-automation\profile",
    max_concurrency=4,
)
```

---

## 二、命令行 + 声明式任务

### 快速开始

```bash
python scripts/browser_automation.py \
  --config assets/config.example.yaml \
  --tasks assets/example_tasks.json \
  --out results.json
```

### 任务文件格式

顶层可以是任务数组，或带 `concurrency` 的对象：

```json
{
  "concurrency": 3,
  "tasks": [
    {
      "name": "任务名",
      "url": "https://example.com",
      "steps": [
        {"action": "fill",  "selector": "#q", "value": "关键词"},
        {"action": "click", "selector": "#btn"},
        {"action": "extract", "selector": ".result", "attr": "innerText", "name": "结果"},
        {"action": "screenshot", "path": "./out.png"}
      ]
    }
  ]
}
```

### 支持的声明式 action

| action | 关键参数 | 说明 |
|--------|----------|------|
| `goto` | `url` | 打开页面 |
| `click` | `selector` | 点击元素 |
| `fill` | `selector`, `value` | 填入文本 |
| `type` | `selector`, `text`, `delay` | 逐字输入 |
| `press` | `selector`, `key` | 按键（Enter/Tab...） |
| `select` | `selector`, `value` | 下拉选择 |
| `check` / `uncheck` | `selector` | 勾选/取消勾选 |
| `hover` | `selector` | 悬停 |
| `wait` / `sleep` | `ms` 或 `selector` | 等待 N 毫秒或等元素出现 |
| `wait_for_selector` | `selector`, `state` | 等元素可见/附加等 |
| `scroll` | `y` | 纵向滚动 |
| `evaluate` | `script` | 执行 JS |
| `extract` | `selector`, `attr`, `name` | 提取文本/属性，结果写入 `name` |
| `screenshot` | `path`, `full_page` | 截图 |

`extract` 的 `attr` 支持：`text`/`innerText`（默认）、`innerHTML`、`value`、`href` 及任意 HTML 属性名。

### 命令行参数

| 参数 | 说明 |
|------|------|
| `--config` | 配置文件（JSON/YAML），见 config_reference.md |
| `--tasks` | 声明式任务文件（JSON/YAML），必填 |
| `--concurrency` | 并发数，覆盖配置文件 |
| `--headless` | 无头模式 |
| `--profile` | 持久化 Profile 目录（复用登录态） |
| `--cdp` | 连接已运行浏览器的 CDP 地址 |
| `--storage-state` | storage_state JSON 路径 |
| `--out` | 结果 JSON 输出路径 |

---

## 三、结果结构

每个任务返回 `TaskResult`，字段：

```python
TaskResult(
    index=0,                 # 任务序号
    name="搜索",             # 任务名
    status="success",        # success / failed / cancelled
    result={...},            # 任务返回值 / extract 汇总
    error=None,              # 失败原因（含异常类型与信息）
    attempts=2,              # 实际执行次数（1 首次 + N 重试）
    duration=3.14,           # 总耗时（秒，含重试）
)
```

CLI 的 `--out` 会输出等价 JSON 数组（`to_dict()`）。

## 四、完整最小可运行脚本

```python
import asyncio
from browser_automation import BrowserAutomation, AutomationConfig

async def task(page, context, index):
    await page.goto("https://www.baidu.com")
    return await page.title()

async def main():
    cfg = AutomationConfig(max_concurrency=3, max_retries=2)
    async with BrowserAutomation(cfg) as engine:
        results = await engine.run_batch([task] * 6)
    for r in results:
        print(r.status, r.result)

if __name__ == "__main__":
    asyncio.run(main())
```
