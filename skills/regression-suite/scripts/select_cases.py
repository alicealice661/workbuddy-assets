#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从已有用例表 / pytest 工程里挑出回归集或冒烟集，产出 suite.json。

用法示例：
    # 从用例 xlsx 里挑 P0 冒烟集
    python select_cases.py --xlsx 用例.xlsx --priority P0 --name "发版冒烟" --out suite.smoke.json

    # 从 pytest 工程收集测试点
    python select_cases.py --from-pytest tests/ --name "接口回归" --out suite.api.json

    # 在已有 suite 上按模块过滤
    python select_cases.py --suite suite.all.json --modules 食堂,门禁 --out suite.part.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

HEADER_HINTS = ("用例编号", "用例标题", "用例名称", "优先级", "所属模块", "模块")


def find_header_row(rows: List[List[Any]]) -> Optional[int]:
    """用例表常带标题行/合并单元格，找第一行含≥2个表头关键字的行。"""
    for i, row in enumerate(rows[:15]):
        cells = [str(c or "").strip() for c in row]
        hit = sum(1 for h in HEADER_HINTS if any(h == c or h in c for c in cells))
        if hit >= 2:
            return i
    return None


def col_index(header: List[str], *names: str) -> Optional[int]:
    for n in names:
        for i, h in enumerate(header):
            if h and (h == n or n in h):
                return i
    return None


def read_xlsx(path: str) -> List[Dict[str, Any]]:
    try:
        import openpyxl
    except ImportError:
        raise SystemExit("缺少 openpyxl：python -m pip install openpyxl")
    wb = openpyxl.load_workbook(path, data_only=True)
    out: List[Dict[str, Any]] = []
    for ws in wb.worksheets:
        rows = [[c for c in r] for r in ws.iter_rows(values_only=True)]
        if not rows:
            continue
        hi = find_header_row(rows)
        if hi is None:
            print(f"[WARN] 工作表 {ws.title} 未识别到表头，跳过", file=sys.stderr)
            continue
        header = [str(c or "").strip() for c in rows[hi]]
        i_id = col_index(header, "用例编号", "编号", "ID")
        i_title = col_index(header, "用例标题", "用例名称", "标题")
        i_pri = col_index(header, "优先级", "级别")
        i_mod = col_index(header, "所属模块", "模块")
        i_type = col_index(header, "用例类型", "类型")
        i_path = col_index(header, "接口路径", "路径")
        i_method = col_index(header, "请求方法", "方法")
        if i_id is None and i_title is None:
            print(f"[WARN] 工作表 {ws.title} 缺编号与标题列，跳过", file=sys.stderr)
            continue
        for r in rows[hi + 1:]:
            if not any(r):
                continue
            cid = str(r[i_id]).strip() if i_id is not None and r[i_id] is not None else ""
            title = str(r[i_title]).strip() if i_title is not None and r[i_title] is not None else ""
            if not cid and not title:
                continue
            out.append({
                "id": cid or f"ROW-{ws.title}-{len(out)+1}",
                "title": title,
                "module": str(r[i_mod]).strip() if i_mod is not None and r[i_mod] else ws.title,
                "priority": (str(r[i_pri]).strip().upper() if i_pri is not None and r[i_pri] else "P1"),
                "type": str(r[i_type]).strip() if i_type is not None and r[i_type] else "",
                "path": str(r[i_path]).strip() if i_path is not None and r[i_path] else "",
                "method": (str(r[i_method]).strip().upper() if i_method is not None and r[i_method] else ""),
            })
    return out


def collect_pytest(root: str) -> List[Dict[str, Any]]:
    """把 pytest 工程里的 test 函数收集成用例，nodeid 可直接喂给 pytest。"""
    cases: List[Dict[str, Any]] = []
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if not (fn.startswith("test_") and fn.endswith(".py")):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root).replace("\\", "/")
            try:
                with open(full, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            except OSError:
                continue
            for m in re.finditer(r"^\s*def (test_\w+)\s*\(", text, re.MULTILINE):
                name = m.group(1)
                # 带 marker 的按 marker 推优先级：p0/critical → P0
                cases.append({
                    "id": f"{rel}::{name}",
                    "title": name.replace("test_", "").replace("_", " "),
                    "module": os.path.dirname(rel) or "tests",
                    "priority": "P0" if re.search(r"mark\.(p0|critical)", text) else "P1",
                    "adapter": "pytest",
                    "nodeid": full,
                    "func": name,
                })
    return cases


def load_suite(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    ap = argparse.ArgumentParser(description="挑回归/冒烟集")
    ap.add_argument("--xlsx", help="用例 Excel（testcase-generator / api-testcase-generator 产物）")
    ap.add_argument("--from-pytest", dest="pytest_dir", help="pytest 工程目录")
    ap.add_argument("--suite", help="在已有 suite.json 上做筛选")
    ap.add_argument("--priority", help="保留的优先级，逗号分隔，如 P0 或 P0,P1")
    ap.add_argument("--modules", help="保留的模块关键字，逗号分隔")
    ap.add_argument("--types", help="保留的用例类型关键字，逗号分隔")
    ap.add_argument("--limit", type=int, help="最多保留条数（按 P0 优先）")
    ap.add_argument("--name", default="回归集", help="套件名")
    ap.add_argument("--base-url", default="", help="接口根地址，写进 suite")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    raw: List[Dict[str, Any]] = []
    if args.xlsx:
        raw = read_xlsx(args.xlsx)
        for c in raw:
            c.setdefault("adapter", "manual")  # 用例表只有步骤描述，无请求体，默认需人工确认
            c.setdefault("source", os.path.basename(args.xlsx))
    elif args.pytest_dir:
        raw = collect_pytest(args.pytest_dir)
    elif args.suite:
        s = load_suite(args.suite)
        raw = s.get("cases", [])
        args.name = args.name if args.name != "回归集" else s.get("name", "回归集")
        args.base_url = args.base_url or s.get("base_url", "")
    else:
        print("[FATAL] 需要 --xlsx / --from-pytest / --suite 之一", file=sys.stderr)
        return 2

    total_in = len(raw)

    def keep(c: Dict[str, Any]) -> bool:
        if args.priority:
            allowed = {p.strip().upper() for p in args.priority.split(",")}
            if str(c.get("priority", "")).upper() not in allowed:
                return False
        if args.modules:
            keys = [m.strip() for m in args.modules.split(",") if m.strip()]
            if not any(k in str(c.get("module", "")) for k in keys):
                return False
        if args.types:
            keys = [t.strip() for t in args.types.split(",") if t.strip()]
            if not any(k in str(c.get("type", "")) for k in keys):
                return False
        return True

    kept = [c for c in raw if keep(c)]
    order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    kept.sort(key=lambda c: order.get(str(c.get("priority", "P1")).upper(), 9))
    if args.limit and len(kept) > args.limit:
        kept = kept[:args.limit]

    suite = {
        "name": args.name,
        "base_url": args.base_url,
        "auth": {"type": "none"},
        "cases": kept,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(suite, f, ensure_ascii=False, indent=2)

    auto = sum(1 for c in kept if c.get("adapter") in ("http", "pytest"))
    manual = len(kept) - auto
    print(f"输入 {total_in} 条 → 套件 {len(kept)} 条（可自动执行 {auto} / 需人工确认 {manual}）")
    print(f"已写入：{args.out}")
    if manual and args.xlsx:
        print("提示：来自用例表的条目只有步骤描述，需补 request/assert 才能自动跑；"
              "或在 suite.json 里把 adapter 改成 http 并填写 request。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
