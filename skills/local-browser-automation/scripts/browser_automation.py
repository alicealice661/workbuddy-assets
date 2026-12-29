# -*- coding: utf-8 -*-
"""
浏览器自动化引擎（Browser Automation Engine）
==============================================

核心能力：
  1. 复用本地默认浏览器的登录态（会话 / Cookie），无需重复登录
     - 持久化 Profile 模式：launch_persistent_context，登录一次、永久复用
     - storage_state 模式：把 Cookie 导出 / 导入 JSON
     - CDP 模式：直接连接一个已在运行、且已登录的浏览器实例
  2. 并行批量操作：asyncio 队列 + 信号量实现并发控制，`max_concurrency` 可配置
  3. 任务队列管理：入队 → 并发消费 → 逐任务结果（成功/失败/重试次数/耗时）
  4. 失败重试：指数退避重试，可配置重试次数与可重试错误特征

两种使用方式：
  A. Python API（推荐，最灵活）：
        from browser_automation import BrowserAutomation, AutomationConfig
  B. 命令行 + 声明式任务（JSON/YAML）：
        python browser_automation.py --config config.yaml --tasks tasks.json

依赖：pip install playwright （需安装，无需下载 Chromium，直接复用系统 Chrome/Edge）
"""
from __future__ import annotations

import asyncio
import inspect
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable, Awaitable, Optional

try:
    from playwright.async_api import async_playwright, TimeoutError as PWTimeoutError
except ImportError:  # pragma: no cover
    async_playwright = None
    PWTimeoutError = None

# ---------------------------------------------------------------------------
# 常量与默认值
# ---------------------------------------------------------------------------

DEFAULT_PROFILE_DIR = os.path.join(
    os.path.expanduser("~"), ".workbuddy", "state", "browser-automation", "profile"
)

# 默认判定为"可重试"的错误特征（对异常文本做小写子串匹配）
DEFAULT_RETRYABLE_PATTERNS = (
    "timeout",
    "timed out",
    "net::err",
    "net::err_",
    "navigation failed",
    "target closed",
    "session closed",
    "connection closed",
    "connection refused",
    "websocket",
    "context was destroyed",
    "browser has been closed",
    "page crashed",
    "protocol error",
    "temporarily unavailable",
    "503",
    "429",
)

