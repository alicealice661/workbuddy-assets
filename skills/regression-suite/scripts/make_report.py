#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 run.json 渲染成自包含 HTML 回归报告（含基线对比）。

用法：python make_report.py --run runs/20261116/run.json --out 回归报告.html
"""
from __future__ import annotations

import argparse
import html
import json
import os
from collections import OrderedDict
from typing import Any, Dict, List


def esc(v: Any) -> str:
    if v is None:
        return "<span class='nil'>null</span>"
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    return html.escape(str(v))


STATUS_META = {
    "pass": ("通过", "ok"),
    "fail": ("失败", "no"),
    "error": ("异常", "err"),
    "skip": ("跳过", "sk"),
    "manual": ("待人工", "mn"),
}


def sbadge(st: str) -> str:
    txt, cls = STATUS_META.get(st, (st, "sk"))
    return f"<span class='b {cls}'>{txt}</span>"


def render(d: Dict[str, Any]) -> str:
    s, diff, results = d["summary"], d["diff"], d["results"]
    ok = s["verdict"] == "PASS"
    failed = [r for r in results if r["status"] in ("fail", "error")]
    new_fail_ids = {x["id"] for x in diff.get("new_failures", [])}
    fixed_ids = {x["id"] for x in diff.get("fixed", [])}

    cards = f"""
    <div class="cards">
      <div class="card"><div class="n">{s['passed']}/{s['executed']}</div><div class="l">自动执行通过</div></div>
      <div class="card"><div class="n">{s['pass_rate']:.1%}</div><div class="l">通过率</div></div>
      <div class="card"><div class="n {'bad' if s['failed'] else ''}">{s['failed']}</div><div class="l">失败 / 异常</div></div>
      <div class="card"><div class="n {'warn' if s.get('new_failures') else ''}">{s.get('new_failures', 0)}</div><div class="l">相对基线新增失败</div></div>
      <div class="card"><div class="n">{s['manual']}</div><div class="l">待人工确认</div></div>
    </div>"""

    diff_html = ""
    if s.get("baseline"):
        def chips(items: List[Dict[str, str]], cls: str, empty: str) -> str:
            if not items:
                return f"<span class='empty'>{empty}</span>"
            return " ".join(f"<code class='{cls}'>{esc(i['id'])}</code>" for i in items)

        diff_html = f"""
        <section class="panel">
          <h2>与基线对比</h2>
          <div class="diffgrid">
            <div><div class="dl">新失败（本次引入）</div>{chips(diff.get('new_failures', []), 'd-new', '无')}</div>
            <div><div class="dl">已修复</div>{chips(diff.get('fixed', []), 'd-fix', '无')}</div>
            <div><div class="dl">仍失败（历史遗留）</div>{chips(diff.get('still_failing', []), 'd-old', '无')}</div>
            <div><div class="dl">新增 / 移除用例</div><span class="empty">新增 {len(diff.get('new_cases', []))} · 移除 {len(diff.get('removed', []))}</span></div>
          </div>
        </section>"""
    else:
        diff_html = """
        <section class="panel"><h2>与基线对比</h2>
          <p class="empty">本次为首轮，结果已存为基线。下一轮起将自动标注「新失败 / 已修复 / 仍失败」。</p>
        </section>"""

    groups: "OrderedDict[str, List[Dict[str, Any]]]" = OrderedDict()
    for r in results:
        groups.setdefault(r.get("module") or "默认模块", []).append(r)

    sections = []
    for mod, items in groups.items():
        rows = []
        for r in items:
            msgs = ""
            if r["status"] in ("fail", "error") and r.get("assertions"):
                bad = [a for a in r["assertions"] if not a.get("pass")]
                if bad:
                    msgs = "<br>".join(
                        f"<span class='muted'>{esc(a.get('label'))}</span> 期望 {esc(a.get('expected'))} / 实际 {esc(a.get('actual'))}"
                        for a in bad[:3])
            if not msgs and r.get("message"):
                msgs = f"<span class='muted'>{esc(r['message'])}</span>"
            mark = ""
            if r["id"] in new_fail_ids:
                mark = "<span class='tag new'>新失败</span>"
            elif r["id"] in fixed_ids:
                mark = "<span class='tag fix'>已修复</span>"
            rows.append(f"""
              <tr class="{'f' if r['status'] in ('fail', 'error') else ''}">
                <td class="mono">{esc(r['id'])}{mark}</td>
                <td>{esc(r.get('title'))}</td>
                <td>{sbadge(r['status'])}</td>
                <td class="mono">{r.get('duration_ms', 0)}</td>
                <td>{msgs}</td>
              </tr>""")
        fail_n = sum(1 for r in items if r["status"] in ("fail", "error"))
        sections.append(f"""
        <section class="panel">
          <h2>{esc(mod)} <span class="cnt">{len(items)} 条 · 失败 {fail_n}</span></h2>
          <table>
            <thead><tr><th style="width:170px">编号</th><th>用例</th><th style="width:78px">结果</th>
            <th style="width:72px">耗时ms</th><th style="width:38%">失败详情</th></tr></thead>
            <tbody>{''.join(rows)}</tbody>
          </table>
        </section>""")

    slow = sorted([r for r in results if r["status"] in ("pass", "fail", "error")],
                  key=lambda r: -(r.get("duration_ms") or 0))[:5]
    slow_html = "<ul class='slow'>" + "".join(
        f"<li><code>{esc(r['id'])}</code> {esc(r.get('title'))} — {r.get('duration_ms', 0)}ms</li>" for r in slow
    ) + "</ul>"

    verdict_head = "全部通过" if ok else f"{s['failed']} 条失败"
    if ok:
        sub = "套件内自动执行用例全部通过" + ("，且相对基线无新增失败。" if s.get("baseline") else "。")
    elif s.get("new_failures"):
        sub = f"其中 {s['new_failures']} 条是本次新引入的失败，优先定位后再放行。"
    else:
        sub = "失败均为基线中已存在的历史问题，检查是否有新增退化。"

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>回归报告 · {esc(s.get('suite'))}</title>
<style>
  :root{{--ink:#1c1f23;--sub:#5c6570;--line:#e5e8ec;--bg:#f7f8fa;--ok:#0f9d58;--no:#c0392b;--warn:#b45309}}
  *{{box-sizing:border-box}}
  body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
  .wrap{{max-width:1040px;margin:0 auto;padding:36px 24px 60px}}
  h1{{font-size:23px;margin:0 0 4px}}
  .sub{{color:var(--sub);font-size:13px;margin-bottom:20px}}
  .verdict{{border-radius:12px;padding:18px 22px;margin-bottom:18px;border:1px solid}}
  .verdict.pass{{background:#eef9f2;border-color:#bfe6cd}} .verdict.fail{{background:#fdf1f0;border-color:#f3c9c4}}
  .verdict h2{{margin:0 0 4px;font-size:18px}}
  .verdict.pass h2{{color:#0b7a45}} .verdict.fail h2{{color:#a5301f}}
  .verdict p{{margin:0;color:var(--sub);font-size:13.5px}}
  .cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:18px}}
  .card{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px}}
  .card .n{{font-size:21px;font-weight:600}} .card .n.bad{{color:var(--no)}} .card .n.warn{{color:var(--warn)}}
  .card .l{{font-size:12.5px;color:var(--sub)}}
  .panel{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:14px}}
  .panel h2{{font-size:15px;margin:0 0 10px}} .panel h2 .cnt{{color:var(--sub);font-weight:400;font-size:12.5px;margin-left:8px}}
  table{{width:100%;border-collapse:collapse;font-size:13.5px}}
  th{{text-align:left;color:var(--sub);font-size:12px;font-weight:500;padding:7px 8px;border-bottom:1px solid var(--line)}}
  td{{padding:8px 8px;border-bottom:1px solid #f2f4f6;vertical-align:top}}
  tr.f td{{background:#fffafa}}
  .b{{font-size:12px;padding:1px 8px;border-radius:20px;white-space:nowrap}}
  .b.ok{{background:#e7f6ed;color:#0b7a45}} .b.no{{background:#fdecea;color:#a5301f}}
  .b.err{{background:#fdf0e6;color:#a34d0c}} .b.sk{{background:#eef1f5;color:#5c6570}} .b.mn{{background:#eef3ff;color:#2f6fed}}
  .mono{{font-family:Consolas,monospace;font-size:12.5px;word-break:break-all}}
  .muted{{color:var(--sub);font-size:12.5px}}
  .nil{{color:#aab3bd}}
  .tag{{font-size:11px;padding:1px 6px;border-radius:4px;margin-left:6px}}
  .tag.new{{background:#fdecea;color:#a5301f}} .tag.fix{{background:#e7f6ed;color:#0b7a45}}
  .diffgrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}}
  .dl{{font-size:12.5px;color:var(--sub);margin-bottom:4px}}
  code{{font-family:Consolas,monospace;font-size:12px;background:#f1f3f6;padding:1px 6px;border-radius:4px;display:inline-block;margin:2px 4px 2px 0}}
  code.d-new{{background:#fdecea;color:#a5301f}} code.d-fix{{background:#e7f6ed;color:#0b7a45}} code.d-old{{background:#fef3e2;color:#a34d0c}}
  .empty{{color:var(--sub);font-size:13px}}
  ul.slow{{margin:6px 0 0;padding-left:20px;font-size:13px}} ul.slow li{{margin:3px 0}}
  footer{{margin-top:26px;color:var(--sub);font-size:12.5px;border-top:1px solid var(--line);padding-top:12px}}
</style></head><body><div class="wrap">
  <h1>回归 / 冒烟执行报告</h1>
  <div class="sub">{esc(s.get('suite'))} · {esc(s.get('started_at'))} · 耗时 {s.get('duration_s')}s
    {('· 基线 ' + esc(os.path.basename(s['baseline']))) if s.get('baseline') else '· 首轮（本次建立基线）'}</div>

  <div class="verdict {'pass' if ok else 'fail'}">
    <h2>{verdict_head}</h2><p>{sub}</p>
  </div>
  {cards}
  {diff_html}
  {''.join(sections)}
  <section class="panel"><h2>最慢的 5 条</h2>{slow_html}</section>
  <footer>执行器：<code>run_suite.py</code> · 支持 http / pytest 两类适配器；用例表来的条目默认标为「待人工」，
  不会被当成通过。junit.xml 可直接喂给 CI 或禅道。</footer>
</div></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(args.run, "r", encoding="utf-8") as f:
        d = json.load(f)
    html_str = render(d)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html_str)
    print(f"报告已生成：{args.out}")


if __name__ == "__main__":
    main()
