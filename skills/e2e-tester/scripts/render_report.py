#!/usr/bin/env python3
"""e2e-tester 报告渲染器：Playwright JSON reporter 输出 → Markdown + 单文件 HTML 双报告。

用法:
  python3 render_report.py <test-results.json> [--project-name 名称] [--outdir 目录]
"""
import argparse
import base64
import html
import json
import os
import re
import sys
from datetime import datetime

MAX_IMG_BYTES = 2 * 1024 * 1024  # 超过 2MB 的截图不内嵌，改用路径引用


def collect_tests(node, project=""):
    """递归遍历 JSON suite 树，展平为测试用例列表。"""
    tests = []
    if isinstance(node, dict):
        current_project = node.get("projectName") or project
        for spec in node.get("specs", []):
            for test in spec.get("tests", []):
                tests.append({
                    "project": test.get("projectName") or current_project or "default",
                    "title": spec.get("title", ""),
                    "path": " > ".join(spec.get("file", "").split("/")),
                    "ok": spec.get("ok", False),
                    "tags": spec.get("tags", []),
                    "status": test.get("status", "unknown"),
                    "expected": test.get("expectedStatus", ""),
                    "duration_ms": sum(r.get("results", [{}]) and 0 for r in [test]),  # placeholder
                    "results": test.get("results", []),
                })
        for child in node.get("suites", []):
            tests.extend(collect_tests(child, current_project))
    return tests


def status_cn(status):
    mapping = {
        "expected": "通过", "passed": "通过",
        "unexpected": "失败", "failed": "失败",
        "flaky": "不稳定", "timedOut": "超时",
        "skipped": "跳过", "interrupted": "中断",
    }
    return mapping.get(status, status)


def classify_error(msg):
    """失败原因归类（基于错误文本启发式判断）。"""
    m = (msg or "").lower()
    if "executable doesn't exist" in m or "install browsers" in m or "pw_run.sh" in m:
        return ("环境错误", "浏览器二进制未安装，执行 npx playwright install chromium 补齐（或检查 browserName 与已装浏览器匹配）")
    if "net::err" in m or "net::" in m:
        return ("网络错误", "目标地址不可达或被拦截，检查 dev server 是否启动、URL 是否正确、沙箱网络权限")
    if "timeout" in m and ("locator" in m or "waiting for" in m):
        return ("元素未找到", "选择器在超时时间内未匹配到元素，确认页面已渲染、data-testid 是否存在、是否有登录/弹窗遮挡")
    if "expect(" in m or "tobe" in m or "tohave" in m:
        return ("断言失败", "元素存在但内容/状态与预期不符，检查业务逻辑变更或用例预期是否过期")
    if "timeout" in m:
        return ("超时", "页面加载或操作超时，检查性能瓶颈、接口响应速度")
    if "navigation" in m:
        return ("导航失败", "页面跳转异常，检查路由配置")
    return ("其他", "查看错误详情与 trace 定位")


def extract_error(result):
    err = result.get("error") or {}
    msg = err.get("message", "") or ""
    # 去掉 ANSI 颜色码
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)
    return msg.strip()


def fmt_duration(ms):
    if ms >= 1000:
        return f"{ms / 1000:.1f}s"
    return f"{ms}ms"


def build_stats(tests):
    stats = {"通过": 0, "失败": 0, "不稳定": 0, "超时": 0, "跳过": 0, "其他": 0}
    total_duration = 0
    for t in tests:
        st = status_cn(t["status"])
        if st in ("通过", "失败", "不稳定", "超时", "跳过"):
            stats[st] += 1
        else:
            stats["其他"] += 1
        for r in t["results"]:
            total_duration += r.get("duration", 0)
    total = sum(stats.values())
    passed = stats["通过"]
    rate = f"{passed / total * 100:.1f}%" if total else "N/A"
    return stats, total, total_duration, rate


def get_screenshots(test):
    shots = []
    for r in test["results"]:
        for att in r.get("attachments", []):
            body = att.get("body")
            ctype = att.get("contentType", "")
            if "image" in ctype:
                if body is not None:
                    b64 = base64.b64encode(body).decode()
                    shots.append({"b64": b64, "path": att.get("path", ""), "name": att.get("name", "screenshot")})
                elif att.get("path") and os.path.exists(att["path"]):
                    if os.path.getsize(att["path"]) <= MAX_IMG_BYTES:
                        with open(att["path"], "rb") as f:
                            b64 = base64.b64encode(f.read()).decode()
                        shots.append({"b64": b64, "path": att["path"], "name": att.get("name", "screenshot")})
                    else:
                        shots.append({"b64": None, "path": att["path"], "name": att.get("name", "screenshot")})
    return shots


