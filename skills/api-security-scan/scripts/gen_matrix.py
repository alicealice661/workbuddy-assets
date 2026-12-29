#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_matrix.py — 从 OpenAPI / parsed.json 生成越权与注入的扫描矩阵骨架。

不追求"全量 1670 个接口都扫"——那是压力测试，不是安全测试。
本脚本按风险特征挑**高价值候选**，把「该重点打哪些」变成一个可人工确认的短清单。

用法：
  python gen_matrix.py --oas ~/.workbuddy/apifox-oas/sk-oms-merged.json -o targets.json
  python gen_matrix.py --parsed parsed.json -o targets.json --module 账号 --max 60
"""
import argparse
import json
import re
import sys
from collections import Counter

# 路径特征 → 风险类型
ADMIN_KW = ("admin", "role", "permission", "menu", "authorize", "grant", "assign")
USER_KW = ("user", "staff", "account", "member", "employee")
FILE_KW = ("file", "upload", "download", "attach", "import", "export", "report")
AUTH_KW = ("login", "logout", "token", "auth", "password", "pwd", "reset")
ID_PARAM = re.compile(r"\{([^}]+)\}|:([A-Za-z_][A-Za-z0-9_]*)")

# 这些路径本身是登录入口，未授权探测没意义；写接口默认不当注入靶（会改数据）
SKIP_PATH_KW = ("logout", "/login", "/token", "/refresh", "captcha", "sms", "sendcode")
WRITE_SKIP_KW = ("delete", "remove", "cancel", "freeze", "unfreeze", "audit", "approve",
                 "submit", "pay", "refund", "reset", "bind", "unbind", "sync", "import")


def load_ops(path):
    """同时吃 OAS（paths/methods）和 swagger_parser.py 的 parsed.json（apis 列表）。"""
    d = json.load(open(path, encoding="utf-8"))
    ops = []
    if isinstance(d, dict) and "apis" in d:
        for a in d["apis"]:
            ops.append({
                "method": (a.get("method") or "GET").upper(),
                "path": a.get("path", ""),
                "summary": a.get("summary") or "",
                "params": a.get("params") or [],
                "tags": a.get("tags") or [],
                "request_body": a.get("request_body"),
            })
        return ops
    paths = d.get("paths") or {}
    for p, item in paths.items():
        for m, op in item.items():
            if m.lower() not in ("get", "post", "put", "patch", "delete", "head"):
                continue
            params = []
            for pr in (op.get("parameters") or []):
                params.append({"name": pr.get("name"), "in": pr.get("in"),
                               "required": pr.get("required", False)})
            # path 级参数继承
            for pr in (item.get("parameters") or []):
                params.append({"name": pr.get("name"), "in": pr.get("in"),
                               "required": pr.get("required", False)})
            ops.append({
                "method": m.upper(), "path": p,
                "summary": op.get("summary") or op.get("operationId") or "",
                "params": params,
                "tags": op.get("tags") or [],
                "request_body": "requestBody" in op,
            })
    return ops


def path_params(path):
    return [a or b for a, b in ID_PARAM.findall(path)]


def classify(op):
    """返回 (候选原因列表, 建议检查项集合)"""
    p = op["path"].lower()
    reasons, checks = [], set()

    if any(k in p for k in SKIP_PATH_KW):
        return [], set()

    has_id = bool(path_params(op["path"]))
    is_write = op["method"] in ("POST", "PUT", "PATCH", "DELETE")

    checks.add("unauth")  # 未授权访问对一切 GET 都便宜
    checks.add("sensitive")  # 敏感信息泄露，零成本

    if any(k in p for k in ADMIN_KW):
        checks.add("vertical")
        reasons.append("管理类路径")
    if any(k in p for k in USER_KW):
        reasons.append("用户数据路径")
        if has_id:
            checks.add("idor")
            reasons.append("带资源 ID")
    if has_id and "idor" not in checks:
        checks.add("idor")
        reasons.append("带资源 ID")

    qp = [x["name"] for x in op.get("params", []) if x.get("in") == "query" and x.get("name")]
    if op["method"] == "GET" and (qp or any(k in p for k in ("search", "query", "list", "page", "by"))):
        checks.add("injection")
        reasons.append("可注入查询参数")
    if any(k in p for k in FILE_KW):
        checks.add("path_traversal")
        reasons.append("文件/导入导出路径")
    if is_write:
        reasons.append("写接口（默认不扫注入，需 --allow-write）")

    return reasons, checks


def guess_param_names(op):
    """给用户填 payload 的字段名建议：优先 query 名，其次路径名。"""
    qs = [x["name"] for x in op.get("params", []) if x.get("in") == "query" and x.get("name")]
    if qs:
        return qs[:3]
    return path_params(op["path"])[:2]


def build(op, idx, module):
    reasons, checks = classify(op)
    if not checks:
        return None
    pid = f"SEC-{idx:03d}"
    pp = path_params(op["path"])
    t = {
        "id": pid,
        "module": module,
        "method": op["method"],
        "path": op["path"],
        "title": op["summary"] or op["path"],
        "auth": "userA",
        "checks": sorted(checks),
        "reasons": reasons,
        # 下面三项要人填：要么给真实示例值，要么给发现接口
        "params": {},
        "_hint_params": guess_param_names(op),
    }
    if "idor" in checks:
        t["resource"] = {
            "owner": "userA",
            "other": "userB",
            "discover": {"method": "GET", "path": "", "id_path": "data.list[0].id"},
            "_hint": "填一个 owner 账号能列出自己数据的接口，脚本从这里取真实 ID；"
                     "再填 owner_markers（如 data.userId）用于确认越权",
            "owner_markers": ["data.userId"],
        }
        if pp:
            t["_hint_id_param"] = pp[0]
    if "vertical" in checks:
        t["vertical"] = {"as": "userA", "_hint": "低权账号访问，期望 401/403"}
    if "injection" in checks:
        t["injection"] = {
            "location": "query",
            "params": [p for p in guess_param_names(op) if p] or ["q"],
            "groups": ["sql", "ssti", "xss"],
        }
    return t


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--oas", help="合并后的 OpenAPI json")
    g.add_argument("--parsed", help="swagger_parser.py 产出的 parsed.json")
    ap.add_argument("-o", "--out", default="targets.json")
    ap.add_argument("--module", help="只取该 tag/模块")
    ap.add_argument("--keyword", help="路径关键字过滤")
    ap.add_argument("--max", type=int, default=80, help="最多输出多少条候选（默认 80，按风险排序后截取）")
    ap.add_argument("--check", help="只保留含该检查项的候选，如 idor / vertical / injection")
    ap.add_argument("--include-write", action="store_true",
                    help="把 POST/PUT/DELETE 也纳入候选（扫描器默认不发写请求，需同步 --allow-write）")
    args = ap.parse_args()

    ops = load_ops(args.oas or args.parsed)
    if args.module:
        ops = [o for o in ops if args.module in (o.get("tags") or []) or args.module in o["path"]]
    if args.keyword:
        ops = [o for o in ops if args.keyword.lower() in o["path"].lower()]
    if not args.include_write:
        ops = [o for o in ops if o["method"] in ("GET", "HEAD")]

    RISK = {"vertical": 5, "idor": 4, "injection": 3, "path_traversal": 3, "unauth": 2, "sensitive": 1}
    cand, stat = [], Counter()
    for op in ops:
        tags = op.get("tags") or ["默认"]
        t = build(op, len(cand) + 1, tags[0])
        if not t:
            continue
        if args.check and args.check not in t["checks"]:
            continue
        cand.append(t)

    # 按「最危险的检查项」+ 路径长度排序：管理类优先，短路径（核心接口）优先
    cand.sort(key=lambda t: (-max(RISK.get(c, 0) for c in t["checks"]), len(t["path"])))
    targets = cand[: args.max]
    for i, t in enumerate(targets, 1):
        t["id"] = f"SEC-{i:03d}"
        stat.update(t["checks"])

    doc = {
        "name": "接口安全扫描矩阵",
        "generated_from": args.oas or args.parsed,
        "note": "检查项：unauth=未授权访问 / idor=水平越权 / vertical=垂直越权 / "
                "injection=注入 / path_traversal=路径穿越 / sensitive=敏感信息泄露。"
                "带 _hint 的字段需人工补真实值，否则该项会被跳过并在报告里列为「未覆盖」。",
        "targets": targets,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)

    print(f"接口总数 {len(ops)}，输出候选 {len(targets)} 条 -> {args.out}")
    print("检查项分布：" + " / ".join(f"{k} {v}" for k, v in stat.most_common()))
    need = sum(1 for t in targets if "idor" in t["checks"])
    print(f"提示：其中 {need} 条需要补 resource.discover 才能真跑越权，否则会被标为「未覆盖」")


if __name__ == "__main__":
    main()
