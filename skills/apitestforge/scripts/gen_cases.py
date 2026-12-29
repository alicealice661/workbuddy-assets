#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_cases.py —— 从接口清单生成测试用例矩阵（本地执行，无网络请求）。

方法论：references/用例设计方法论.md
安全边界：只生成功能性权限校验，**不生成越权 / 注入 / 重放用例**。

用法：
    python gen_cases.py 接口清单.csv [--out 用例矩阵.csv] [--selected selected.txt] [--help]
"""

import argparse
import csv
import os
import sys

DISCLAIMER = "生成物归用户所有；含接口信息，请勿外发；请在测试环境使用。"
COLUMNS = ["用例ID", "接口", "方法", "路径", "场景类型", "用例描述", "入参摘要",
           "期望状态码", "期望错误码", "断言要点", "需人工确认"]

SCENARIO_ORDER = ["正常路径", "必填缺失", "类型错误", "格式错误", "超长超短", "边界值",
                  "枚举越界", "权限", "幂等", "异常码"]


def die(msg, code=2):
    print("[错误] " + msg, file=sys.stderr)
    print("建议：先跑 parse_openapi.py 生成接口清单。", file=sys.stderr)
    return code


def read_rows(path):
    """读取接口清单 CSV。跳过文件开头以 # 开头的免责声明行（它们不是表头）。"""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        lines = fh.readlines()
    start = 0
    while start < len(lines) and lines[start].lstrip().startswith("#"):
        start += 1
    reader = csv.DictReader(lines[start:])
    return [r for r in reader if r.get("接口名")]