def build_markdown(tests, stats, total, total_duration, rate, project_name):
    lines = []
    lines.append(f"# E2E 测试报告 — {project_name}")
    lines.append("")
    lines.append(f"- **执行时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- **总用例数**：{total}")
    lines.append(f"- **通过率**：{rate}")
    lines.append(f"- **总耗时**：{fmt_duration(total_duration)}")
    lines.append(f"- **统计**：通过 {stats['通过']} | 失败 {stats['失败']} | 不稳定 {stats['不稳定']} | 超时 {stats['超时']} | 跳过 {stats['跳过']}")
    lines.append("")

    failures = [t for t in tests if status_cn(t["status"]) in ("失败", "超时")]
    if failures:
        lines.append("## 失败用例与修复建议")
        lines.append("")
        for t in failures:
            lines.append(f"### [{t['project']}] {t['title']}")
            lines.append("")
            lines.append(f"- 文件：`{t['path']}`")
            seen_msgs = set()
            for r in t["results"]:
                msg = extract_error(r)
                if msg and msg not in seen_msgs:
                    seen_msgs.add(msg)
                    cat, advice = classify_error(msg)
                    lines.append(f"- **失败原因**：{cat}")
                    lines.append(f"- **修复建议**：{advice}")
                    err_lines = msg.splitlines()[:15]
                    lines.append("- **错误详情**：")
                    lines.append("  ```")
                    for el in err_lines:
                        lines.append(f"  {el}")
                    lines.append("  ```")
            shots = get_screenshots(t)
            for s in shots:
                lines.append(f"- 失败截图：`{s['path']}`")
            lines.append("")
    else:
        lines.append("## 结论")
        lines.append("")
        lines.append("全部用例通过，未发现阻塞问题。")
        lines.append("")

    lines.append("## 用例明细")
    lines.append("")
    lines.append("| 项目 | 用例 | 状态 | 耗时 |")
    lines.append("|---|---|---|---|")
    for t in tests:
        dur = fmt_duration(sum(r.get("duration", 0) for r in t["results"]))
        lines.append(f"| {t['project']} | {t['title']} | {status_cn(t['status'])} | {dur} |")
    lines.append("")
    return "\n".join(lines)


def build_html(tests, stats, total, total_duration, rate, project_name):
    esc = html.escape

    def status_color(st):
        return {"通过": "#3B6D11", "失败": "#A32D2D", "超时": "#A32D2D",
                "不稳定": "#854F0B", "跳过": "#5F5E5A"}.get(st, "#5F5E5A")

    cards = []
    for t in tests:
        st = status_cn(t["status"])
        dur = fmt_duration(sum(r.get("duration", 0) for r in t["results"]))
        inner = f"""<div class="case">
  <div class="case-head"><span class="badge" style="background:{status_color(st)}">{esc(st)}</span>
  <strong>{esc(t['title'])}</strong> <span class="muted">[{esc(t['project'])}] · {esc(t['path'])} · {dur}</span></div>"""
        if st in ("失败", "超时", "不稳定"):
            seen_msgs = set()
            for r in t["results"]:
                msg = extract_error(r)
                if msg and msg not in seen_msgs:
                    seen_msgs.add(msg)
                    cat, advice = classify_error(msg)
                    inner += f"""<div class="err-block">
  <p><b>失败原因：</b>{esc(cat)} — <b>修复建议：</b>{esc(advice)}</p>
  <pre>{esc(chr(10).join(msg.splitlines()[:15]))}</pre></div>"""
            for s in get_screenshots(t):
                if s["b64"]:
                    inner += f'<img src="data:image/png;base64,{s["b64"]}" class="shot" alt="{esc(s["name"])}"/>'
                else:
                    inner += f'<p class="muted">截图过大未内嵌：{esc(s["path"])}</p>'
        inner += "</div>"
        cards.append(inner)

    summary_cards = "".join(
        f'<div class="stat"><div class="stat-num" style="color:{status_color(k)}">{v}</div><div class="stat-label">{esc(k)}</div></div>'
        for k, v in stats.items())

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>E2E 测试报告 — {esc(project_name)}</title>
<style>
body{{font-family:-apple-system,'PingFang SC',sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#222;line-height:1.6}}
h1{{font-size:22px}} .muted{{color:#777;font-size:12px}}
.meta{{color:#555;font-size:13px}}
.stats{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
.stat{{background:#F1EFE8;border-radius:10px;padding:10px 18px;text-align:center;min-width:64px}}
.stat-num{{font-size:22px;font-weight:600}} .stat-label{{font-size:12px;color:#555}}
.case{{border:1px solid #ddd;border-radius:10px;padding:12px 14px;margin:10px 0}}
.case-head{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
.badge{{color:#fff;border-radius:6px;padding:2px 8px;font-size:12px}}
.err-block{{background:#FCEBEB;border-radius:8px;padding:8px 12px;margin-top:8px;font-size:13px}}
.err-block pre{{background:#fff;border-radius:6px;padding:8px;font-size:12px;overflow:auto;max-height:260px}}
.shot{{max-width:100%;border:1px solid #ccc;border-radius:8px;margin-top:8px}}
</style></head><body>
<h1>E2E 测试报告 — {esc(project_name)}</h1>
<p class="meta">执行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · 总用例：{total} · 通过率：<b>{rate}</b> · 总耗时：{fmt_duration(total_duration)}</p>
<div class="stats">{summary_cards}</div>
<h2>用例明细</h2>
{''.join(cards)}
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json_file")
    ap.add_argument("--project-name", default="未命名项目")
    ap.add_argument("--outdir", default=None)
    args = ap.parse_args()

    with open(args.json_file, encoding="utf-8") as f:
        data = json.load(f)

    tests = []
    for suite in data.get("suites", []):
        tests.extend(collect_tests(suite))
    if not tests:
        print("未在 JSON 中找到任何用例，检查 reporter 配置是否为 json 且 outputFile 正确", file=sys.stderr)
        sys.exit(1)

    stats, total, total_duration, rate = build_stats(tests)
    md = build_markdown(tests, stats, total, total_duration, rate, args.project_name)
    htm = build_html(tests, stats, total, total_duration, rate, args.project_name)

    outdir = args.outdir or os.path.dirname(os.path.abspath(args.json_file))
    os.makedirs(outdir, exist_ok=True)
    md_path = os.path.join(outdir, "test-report.md")
    html_path = os.path.join(outdir, "test-report.html")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(htm)

    print(f"[OK] Markdown 报告: {md_path}")
    print(f"[OK] HTML 报告: {html_path}")
    print(f"统计: 总用例 {total}，通过 {stats['通过']}，失败 {stats['失败'] + stats['超时']}，通过率 {rate}")


if __name__ == "__main__":
    main()
