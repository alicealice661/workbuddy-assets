#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_report.py — 把 scan.json 渲染成一份可交付的 HTML 安全扫描报告。

用法：
  python make_report.py --result runs/scan/scan.json --out 接口安全扫描报告.html
"""
import argparse
import html
import json
import os
from collections import Counter

SEV_COLOR = {"严重": "#c62828", "高": "#e64a19", "中": "#f9a825", "低": "#5c6bc0", "信息": "#78909c"}
SEV_BG = {"严重": "#fdecea", "高": "#fbe9e7", "中": "#fff8e1", "低": "#e8eaf6", "信息": "#eceff1"}
SEV_ORDER = {"严重": 4, "高": 3, "中": 2, "低": 1, "信息": 0}
# 2026-11-20 用户定稿：危级前带灯色标记 —— 🔴高危(含严重) / 🟠中危 / 🟤低危；信息级不标
SEV_ICON = {"严重": "🔴", "高": "🔴", "中": "🟠", "低": "🟤"}


def sev_label(s):
    """「🔴 高危」式标签：危级内部值（严重/高/中/低/信息）→ 展示名 + 灯色"""
    name = {"严重": "高危", "高": "高危", "中": "中危", "低": "低危", "信息": "信息"}.get(s, s)
    icon = SEV_ICON.get(s, "")
    return f"{icon} {name}" if icon else name
CHECK_NAME = {
    "unauth": "未授权访问", "idor": "水平越权（IDOR）", "vertical": "垂直越权",
    "sql": "SQL 注入", "path_traversal": "路径穿越", "cmd": "命令注入",
    "ssti": "模板注入", "xss": "反射型 XSS", "nosql": "NoSQL 注入",
    "sensitive": "敏感信息泄露", "error_leak": "报错信息泄露", "header_leak": "版本信息泄露",
}

PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>接口安全扫描报告</title>
<style>
:root{--ink:#1a1f24;--sub:#5b6673;--line:#e3e8ee;--bg:#f5f7fa;--card:#fff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:32px 24px 64px}
h1{font-size:26px;margin:0 0 4px}
.meta{color:var(--sub);font-size:13px;margin-bottom:22px}
.banner{border-radius:10px;padding:20px 24px;color:#fff;margin-bottom:24px}
.banner h2{margin:0 0 6px;font-size:22px}
.banner p{margin:0;opacity:.94;font-size:14px}
.pass{background:linear-gradient(120deg,#2e7d32,#43a047)}
.warn{background:linear-gradient(120deg,#ef6c00,#fb8c00)}
.fail{background:linear-gradient(120deg,#b71c1c,#e53935)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-bottom:26px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card .k{font-size:12px;color:var(--sub);letter-spacing:.4px}
.card .v{font-size:24px;font-weight:700;margin-top:2px}
.card .u{font-size:12px;color:var(--sub);font-weight:400;margin-left:4px}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px 22px;margin-bottom:22px}
section>h3{margin:0 0 14px;font-size:17px;display:flex;align-items:center;gap:8px}
.bar{display:flex;align-items:center;gap:10px;margin:7px 0;font-size:13px}
.bar .n{width:52px;color:var(--sub)}
.bar .t{flex:1;background:#eef1f5;border-radius:4px;height:16px;overflow:hidden}
.bar .t i{display:block;height:100%;border-radius:4px}
.bar .c{width:38px;text-align:right;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{background:#f8fafc;font-size:12px;color:var(--sub);font-weight:600;letter-spacing:.3px}
.f{border:1px solid var(--line);border-radius:8px;margin-bottom:16px;overflow:hidden}
.f .hd{display:flex;align-items:center;gap:10px;padding:12px 14px;background:#fbfcfd;border-bottom:1px solid var(--line);flex-wrap:wrap}
.f .hd .id{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:var(--sub)}
.f .hd .ttl{font-weight:600;flex:1;min-width:220px}
.sev{display:inline-block;padding:2px 9px;border-radius:20px;font-size:12px;font-weight:600}
.tag{display:inline-block;padding:2px 8px;border-radius:4px;font-size:12px;background:#eef1f5;color:var(--sub)}
.f .bd{padding:14px}
.f .bd p{margin:0 0 10px}
.kv{display:grid;grid-template-columns:96px 1fr;gap:4px 12px;font-size:13px;margin-bottom:10px}
.kv .k{color:var(--sub)}
code,.mono{font-family:ui-monospace,Consolas,monospace;font-size:12.5px}
pre{background:#0f172a;color:#dbe4f0;padding:12px 14px;border-radius:8px;overflow:auto;
font-size:12px;line-height:1.6;margin:8px 0;max-height:260px;white-space:pre-wrap;word-break:break-all}
.fix{background:#f1f8e9;border-left:3px solid #7cb342;padding:10px 12px;border-radius:0 6px 6px 0;font-size:13px;margin-top:6px}
.muted{color:var(--sub);font-size:13px}
ul.plain{margin:6px 0 0;padding-left:20px;font-size:13px;color:var(--sub)}
ul.plain li{margin:3px 0}
footer{color:var(--sub);font-size:12px;text-align:center;margin-top:18px}
</style></head><body><div class="wrap">
__BODY__
<footer>扫描器：api-security-scan · 仅限已授权目标 · 证据已脱敏</footer>
</div></body></html>"""


