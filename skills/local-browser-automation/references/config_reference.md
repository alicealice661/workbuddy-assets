# 配置说明（Configuration Reference）

本文件是 `browser_automation.py` 引擎的全部配置项说明。所有字段均可省略，省略时使用内置默认值。配置可通过三种方式提供：

1. **Python API**：直接构造 `AutomationConfig(...)` 或 `AutomationConfig.from_dict(dict)`
2. **YAML/JSON 文件**：`load_config(path)` 读取，配合 CLI 的 `--config` 使用
3. **CLI 参数**：`--concurrency` / `--headless` / `--profile` / `--cdp` / `--storage-state` 覆盖文件配置

## 浏览器 / 登录态

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `executable_path` | str | `None` | 浏览器可执行文件绝对路径。不填则自动探测本地默认浏览器（Windows 读注册表 + 常见路径回退；macOS/Linux 常见路径）。 |
| `channel` | str | `None` | 显式指定浏览器通道：`chrome` / `msedge` / `chromium`。与 `executable_path` 二选一，交给 Playwright 定位。 |
| `user_data_dir` | str | `~/.workbuddy/state/browser-automation/profile` | **持久化 Profile 目录**。登录态（Cookie、localStorage、会话）自动落盘到该目录，跨运行永久复用，无需重复登录。这是"复用登录态"的默认推荐方式。 |
| `storage_state` | str | `None` | storage_state JSON 路径。用于 Cookie 导入/导出。普通 launch 模式下（见下文"三种运行模式"）从该文件加载 Cookie；调用 `save_storage_state()` 可导出当前 Cookie。 |
| `headless` | bool | `false` | 无头模式。复用登录态时建议保持 `false`（有头），避免被网站反自动化识别。 |
| `cdp_url` | str | `None` | 连接一个**已在运行且已登录**的浏览器实例，如 `http://127.0.0.1:9222`。连接后直接复用其现有会话，零改动。 |
| `viewport` | dict | `None` | 视口 `{width, height}`。`None` 表示跟随浏览器窗口大小。 |
| `user_agent` | str | `None` | 自定义 User-Agent。 |
| `extra_args` | list | `[]` | 额外浏览器启动参数，如 `["--disable-blink-features=AutomationControlled"]`。 |

## 并发 / 队列

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `max_concurrency` | int | `4` | **最大并发任务数**。引擎内部用 `asyncio.Queue` + `asyncio.Semaphore` 实现，任务入队后由 N 个 worker 并发消费。 |
| `task_timeout` | float | `60.0` | 单任务总超时（秒）。超时视为一次失败，进入重试流程。 |
| `default_timeout` | int | `30000` | Playwright 元素等待超时（毫秒）。 |
| `navigation_timeout` | int | `60000` | 页面导航超时（毫秒）。 |

## 失败重试

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `max_retries` | int | `3` | 失败重试次数（不含首次执行，即最多执行 `1 + max_retries` 次）。 |
| `retry_delay` | float | `1.0` | 首次重试前的等待（秒）。 |
| `backoff_factor` | float | `2.0` | 指数退避倍数：第 n 次重试等待 `retry_delay * backoff_factor^(n-1)`，如 1s → 2s → 4s。 |
| `retryable_error_patterns` | list | 见脚本常量 | 判定"可重试"的错误特征。对异常文本做**小写子串匹配**，命中任一即重试；未命中则直接判失败不再重试。默认包含 timeout、net::err、navigation failed、target closed、connection closed、websocket 等瞬态网络/导航错误。 |

重试语义说明：**仅对瞬态错误重试**。业务性错误（如元素不存在、断言不通过）不会命中默认特征，直接失败，避免无效重试拖慢整批任务。

## 隔离

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `new_context_per_task` | bool | `false` | 是否每个任务使用独立 context。默认 `false`：所有任务共享一个 context（共享登录态，最省资源、最符合"复用登录态"）。设为 `true` 时每个任务独立 context，适合需要 Cookie 隔离的场景，但需配合 `storage_state` 才有登录态。 |
| `close_browser_on_exit` | bool | `true` | 引擎结束时是否关闭浏览器。CDP 模式下建议设为 `false`，避免关掉用户正在使用的浏览器。 |

## 三种运行模式（登录态复用方式）

引擎在 `start()` 时按以下优先级选择模式：

1. **CDP 连接模式**（`cdp_url` 已设置）
   - `connect_over_cdp` 连接已运行浏览器，直接复用其现有会话。
   - 前提：目标浏览器需以 `--remote-debugging-port=9222` 启动。若浏览器已打开但未带该参数，新起的带参进程只会打开新标签页而不会启用调试端口，需先完全退出浏览器再用带参命令启动。
   - 注意：`close_browser_on_exit` 应设为 `false`。

2. **持久化 Profile 模式**（默认，`user_data_dir` 存在且未开启每任务隔离）
   - `launch_persistent_context` 指向专用 Profile 目录，登录态自动落盘、永久复用。
   - 首次使用时登录一次，后续运行直接复用。
   - 所有任务共享该 context，天然并发复用同一登录态。

3. **普通 launch 模式**（`new_context_per_task=true` 或未指定 Profile）
   - `launch` 启动浏览器，用 `new_context(storage_state=...)` 创建 context。
   - 配合 `storage_state` 文件实现 Cookie 复用，并支持多 context 隔离。

## 关于"本地默认浏览器"

- 引擎复用的是**系统里已安装的 Chrome / Edge / Chromium**（通过 `executable_path` 或 `channel`），不会下载 Playwright 自带的 Chromium，因此无需 `playwright install`。
- 自动探测顺序（Windows）：注册表默认浏览器 → Chrome → Edge；macOS/Linux 走常见路径 / `PATH`。
- 无法复用 Firefox 的 CDP（CDP 是 Chromium 协议），Firefox 仅支持持久化 Profile 与 storage_state 两种模式；当前引擎以 Chromium 系为主要目标。

## 常见坑

- **Profile 目录被占用**：若目标 Profile 正被正在运行的 Chrome 使用，`launch_persistent_context` 会失败。请使用专用 Profile 目录（默认目录即专用），不要指向日常浏览器的真实 `User Data` 目录。
- **无头被识别**：部分网站对 `headless` 检测严格，复用登录态且要长期稳定时保持有头模式，并可加 `--disable-blink-features=AutomationControlled`。
- **Windows 控制台中文乱码**：CLI 输出含中文时，可设 `PYTHONIOENCODING=utf-8`。
