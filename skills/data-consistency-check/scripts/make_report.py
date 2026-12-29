#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 results.json 渲染成自包含 HTML 一致性核对报告。

用法：python make_report.py --result runs/xxx/results.json --out 一致性报告.html
"""
from __future__ import annotations

import argparse
import html
import json
import os
from typing import Any, Dict


def esc(v: Any) -> str:
    if v is None:
        return "<span class='nil'>null</span>"
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    return html.escape(str(v))


def badge(ok: bool) -> str:
    return "<span class='b ok'>通过</span>" if ok else "<span class='b no'>失败</span>"


def render(d: Dict[str, Any]) -> str:
    s = d["summary"]
    rows = d["results"]
    pass_all = s["verdict"] == "PASS"
    fails = [r for r in rows if not r.get("pass")]
    fail_asserts = [(r, a) for r in rows for a in r["assertions"] if not a.get("pass")]

    cards = f"""
    <div class="cards">
      <div class="card"><div class="n">{s['checks_passed']}/{s['checks']}</div><div class="l">检查通过</div></div>
      <div class="card"><div class="n">{s['assertions_passed']}/{s['assertions']}</div><div class="l">断言通过</div></div>
      <div class="card"><div class="n {'bad' if fail_asserts else ''}">{len(fail_asserts)}</div><div class="l">不一致断言</div></div>
      <div class="card"><div class="n">{s['duration_s']}s</div><div class="l">总耗时</div></div>
    </div>"""

    blocks = []
    for r in rows:
        ok = r.get("pass")
        req = r.get("request") or {}
        meta = " · ".join(x for x in [
            f"<code>{esc(req.get('method',''))} {esc(req.get('path',''))}</code>",
            f"HTTP {esc(req.get('status','-'))}" if "status" in req else "",
            f"{req.get('duration_ms','-')}ms" if req.get("duration_ms") is not None else "",
            f"优先级 {esc(r.get('priority',''))}" if r.get("priority") else "",
        ] if x)
        arows = []
        for a in r["assertions"]:
            detail = ""
            if a.get("sample"):
                detail = f"<div class='sample'>样本行：{esc(a['sample'])}</div>"
            err = f"<div class='err'>{esc(a['error'])}</div>" if a.get("error") else ""
            arows.append(f"""
              <tr class="{'f' if not a.get('pass') else ''}">
                <td>{badge(bool(a.get('pass')))}</td>
                <td>{esc(a.get('label'))}<span class="ty">{esc(a.get('type'))}</span>{detail}{err}</td>
                <td class="mono">{esc(a.get('expected'))}</td>
                <td class="mono">{esc(a.get('actual'))}</td>
              </tr>""")
        body = ""
        if r.get("request", {}).get("body_snippet"):
            body = f"<details><summary>接口响应片段</summary><pre>{esc(r['request']['body_snippet'])}</pre></details>"
        blocks.append(f"""
        <section class="chk {'fail' if not ok else ''}">
          <header>
            <span class="cid">{esc(r.get('id'))}</span>
            <span class="ctitle">{esc(r.get('title'))}</span>
            {badge(bool(ok))}
          </header>
          <div class="meta">{meta}</div>
          {body}
          <table class="as">
            <thead><tr><th style="width:64px">结果</th><th>断言</th><th style="width:200px">期望</th><th style="width:200px">实际</th></tr></thead>
            <tbody>{''.join(arows)}</tbody>
          </table>
        </section>""")

    verdict_txt = "全部一致" if pass_all else f"发现 {len(fail_asserts)} 处不一致"
    verdict_sub = ("接口写入的数据与库中实际记录一致，未发现落库偏差。"
                   if pass_all else "接口返回与数据库实际记录存在偏差，逐条见下；优先核查失败断言的 SQL 与写入时机。")
    db = s.get("db") or {}

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>一致性核对报告 · {esc(s.get('spec'))}</title>
<style>
  :root{{--ink:#1c1f23;--sub:#5c6570;--line:#e5e8ec;--bg:#f7f8fa;--ok:#0f9d58;--no:#c0392b}}
  *{{box-sizing:border-box}}
  body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
  .wrap{{max-width:1000px;margin:0 auto;padding:36px 24px 60px}}
  h1{{font-size:23px;margin:0 0 4px}}
  .sub{{color:var(--sub);font-size:13px;margin-bottom:22px}}
  .verdict{{border-radius:12px;padding:18px 22px;margin-bottom:20px;border:1px solid}}
  .verdict.pass{{background:#eef9f2;border-color:#bfe6cd}}
  .verdict.fail{{background:#fdf1f0;border-color:#f3c9c4}}
  .verdict h2{{margin:0 0 4px;font-size:18px}}
  .verdict.pass h2{{color:#0b7a45}} .verdict.fail h2{{color:#a5301f}}
  .verdict p{{margin:0;color:var(--sub);font-size:13.5px}}
  .cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:22px}}
  .card{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px}}
  .card .n{{font-size:22px;font-weight:600}} .card .n.bad{{color:var(--no)}}
  .card .l{{font-size:12.5px;color:var(--sub)}}
  .chk{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 18px;margin-bottom:14px}}
  .chk.fail{{border-left:3px solid var(--no)}}
  .chk header{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
  .cid{{font-family:Consolas,monospace;font-size:12.5px;background:#f1f3f6;padding:1px 7px;border-radius:4px}}
  .ctitle{{font-weight:500}}
  .b{{font-size:12px;padding:1px 8px;border-radius:20px;margin-left:auto}}
  .b.ok{{background:#e7f6ed;color:#0b7a45}} .b.no{{background:#fdecea;color:#a5301f}}
  .meta{{color:var(--sub);font-size:12.5px;margin:6px 0 4px}}
  code{{font-family:Consolas,monospace;font-size:12.5px;background:#f1f3f6;padding:1px 5px;border-radius:4px}}
  table.as{{width:100%;border-collapse:collapse;margin-top:8px;font-size:13px}}
  table.as th{{text-align:left;color:var(--sub);font-size:12px;font-weight:500;padding:6px 8px;border-bottom:1px solid var(--line)}}
  table.as td{{padding:7px 8px;border-bottom:1px solid #f2f4f6;vertical-align:top}}
  tr.f td{{background:#fffafa}}
  .ty{{color:#9aa3ad;font-size:11.5px;margin-left:8px}}
  .mono{{font-family:Consolas,monospace;font-size:12.5px;word-break:break-all}}
  .nil{{color:#aab3bd}}
  .sample{{color:var(--sub);font-size:12px;margin-top:3px;font-family:Consolas,monospace}}
  .err{{color:#a5301f;font-size:12px;margin-top:3px}}
  details{{margin:6px 0}}
  summary{{cursor:pointer;color:var(--sub);font-size:12.5px}}
  pre{{background:#f7f8fa;border:1px solid var(--line);border-radius:8px;padding:10px;font-size:12px;overflow-x:auto;margin:6px 0}}
  footer{{margin-top:28px;color:var(--sub);font-size:12.5px;border-top:1px solid var(--line);padding-top:12px}}
</style></head><body><div class="wrap">
  <h1>数据一致性核对报告</h1>
  <div class="sub">{esc(s.get('spec'))} · {esc(s.get('started_at'))} · 接口 {esc(s.get('base_url'))} · 库 {esc(db.get('driver',''))} {esc(db.get('target',''))} {esc(db.get('database',''))}</div>

  <div class="verdict {'pass' if pass_all else 'fail'}">
    <h2>{verdict_txt}</h2><p>{verdict_sub}</p>
  </div>
  {cards}
  {''.join(blocks)}
  <footer>核对方式：接口写入 → 数据库 SELECT 读回 → 字段级比对。所有 SQL 已通过只读守卫（仅 SELECT/WITH，参数绑定），
  报告中敏感列（密码/令牌/手机号等）已脱敏。数据由 <code>run_checks.py</code> 生成，勿手工编辑。</footer>
</div></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(args.result, "r", encoding="utf-8") as f:
        d = json.load(f)
    html_str = render(d)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html_str)
    print(f"报告已生成：{args.out}")


if __name__ == "__main__":
    main()