# Windows 下常见浏览器可执行文件路径（按优先级）
_WIN_BROWSER_PATHS = (
    ("chrome", os.path.join(os.environ.get("PROGRAMFILES", "C:\\Program Files"), "Google", "Chrome", "Application", "chrome.exe")),
    ("chrome", os.path.join(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)"), "Google", "Chrome", "Application", "chrome.exe")),
    ("chrome", os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe")),
    ("msedge", os.path.join(os.environ.get("PROGRAMFILES", "C:\\Program Files"), "Microsoft", "Edge", "Application", "msedge.exe")),
    ("msedge", os.path.join(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)"), "Microsoft", "Edge", "Application", "msedge.exe")),
)

_MAC_BROWSER_PATHS = (
    ("chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    ("msedge", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    ("chromium", "/Applications/Chromium.app/Contents/MacOS/Chromium"),
)

_LINUX_BROWSER_CMDS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge")


# ---------------------------------------------------------------------------
# 异常
# ---------------------------------------------------------------------------

class BrowserAutomationError(RuntimeError):
    """引擎运行期错误基类。"""


class BrowserNotAvailableError(BrowserAutomationError):
    """找不到可用的本地浏览器。"""


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------

@dataclass
class AutomationConfig:
    """浏览器自动化引擎的配置。

    字段含义与默认值见 references/config_reference.md。
    """

    # ---- 浏览器 / 登录态 ----
    executable_path: Optional[str] = None      # 浏览器可执行文件路径；None 则自动探测默认浏览器
    channel: Optional[str] = None              # 显式指定 channel：'chrome' | 'msedge' | 'chromium'
    user_data_dir: Optional[str] = None        # 持久化 Profile 目录；None 时使用内置默认目录
    storage_state: Optional[str] = None        # storage_state JSON 路径（Cookie 导入/导出）
    headless: bool = False                     # 无头模式
    cdp_url: Optional[str] = None              # 连接已运行浏览器的 CDP 地址，如 http://127.0.0.1:9222
    viewport: Optional[dict] = None            # 视口 {width, height}；None 表示跟随窗口
    user_agent: Optional[str] = None           # 自定义 UA
    extra_args: list = field(default_factory=list)  # 额外浏览器启动参数

    # ---- 并发 / 队列 ----
    max_concurrency: int = 4                   # 最大并发任务数
    task_timeout: float = 60.0                 # 单任务总超时（秒）
    default_timeout: float = 30_000            # Playwright 元素等待超时（毫秒）
    navigation_timeout: float = 60_000         # 页面导航超时（毫秒）

    # ---- 重试 ----
    max_retries: int = 3                       # 失败重试次数（不含首次，即最多执行 1+max_retries 次）
    retry_delay: float = 1.0                   # 首次重试等待（秒）
    backoff_factor: float = 2.0                # 指数退避倍数
    retryable_error_patterns: list = field(
        default_factory=lambda: list(DEFAULT_RETRYABLE_PATTERNS)
    )                                          # 可重试错误特征（小写子串）

    # ---- 隔离 ----
    new_context_per_task: bool = False         # 是否每个任务独立 context（默认共享一个 context 复用登录态）
    close_browser_on_exit: bool = True         # 结束后是否关闭浏览器（CDP 模式默认不关）

    @classmethod
    def from_dict(cls, d: dict) -> "AutomationConfig":
        """从 dict 构造，忽略未知键。"""
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in (d or {}).items() if k in known})


# ---------------------------------------------------------------------------
# 任务与结果
# ---------------------------------------------------------------------------

# 任务可以是：
#   - 可调用对象（同步或异步函数），签名 fn(page, context, index) -> Any
#   - 声明式 dict：{"name": ..., "url": ..., "steps": [...]}
Task = Any


@dataclass
class TaskResult:
    index: int
    name: str
    status: str            # 'success' | 'failed' | 'cancelled'
    result: Any = None
    error: Optional[str] = None
    attempts: int = 0      # 实际执行次数
    duration: float = 0.0  # 总耗时（秒，含重试）

    def to_dict(self) -> dict:
        d = asdict(self)
        # 结果可能不可 JSON 序列化，做兜底
        try:
            json.dumps(d["result"])
        except (TypeError, ValueError):
            d["result"] = str(d["result"])
        return d


# ---------------------------------------------------------------------------
# 默认浏览器探测
# ---------------------------------------------------------------------------

def detect_default_browser() -> tuple[str, str]:
    """探测本地默认浏览器，返回 (executable_path, channel)。

    优先读取操作系统默认浏览器，失败时按常见安装路径回退。
    找不到时抛出 BrowserNotAvailableError。
    """
    # 1) 显式尝试系统默认浏览器（Windows 注册表）
    if sys.platform == "win32":
        try:
            import subprocess
            out = subprocess.run(
                ["reg", "query",
                 r"HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice",
                 "/v", "ProgId"],
                capture_output=True, text=True, timeout=5,
            ).stdout
            low = out.lower()
            if "chrome" in low:
                for channel, p in _WIN_BROWSER_PATHS:
                    if channel == "chrome" and os.path.exists(p):
                        return p, "chrome"
            if "edge" in low or "msedge" in low:
                for channel, p in _WIN_BROWSER_PATHS:
                    if channel == "msedge" and os.path.exists(p):
                        return p, "msedge"
            if "firefox" in low:
                for p in (r"C:\Program Files\Mozilla Firefox\firefox.exe",
                          r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"):
                    if os.path.exists(p):
                        return p, "firefox"
        except Exception:
            pass

    # 2) 常见安装路径回退
    candidates: list[tuple[str, str]] = []
    if sys.platform == "win32":
        candidates = [p for p in _WIN_BROWSER_PATHS]
    elif sys.platform == "darwin":
        candidates = list(_MAC_BROWSER_PATHS)
    else:
        for cmd in _LINUX_BROWSER_CMDS:
            found = shutil.which(cmd)
            if found:
                channel = "msedge" if "edge" in cmd else "chrome"
                return found, channel

    for channel, p in candidates:
        if p and os.path.exists(p):
            return p, channel

    raise BrowserNotAvailableError(
        "未找到本地浏览器。请安装 Chrome/Edge，或在配置中显式指定 executable_path。"
    )


def resolve_browser(config: AutomationConfig) -> tuple[str, str]:
    """解析最终使用的 (executable_path, channel)。"""
    if config.executable_path:
        return config.executable_path, config.channel or ""
    if config.channel:
        # 仅指定 channel，交给 Playwright 定位
        return "", config.channel
    return detect_default_browser()


# ---------------------------------------------------------------------------
# 声明式任务执行器（简单动作 DSL）
# ---------------------------------------------------------------------------

async def _run_declarative(page, task: dict) -> dict:
    """执行声明式任务 dict，返回提取结果。

    步骤格式：{"action": "...", ...}
    支持的 action：goto / click / fill / type / press / select / check / uncheck /
                  hover / wait / wait_for_selector / scroll / evaluate / extract / screenshot
    """
    steps = task.get("steps", [])
    url = task.get("url")
    extracted: dict = {}

    if url:
        await page.goto(url)

    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise BrowserAutomationError(f"步骤必须是 dict，第 {i} 个步骤为 {type(step)}")
        action = step.get("action", "").lower().strip()
        key = step.get("name") or f"step_{i}"

        if action == "goto":
            await page.goto(step.get("url"), timeout=step.get("timeout", 60_000))
        elif action == "click":
            await page.click(step["selector"], timeout=step.get("timeout", 30_000))
        elif action == "fill":
            await page.fill(step["selector"], step.get("value", ""), timeout=step.get("timeout", 30_000))
        elif action == "type":
            await page.type(step["selector"], step.get("text", ""), delay=step.get("delay", 0))
        elif action == "press":
            await page.press(step["selector"], step["key"])
        elif action == "select":
            await page.select_option(step["selector"], step["value"])
        elif action == "check":
            await page.check(step["selector"])
        elif action == "uncheck":
            await page.uncheck(step["selector"])
        elif action == "hover":
            await page.hover(step["selector"])
        elif action in ("wait", "sleep"):
            ms = step.get("ms", step.get("timeout", 1000))
            if "selector" in step:
                await page.wait_for_selector(step["selector"], timeout=step.get("timeout", 30_000))
            else:
                await asyncio.sleep(ms / 1000.0)
        elif action == "wait_for_selector":
            await page.wait_for_selector(step["selector"], state=step.get("state", "visible"),
                                         timeout=step.get("timeout", 30_000))
        elif action == "scroll":
            await page.evaluate("(y) => window.scrollBy(0, y)", step.get("y", 0))
        elif action == "evaluate":
            await page.evaluate(step["script"])
        elif action == "extract":
            sel = step["selector"]
            attr = step.get("attr", "text")
            el = await page.query_selector(sel)
            if el is None:
                value = None
            elif attr in ("text", "innerText"):
                value = await el.inner_text()
            elif attr == "innerHTML":
                value = await el.inner_html()
            elif attr == "value":
                value = await el.input_value()
            else:
                value = await el.get_attribute(attr)
            extracted[key] = value
        elif action == "screenshot":
            path = step["path"]
            await page.screenshot(path=path, full_page=step.get("full_page", False))
            extracted[key] = path
        else:
            raise BrowserAutomationError(f"未知 action: {action!r}")

    # 显式 return 结果（供 extract 汇总或自定义）
    result = task.get("return")
    if result is not None:
        extracted["__return__"] = result
    return extracted


# ---------------------------------------------------------------------------
# 引擎主体
# ---------------------------------------------------------------------------

class BrowserAutomation:
    """浏览器自动化引擎：复用登录态 + 并行批量 + 队列 + 重试。"""

    def __init__(self, config: Optional[AutomationConfig] = None, **kwargs):
        if config is None:
            config = AutomationConfig(**kwargs)
        elif kwargs:
            # 允许以关键字参数覆盖
            for k, v in kwargs.items():
                if hasattr(config, k):
                    setattr(config, k, v)
        self.config = config
        self._pw = None
        self._browser = None
        self._shared_context = None
        self._owns_browser = True

    # ------------------------------------------------------------------ 生命周期

    async def start(self):
        """启动 / 连接浏览器。"""
        if async_playwright is None:
            raise BrowserAutomationError(
                "缺少 playwright 依赖。请先执行：pip install playwright"
            )
        self._pw = await async_playwright().start()

        cfg = self.config
        exe_path, channel = resolve_browser(cfg)
        args = list(cfg.extra_args)

        # 模式一：CDP 连接已运行浏览器（直接复用现有会话）
        if cfg.cdp_url:
            self._browser = await self._pw.chromium.connect_over_cdp(cfg.cdp_url)
            self._owns_browser = False
            self._shared_context = (
                self._browser.contexts[0] if self._browser.contexts
                else await self._browser.new_context()
            )
            return self

        # 模式二：持久化 Profile（登录态自动落盘、永久复用）
        user_data_dir = cfg.user_data_dir or DEFAULT_PROFILE_DIR
        if user_data_dir and not cfg.new_context_per_task:
            kwargs = dict(
                user_data_dir=user_data_dir,
                headless=cfg.headless,
                args=args,
            )
            if exe_path:
                kwargs["executable_path"] = exe_path
            if channel:
                kwargs["channel"] = channel
            if cfg.viewport is not None:
                kwargs["viewport"] = cfg.viewport
            else:
                kwargs["no_viewport"] = True
            self._shared_context = await self._pw.chromium.launch_persistent_context(**kwargs)
            self._browser = None
            self._owns_browser = True
            return self

        # 模式三：普通 launch（可多 context 隔离，配合 storage_state）
        kwargs = dict(headless=cfg.headless, args=args)
        if exe_path:
            kwargs["executable_path"] = exe_path
        if channel:
            kwargs["channel"] = channel
        self._browser = await self._pw.chromium.launch(**kwargs)
        self._owns_browser = True
        self._shared_context = await self._new_context()
        return self

    async def close(self):
        """关闭引擎并释放资源。"""
        if self.config.close_browser_on_exit and self._owns_browser:
            if self._browser is not None:
                try:
                    await self._browser.close()
                except Exception:
                    pass
            elif self._shared_context is not None:
                try:
                    await self._shared_context.close()
                except Exception:
                    pass
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:
                pass
        self._browser = None
        self._shared_context = None

    async def __aenter__(self):
        return await self.start()

    async def __aexit__(self, *exc):
        await self.close()

    # ------------------------------------------------------------------ context / page

    async def _new_context(self):
        if self._browser is None:
            raise BrowserAutomationError("当前模式不支持独立 context")
        opts = {}
        if self.config.storage_state and os.path.exists(self.config.storage_state):
            opts["storage_state"] = self.config.storage_state
        if self.config.viewport is not None:
            opts["viewport"] = self.config.viewport
        else:
            opts["no_viewport"] = True
        if self.config.user_agent:
            opts["user_agent"] = self.config.user_agent
        return await self._browser.new_context(**opts)

    async def new_page(self):
        """从共享 context 新建一个 page（共享登录态）。"""
        if self._shared_context is None:
            raise BrowserAutomationError("引擎尚未启动，请先调用 start()")
        page = await self._shared_context.new_page()
        page.set_default_timeout(self.config.default_timeout)
        page.set_default_navigation_timeout(self.config.navigation_timeout)
        return page

    async def save_storage_state(self, path: Optional[str] = None):
        """导出当前共享 context 的 Cookie 到 storage_state JSON。"""
        if self._shared_context is None:
            raise BrowserAutomationError("引擎尚未启动")
        path = path or self.config.storage_state
        if not path:
            raise BrowserAutomationError("未指定 storage_state 路径")
        await self._shared_context.storage_state(path=path)
        return path

    # ------------------------------------------------------------------ 执行

    async def run(self, task: Task, *, retries: Optional[int] = None) -> TaskResult:
        """执行单个任务（带重试）。"""
        if self._shared_context is None and self._browser is None:
            await self.start()
        return await self._run_with_retry(0, task, retries=retries)

    async def run_batch(self, tasks: list[Task], *,
                        concurrency: Optional[int] = None,
                        on_result: Optional[Callable[[TaskResult], Awaitable[None]]] = None,
                        ) -> list[TaskResult]:
        """并行批量执行任务。

        参数：
            tasks:       任务列表
            concurrency: 并发数（默认取配置 max_concurrency）
            on_result:   每个任务完成时的回调（用于实时汇报/落盘）
        返回：与输入顺序一致的 TaskResult 列表。
        """
        if not tasks:
            return []
        if self._shared_context is None and self._browser is None:
            await self.start()

        concurrency = concurrency or self.config.max_concurrency
        concurrency = max(1, int(concurrency))

        queue: asyncio.Queue = asyncio.Queue()
        for i, t in enumerate(tasks):
            queue.put_nowait((i, t))

        results: list[Optional[TaskResult]] = [None] * len(tasks)
        semaphore = asyncio.Semaphore(concurrency)

        async def worker():
            while True:
                try:
                    idx, task = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                try:
                    async with semaphore:
                        results[idx] = await self._run_with_retry(idx, task)
                finally:
                    queue.task_done()
                if on_result is not None and results[idx] is not None:
                    r = on_result(results[idx])
                    if inspect.isawaitable(r):
                        await r

        workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
        await asyncio.gather(*workers, return_exceptions=True)
        return [r for r in results if r is not None]

    async def _run_with_retry(self, idx: int, task: Task,
                              retries: Optional[int] = None) -> TaskResult:
        cfg = self.config
        max_retries = cfg.max_retries if retries is None else retries
        max_retries = max(0, int(max_retries))
        delay = cfg.retry_delay
        attempt = 0
        start = time.monotonic()
        name = self._task_name(task, idx)

        while True:
            attempt += 1
            try:
                result = await asyncio.wait_for(
                    self._execute(idx, task), timeout=cfg.task_timeout
                )
                return TaskResult(
                    index=idx, name=name, status="success",
                    result=result, attempts=attempt,
                    duration=time.monotonic() - start,
                )
            except asyncio.CancelledError:
                return TaskResult(
                    index=idx, name=name, status="cancelled",
                    error="任务被取消", attempts=attempt,
                    duration=time.monotonic() - start,
                )
            except Exception as e:  # noqa: BLE001
                retryable = self._is_retryable(e)
                if attempt <= max_retries and retryable:
                    await asyncio.sleep(delay)
                    delay *= cfg.backoff_factor
                    continue
                return TaskResult(
                    index=idx, name=name, status="failed",
                    error=f"{type(e).__name__}: {e}", attempts=attempt,
                    duration=time.monotonic() - start,
                )

    async def _execute(self, idx: int, task: Task) -> Any:
        """单次执行一个任务，返回结果（无重试）。"""
        if self.config.new_context_per_task:
            ctx = await self._new_context()
            page = await ctx.new_page()
        else:
            ctx = None
            page = await self.new_page()

        page.set_default_timeout(self.config.default_timeout)
        page.set_default_navigation_timeout(self.config.navigation_timeout)

        try:
            if callable(task):
                if inspect.iscoroutinefunction(task):
                    return await task(page, ctx or self._shared_context, idx)
                return await asyncio.to_thread(task, page, ctx or self._shared_context, idx)
            if isinstance(task, dict):
                return await _run_declarative(page, task)
            raise BrowserAutomationError(
                f"不支持的任务类型 {type(task)}，任务需为可调用对象或 dict"
            )
        finally:
            try:
                await page.close()
            except Exception:
                pass
            if ctx is not None:
                try:
                    await ctx.close()
                except Exception:
                    pass

    # ------------------------------------------------------------------ 工具

    def _is_retryable(self, exc: Exception) -> bool:
        msg = str(exc).lower()
        return any(p.lower() in msg for p in self.config.retryable_error_patterns)

    @staticmethod
    def _task_name(task: Task, idx: int) -> str:
        if isinstance(task, dict):
            return task.get("name") or f"task_{idx}"
        if callable(task):
            return getattr(task, "__name__", f"task_{idx}")
        return f"task_{idx}"


# ---------------------------------------------------------------------------
# 配置加载
# ---------------------------------------------------------------------------

def load_config(path: str) -> AutomationConfig:
    """从 JSON / YAML 文件加载配置。"""
    text = Path(path).read_text(encoding="utf-8")
    if path.lower().endswith((".yaml", ".yml")):
        try:
            import yaml  # type: ignore
            data = yaml.safe_load(text) or {}
        except ImportError:
            raise BrowserAutomationError("读取 YAML 需要 PyYAML：pip install pyyaml")
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise BrowserAutomationError("配置文件顶层必须是对象")
    return AutomationConfig.from_dict(data)


def load_tasks(path: str) -> list[dict]:
    """从 JSON / YAML 文件加载声明式任务列表。

    支持两种顶层结构：
      - 直接是任务数组：  [ {...}, {...} ]
      - 带 concurrency 的对象： {"concurrency": 4, "tasks": [...]}
    """
    text = Path(path).read_text(encoding="utf-8")
    if path.lower().endswith((".yaml", ".yml")):
        try:
            import yaml  # type: ignore
            data = yaml.safe_load(text)
        except ImportError:
            raise BrowserAutomationError("读取 YAML 需要 PyYAML：pip install pyyaml")
    else:
        data = json.loads(text)

    if isinstance(data, dict):
        concurrency = data.get("concurrency")
        tasks = data.get("tasks", [])
        return tasks, concurrency
    if isinstance(data, list):
        return data, None
    raise BrowserAutomationError("任务文件必须是数组或含 tasks 字段的对象")


# ---------------------------------------------------------------------------
# 命令行入口
# ---------------------------------------------------------------------------

async def _cli_main(args) -> int:
    config = load_config(args.config) if args.config else AutomationConfig()
    if args.headless:
        config.headless = True
    if args.concurrency:
        config.max_concurrency = int(args.concurrency)
    if args.profile:
        config.user_data_dir = args.profile
    if args.cdp:
        config.cdp_url = args.cdp
    if args.storage_state:
        config.storage_state = args.storage_state

    tasks, file_concurrency = load_tasks(args.tasks)
    concurrency = args.concurrency or file_concurrency

    async with BrowserAutomation(config) as engine:
        results = await engine.run_batch(tasks, concurrency=concurrency)

    ok = sum(1 for r in results if r.status == "success")
    print(f"\n== 执行完成：{ok}/{len(results)} 成功 ==")
    for r in results:
        mark = "✅" if r.status == "success" else ("⛔" if r.status == "failed" else "⏹")
        line = f"{mark} [{r.index}] {r.name} | {r.status} | 尝试 {r.attempts} 次 | {r.duration:.2f}s"
        if r.error:
            line += f" | {r.error}"
        print(line)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump([r.to_dict() for r in results], f, ensure_ascii=False, indent=2)
        print(f"\n结果已写入 {args.out}")
    return 0 if ok == len(results) else 1


def main():
    import argparse
    parser = argparse.ArgumentParser(description="浏览器自动化引擎命令行")
    parser.add_argument("--config", help="配置文件路径（JSON/YAML）")
    parser.add_argument("--tasks", required=True, help="声明式任务文件路径（JSON/YAML）")
    parser.add_argument("--concurrency", type=int, help="并发数（覆盖配置文件）")
    parser.add_argument("--headless", action="store_true", help="无头模式")
    parser.add_argument("--profile", help="持久化 Profile 目录（复用登录态）")
    parser.add_argument("--cdp", help="连接已运行浏览器的 CDP 地址")
    parser.add_argument("--storage-state", help="storage_state JSON 路径")
    parser.add_argument("--out", help="结果输出 JSON 路径")
    args = parser.parse_args()

    try:
        sys.exit(asyncio.run(_cli_main(args)))
    except BrowserAutomationError as e:
        print(f"错误：{e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