def parse_constraints(text):
    out = {}
    for part in (text or "").split("；"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def is_required(row):
    return (row.get("必填") or "").strip() in ("是", "true", "True", "1")


def sample_value(kind, cons):
    if "enum" in cons:
        return cons["enum"].split(",")[0].strip().strip("[]'\" ")
    if kind in ("integer", "number"):
        if "minimum" in cons:
            return cons["minimum"]
        return "1"
    if kind == "boolean":
        return "true"
    if kind == "array":
        return "[...]"
    if kind == "object":
        return "{...}"
    if cons.get("format") == "email":
        return "user@example.com"
    if cons.get("format") == "date":
        return "2026-10-13"
    if cons.get("format") == "uuid":
        return "00000000-0000-0000-0000-000000000000"
    return "test"


def gen_for_endpoint(rows, start_id):
    """为一个接口生成用例。返回 (用例行列表, 下一ID)。"""
    cases = []
    first = rows[0]
    name, method, path = first["接口名"], first["方法"], first["路径"]
    params = [r for r in rows if r.get("参数名") and r["参数名"] != "（无参数）"]
    need_auth = any("需要认证" in (r.get("约束") or "") for r in rows)
    cid = start_id

    def add(scenario, desc, args, status, code, assertion, confirm=""):
        nonlocal cid
        cases.append(["TC-%03d" % cid, name, method, path, scenario, desc, args,
                      status, code, assertion, confirm])
        cid += 1

    # 1) 正常路径
    happy_args = ", ".join("%s=%s" % (p["参数名"], sample_value(p.get("类型", "string"), parse_constraints(p.get("约束"))))
                           for p in params) or "无参数"
    add("正常路径", "全部必填参数合法", happy_args, "200", "—", "响应结构含必需字段")

    for p in params:
        cons = parse_constraints(p.get("约束"))
        ptype = p.get("类型", "string")
        pname = p["参数名"]
        if is_required(p):
            add("必填缺失", "缺少必填参数 %s" % pname, "%s=（空）" % pname, "400", "PARAM_MISSING", "错误码匹配")
            add("类型错误", "%s 传错误类型" % pname,
                "%s=非法类型值" % pname, "400", "PARAM_TYPE_INVALID", "状态码匹配")
        if "enum" in cons:
            add("枚举越界", "%s 取枚举外的值" % pname, "%s=__INVALID__" % pname, "400", "PARAM_INVALID", "状态码匹配")
        if "minimum" in cons or "maximum" in cons:
            lo = cons.get("minimum")
            hi = cons.get("maximum")
            if lo is not None:
                add("边界值", "%s = min-1" % pname, "%s=%d" % (pname, int(float(lo)) - 1), "400", "PARAM_OUT_OF_RANGE", "状态码匹配")
                add("边界值", "%s = min" % pname, "%s=%s" % (pname, lo), "200", "—", "状态码匹配")
            if hi is not None:
                add("边界值", "%s = max" % pname, "%s=%s" % (pname, hi), "200", "—", "状态码匹配")
                add("边界值", "%s = max+1" % pname, "%s=%d" % (pname, int(float(hi)) + 1), "400", "PARAM_OUT_OF_RANGE", "状态码匹配")
        if "maxLength" in cons:
            add("超长超短", "%s 超过 maxLength" % pname,
                "%s=%s" % (pname, "x" * (int(cons["maxLength"]) + 1)), "400", "PARAM_TOO_LONG", "状态码匹配")
        if "minLength" in cons and int(cons["minLength"]) > 0:
            add("超长超短", "%s 低于 minLength" % pname,
                "%s=%s" % (pname, "x" * (int(cons["minLength"]) - 1)), "400", "PARAM_TOO_SHORT", "状态码匹配")
        if cons.get("format") in ("email", "date", "uuid", "uri"):
            add("格式错误", "%s 格式不合法" % pname, "%s=not-a-%s" % (pname, cons["format"]), "400", "PARAM_FORMAT_INVALID", "状态码匹配")

    # 功能性权限校验（只做认证，不做越权）
    if need_auth:
        add("权限", "未带 Token", "无 Authorization 头", "401", "UNAUTHORIZED", "状态码匹配")
        add("权限", "无效 Token", "Authorization: Bearer __INVALID__", "401", "UNAUTHORIZED", "状态码匹配")

    # 幂等（仅写操作）
    if method.upper() in ("POST", "PUT", "PATCH"):
        add("幂等", "同一请求重复提交", "带相同 Idempotency-Key 连发两次", "200 / 409", "—",
            "两次结果一致或第二次返回冲突", "✅ 需确认幂等语义")

    # 资源不存在
    if any("{" in r.get("路径", "") for r in rows):
        add("异常码", "路径参数指向不存在的资源", "id=__NOT_EXIST__", "404", "NOT_FOUND", "状态码匹配")

    return cases, cid


def main():
    parser = argparse.ArgumentParser(description="生成接口测试用例矩阵（本地执行）")
    parser.add_argument("csv_path", help="parse_openapi.py 输出的接口清单 CSV")
    parser.add_argument("--out", default="用例矩阵.csv", help="输出 CSV 路径")
    parser.add_argument("--selected", default=None,
                        help="只处理 selected.txt 中列出的接口（每行一个 方法 路径）")
    args = parser.parse_args()

    if not os.path.exists(args.csv_path):
        return die("CSV 不存在：%s" % args.csv_path)
    rows = read_rows(args.csv_path)
    if not rows:
        return die("CSV 中没有接口记录")

    selected = None
    if args.selected:
        if not os.path.exists(args.selected):
            return die("selected 文件不存在：%s" % args.selected)
        with open(args.selected, "r", encoding="utf-8") as fh:
            selected = set(line.strip() for line in fh if line.strip())
        print("[勾选] 仅处理 %d 个接口" % len(selected))

    grouped = {}
    order = []
    for r in rows:
        key = (r["方法"], r["路径"])
        if selected is not None and ("%s %s" % key) not in selected and key[1] not in selected:
            continue
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(r)

    all_cases, cid = [], 1
    skipped = []
    for key in order:
        cases, cid = gen_for_endpoint(grouped[key], cid)
        if not cases:
            skipped.append((key[0], key[1], "文档信息不足，无法生成用例"))
            continue
        all_cases.extend(cases)

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir and not os.path.isdir(out_dir):
        return die("输出目录不存在：%s" % out_dir)
    with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["# " + DISCLAIMER])
        writer.writerow(COLUMNS)
        writer.writerows(all_cases)

    counts = {}
    for c in all_cases:
        counts[c[4]] = counts.get(c[4], 0) + 1

    print("[完成] 用例矩阵：%s（%d 个接口 / %d 条用例）" % (os.path.abspath(args.out), len(order), len(all_cases)))
    print("")
    print("| 场景类型 | 用例数 |")
    print("| --- | --- |")
    for s in SCENARIO_ORDER:
        if counts.get(s):
            print("| %s | %d |" % (s, counts[s]))
    print("| **合计** | **%d** |" % len(all_cases))
    print("")
    print("【覆盖度说明】")
    if selected is not None:
        total_ep = len(set((r["方法"], r["路径"]) for r in rows))
        print("  · 用户未选择：%d 个接口（本次未勾选，可随时补做）" % (total_ep - len(order)))
    if skipped:
        print("  · 无法生成：%d 个接口" % len(skipped))
        for method, path, reason in skipped:
            print("      - %s %s：%s" % (method, path, reason))
    print("")
    print("[安全边界] 本矩阵只含功能性权限校验，不含越权 / 注入 / 重放用例，不含攻击脚本。")
    print("[提醒] " + DISCLAIMER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