def e(x):
    return html.escape(str(x if x is not None else ""))


def verdict_text(v, sev):
    if v == "PASS":
        return "PASS", "未发现可利用的接口安全缺陷", "本轮探测覆盖的鉴权、越权与注入检查项均未命中。注意：未覆盖项不等同于安全。"
    if v == "FAIL":
        return "FAIL", "存在高危接口安全缺陷，建议阻断发版", \
               f"共 {sum(sev.values())} 处问题，其中严重 {sev.get('严重',0)} 处、高危 {sev.get('高',0)} 处，需修复后复测。"
    return "WARN", "存在中低风险问题", f"共 {sum(sev.values())} 处问题，无严重/高危，可排期修复。"


def build(res):
    findings = sorted(res.get("findings", []), key=lambda x: -SEV_ORDER.get(x["severity"], 0))
    sev = Counter(f["severity"] for f in findings)
    cls, title, desc = verdict_text(res.get("verdict"), sev)
    checks = Counter(CHECK_NAME.get(f["check"], f["check"]) for f in findings)
    stats = res.get("stats", {})
    maxc = max(checks.values()) if checks else 1

    parts = [f'<div class="banner {cls.lower()}"><h2>{cls} · {e(title)}</h2><p>{e(desc)}</p></div>']

    parts.append('<div class="cards">')
    for k, v, u in [("目标", e(res.get("target", "")), ""),
                    ("覆盖面", len(res.get("covered", [])), "条"),
                    ("请求数", stats.get("requests", 0), "次"),
                    ("耗时", stats.get("duration_s", 0), "秒"),
                    ("未覆盖", len(res.get("skipped", [])), "项")]:
        parts.append(f'<div class="card"><div class="k">{k}</div><div class="v">{v}<span class="u">{u}</span></div></div>')
    parts.append("</div>")

    # 风险分布 + 检查项分布
    parts.append('<section><h3>风险分布</h3>')
    if not findings:
        parts.append('<p class="muted">无命中。</p>')
    for s in ("严重", "高", "中", "低", "信息"):
        n = sev.get(s, 0)
        pct = n / max(sum(sev.values()), 1) * 100
        parts.append(f'<div class="bar"><span class="n">{e(sev_label(s))}</span>'
                     f'<span class="t"><i style="width:{pct:.0f}%;background:{SEV_COLOR[s]}"></i></span>'
                     f'<span class="c">{n}</span></div>')
    parts.append("</section>")

    if checks:
        parts.append('<section><h3>按缺陷类型</h3>')
        for name, n in checks.most_common():
            parts.append(f'<div class="bar"><span class="n" style="width:130px">{e(name)}</span>'
                         f'<span class="t"><i style="width:{n/maxc*100:.0f}%;background:#5c6bc0"></i></span>'
                         f'<span class="c">{n}</span></div>')
        parts.append("</section>")

    # 明细
    parts.append('<section><h3>缺陷明细（按严重程度排序）</h3>')
    if not findings:
        parts.append('<p class="muted">无。</p>')
    for f in findings:
        color, bg = SEV_COLOR.get(f["severity"], "#666"), SEV_BG.get(f["severity"], "#eee")
        parts.append('<div class="f">')
        parts.append('<div class="hd">'
                     f'<span class="id">{e(f["id"])}</span>'
                     f'<span class="sev" style="color:{color};background:{bg}">{e(sev_label(f["severity"]))}</span>'
                     f'<span class="ttl">{e(f["title"])}</span>'
                     f'<span class="tag">{e(CHECK_NAME.get(f["check"], f["check"]))}</span>'
                     f'<span class="tag">{e(f["method"])} {e(f["path"])}</span>'
                     f'<span class="tag">{e(f.get("confidence","确认"))}</span>'
                     "</div><div class='bd'>")
        parts.append(f'<p>{e(f["detail"])}</p>')
        rq = f.get("request", {})
        kv = [("模块", f.get("module", "")), ("请求", f'{f["method"]} {rq.get("path", f["path"])}'),
              ("身份", rq.get("auth", ""))]
        if rq.get("param"):
            kv.append(("注入点", f'{rq["param"]} = {rq.get("payload", "")}'))
        if rq.get("resource_id"):
            kv.append(("资源 ID", rq["resource_id"]))
        parts.append('<div class="kv">' + "".join(
            f'<span class="k">{e(k)}</span><span class="mono">{e(v)}</span>' for k, v in kv if v) + "</div>")
        rp = f.get("response", {})
        snippet = rp.get("body") or ""
        parts.append(f'<div class="muted">响应 HTTP {e(rp.get("status"))}'
                     + (f' · {e(rp.get("url"))}' if rp.get("url") else "") + "</div>")
        if snippet:
            parts.append(f"<pre>{e(snippet[:600])}</pre>")
        if rp.get("headers"):
            parts.append(f"<pre>{e(json.dumps(rp['headers'], ensure_ascii=False))}</pre>")
        if f.get("fix"):
            parts.append(f'<div class="fix"><b>修复建议</b>：{e(f["fix"])}</div>')
        parts.append("</div></div>")
    parts.append("</section>")

    # 未覆盖
    sk = res.get("skipped", [])
    parts.append('<section><h3>本轮未覆盖项</h3>')
    if not sk:
        parts.append('<p class="muted">无。</p>')
    else:
        parts.append('<p class="muted">这些项没有结论，<b>不能算通过</b>；下一轮补齐账号、真实资源 ID 或开启写接口后再测。</p><ul class="plain">')
        for s in sk[:40]:
            parts.append(f'<li><span class="mono">{e(s["id"])}</span> · {e(s["check"])} — {e(s["reason"])}</li>')
        if len(sk) > 40:
            parts.append(f'<li>… 其余 {len(sk)-40} 项见 scan.json</li>')
        parts.append("</ul>")
    parts.append("</section>")

    parts.append('<section><h3>判定口径</h3><ul class="plain">'
                 '<li>未授权访问：不带任何凭证请求返回 2xx 且带业务数据 → 严重；返回空壳 2xx → 高。</li>'
                 '<li>水平越权：A 账号的资源 ID 被 B 账号取到 2xx；归属标识匹配 A 为「确认」，仅响应相似为「疑似」。</li>'
                 '<li>垂直越权：低权账号访问管理类接口返回 2xx。</li>'
                 '<li>注入：报错特征命中 / 布尔真假条件响应长度差异 &gt;20% / 穿越特征 / 模板求值 / 原样反射。</li>'
                 '<li>只有「有结论的通过」和「明确的未覆盖」，没有「大概没问题」。</li></ul></section>')

    return PAGE.replace("__BODY__", "\n".join(p for p in parts if p))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--out", default="接口安全扫描报告.html")
    args = ap.parse_args()
    res = json.load(open(args.result, encoding="utf-8"))
    html_doc = build(res)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html_doc)
    print(f"报告：{os.path.abspath(args.out)}  ({len(res.get('findings', []))} 处问题)")


if __name__ == "__main__":
    main()
