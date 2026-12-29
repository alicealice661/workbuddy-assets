#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""压测汇总 JSON -> 自包含 HTML 报告（离线可开）。

用法：python make_report.py --summary ./perf-run/summary.json --out 压测报告.html
"""
import argparse
import json
import os
import time


def esc(s):
    return (str(s) if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bars(stages, field, unit, color):
    """极简 SVG 柱状图"""
    if not stages:
        return ""
    w, h, pad = 620, 160, 34
    vals = [s.get(field, 0) for s in stages]
    mx = max(vals) or 1
    bw = (w - pad * 2) / max(1, len(vals))
    parts = ['<svg viewBox="0 0 %d %d" width="100%%" style="max-width:660px">' % (w, h)]
    for i, v in enumerate(vals):
        bh = (h - pad - 16) * (v / mx)
        x = pad + i * bw + bw * 0.18
        y = h - pad - bh
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" fill="%s" opacity="0.85"/>'
                     % (x, y, bw * 0.64, bh, color))
        parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="11" fill="#4a5768">%s%s</text>'
                     % (x + bw * 0.32, y - 5, v, unit))
        parts.append('<text x="%.1f" y="%d" text-anchor="middle" font-size="11" fill="#7f8b9c">%s 用户</text>'
                     % (x + bw * 0.32, h - pad + 14, stages[i].get("users")))
    parts.append('</svg>')
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", required=True)
    ap.add_argument("--out", default="压测报告.html")
    args = ap.parse_args()

    s = json.load(open(args.summary, encoding="utf-8"))
    stages = s.get("stages") or []
    gates = s.get("gates") or {}
    verdict = s.get("verdict")
    vmap = {"pass": ("通过", "#1f9d6b"), "fail": ("未达标", "#d64545"),
            "abort": ("已中止", "#d68910"), "error": ("执行异常", "#d64545"),
            "unknown": ("未完成", "#7f8b9c")}
    vtxt, vcolor = vmap.get(verdict, vmap["unknown"])

    rows = "".join(
        "<tr><td>第 %d 级</td><td class=\"num\">%s</td><td>%s</td><td class=\"num\">%s</td>"
        "<td class=\"num\">%.1f</td><td class=\"num\">%.0f</td><td class=\"num\">%.0f</td>"
        "<td class=\"num\">%.0f</td><td class=\"num\">%.2f%%</td>"
        "<td>%s</td></tr>"
        % (x.get("stage", i + 1), x.get("users"), esc(x.get("duration")), x.get("requests"),
           x.get("qps", 0), x.get("p50_ms", 0), x.get("p95_ms", 0), x.get("p99_ms", 0),
           x.get("error_rate", 0) * 100,
           '<span class="ok">达标</span>' if x.get("gate") == "pass" else '<span class="bad">未达标</span>')
        for i, x in enumerate(stages))

    last = stages[-1] if stages else {}
    per = (last.get("per_endpoint") or [])[:6]
    per_rows = "".join(
        "<tr><td>%s</td><td class=\"mono\">%s</td><td class=\"num\">%s</td><td class=\"num\">%.0f</td>"
        "<td class=\"num\">%.0f</td><td class=\"num\">%.2f%%</td></tr>"
        % (esc(p.get("name")), esc(p.get("method")), p.get("requests"),
           p.get("p95_ms", 0), p.get("avg_ms", 0), p.get("error_rate", 0) * 100)
        for p in per)

    fails = (last.get("failures_top") or [])
    fail_html = ("<ul>" + "".join("<li><code>%s</code> ×%d：%s</li>"
                                  % (esc(f.get("name")), f.get("count", 0), esc(f.get("error")))
                                  for f in fails) + "</ul>") if fails else \
        "<p class=\"muted\">最高档无失败请求。</p>"

    notes = "".join("<li>%s</li>" % esc(n) for n in (s.get("notes") or [])) or "<li>无</li>"

    html = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>压测报告 - {name}</title>
<style>
:root{{--ink:#1b2430;--ink2:#4a5768;--ink3:#7f8b9c;--line:#e3e8ef;--bg:#f6f8fb;--card:#fff;
--green:#1f9d6b;--red:#d64545;--amber:#d68910;--blue:#3b6ef0}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
.wrap{{max-width:940px;margin:0 auto;padding:28px 20px 48px}}
h1{{font-size:22px;margin:0 0 6px}}
.sub{{color:var(--ink3);font-size:13px}}
.banner{{margin:18px 0;padding:14px 18px;border-radius:12px;background:{vcolor}12;
border:1px solid {vcolor}40;color:{vcolor};font-weight:600}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:16px 0}}
.card h2{{font-size:15px;margin:0 0 12px}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th{{text-align:left;font-weight:600;color:var(--ink2);background:#f0f3f8;padding:8px 10px;
border-bottom:1px solid var(--line);white-space:nowrap}}
td{{padding:7px 10px;border-bottom:1px solid #eef1f6;vertical-align:top}}
.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
.mono,code{{font-family:ui-monospace,Consolas,monospace;font-size:12.3px}}
.ok{{color:var(--green);font-weight:600}}
.bad{{color:var(--red);font-weight:600}}
.muted{{color:var(--ink3)}}
.kpi{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}}
.kpi div{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}}
.kpi b{{display:block;font-size:20px}}
.kpi span{{font-size:12px;color:var(--ink3)}}
pre{{background:#0f1724;color:#dbe4f0;padding:12px 14px;border-radius:10px;overflow-x:auto;font-size:12.3px}}
@media(max-width:760px){{.kpi{{grid-template-columns:1fr 1fr}}}}
</style></head><body><div class="wrap">
<h1>压测报告 · {name}</h1>
<div class="sub">目标 <code>{host}</code> ｜ 执行时间 {at} ｜ 报告生成 {now}</div>

<div class="banner">结论：{vtxt} —— {capacity}</div>

<div class="kpi">
  <div><b>{nstage}</b><span>梯度级数</span></div>
  <div><b>{maxqps}</b><span>最高 QPS</span></div>
  <div><b>{maxp95} ms</b><span>最高档 P95</span></div>
  <div><b>≤{gerr}% / ≤{gp95}ms</b><span>判据（错误率 / P95）</span></div>
</div>

<div class="card">
  <h2>一、梯度结果</h2>
  <table>
    <thead><tr><th>梯度</th><th class="num">并发</th><th>时长</th><th class="num">请求数</th>
    <th class="num">QPS</th><th class="num">P50</th><th class="num">P95</th><th class="num">P99</th>
    <th class="num">错误率</th><th>判定</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</div>

<div class="card">
  <h2>二、QPS 随并发变化</h2>
  {chart_qps}
  <p class="muted">柱高为 QPS。若随并发上升而不再增长，说明已达拐点。</p>
</div>

<div class="card">
  <h2>三、P95 响应时间</h2>
  {chart_p95}
  <p class="muted">判据上限 {gp95} ms，柱高超过判据即为体验劣化。</p>
</div>

<div class="card">
  <h2>四、最慢接口（最高档）</h2>
  <table>
    <thead><tr><th>接口</th><th>方法</th><th class="num">请求</th><th class="num">P95</th>
    <th class="num">平均</th><th class="num">错误率</th></tr></thead>
    <tbody>{per_rows}</tbody>
  </table>
</div>

<div class="card">
  <h2>五、错误分布</h2>
  {fail_html}
</div>

<div class="card">
  <h2>六、执行备注</h2>
  <ul>{notes}</ul>
  <p class="muted">复现：</p>
  <pre>python run_load.py --dir &lt;场景目录&gt;
python make_report.py --summary summary.json --out 压测报告.html</pre>
</div>

<p class="muted" style="font-size:12px">
  指标口径：QPS = 成功发出请求数 / 压测时长；P95/P99 由响应时间直方图（1ms 桶）累计求得；错误率含连接失败与超时。
  本报告由 perf-load-test 技能生成，数据源 <code>summary.json</code>。
</p>
</div></body></html>"""

    maxqps = max((x.get("qps", 0) for x in stages), default=0)
    maxp95 = max((x.get("p95_ms", 0) for x in stages), default=0)
    html = html.format(
        name=esc(s.get("name")), host=esc(s.get("host")), at=esc(s.get("started_at")),
        now=time.strftime("%Y-%m-%d %H:%M"), vtxt=vtxt, vcolor=vcolor,
        capacity=esc(s.get("capacity") or "见下方梯度表"),
        nstage=len(stages), maxqps=maxqps, maxp95=int(maxp95),
        gerr=round(float(gates.get("max_error_rate", 0.01)) * 100, 1),
        gp95=int(float(gates.get("max_p95_ms", 800))),
        rows=rows or '<tr><td colspan="10" class="muted">没有成功的梯度数据</td></tr>',
        chart_qps=bars(stages, "qps", "", "#3b6ef0"),
        chart_p95=bars(stages, "p95_ms", "ms", "#e08a3c"),
        per_rows=per_rows or '<tr><td colspan="6" class="muted">无数据</td></tr>',
        fail_html=fail_html, notes=notes)

    open(args.out, "w", encoding="utf-8", newline="\n").write(html)
    print("报告：%s（%.1f KB）" % (args.out, os.path.getsize(args.out) / 1024.0))


if __name__ == "__main__":
    main()
