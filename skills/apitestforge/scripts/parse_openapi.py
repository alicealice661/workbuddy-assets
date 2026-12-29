#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""parse_openapi.py —— 解析 OpenAPI / Swagger JSON → 接口清单（本地执行，无网络请求）。

v1 只支持 **JSON**（YAML 需 PyYAML，不在标准库 → 明确提示用户先转 JSON）。
支持 $ref 解析、oneOf / anyOf / allOf 展开、约束提取（enum / minimum / maximum / minLength / maxLength / pattern）。

用法：
    python parse_openapi.py api.json [--out 接口清单.csv] [--list] [--help]
"""

import argparse
import csv
import json
import os
import sys

DISCLAIMER = "生成物归用户所有；含接口信息，请勿外发；请在测试环境使用。"
COLUMNS = ["接口名", "方法", "路径", "参数名", "参数位置", "必填", "类型", "约束", "说明"]
CONSTRAINT_KEYS = ["enum", "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems",
                   "pattern", "format", "default", "example"]


def die(msg, code=2):
    print("[错误] " + msg, file=sys.stderr)
    print("建议：确认文件是 OpenAPI/Swagger 的 JSON（YAML 请先转 JSON）。", file=sys.stderr)
    return code


def load_spec(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".yaml", ".yml"):
        raise RuntimeError(
            "v1 只支持 JSON，检测到 YAML 文件。请先转换：\n"
            '  python -c "import yaml,json,sys;print(json.dumps(yaml.safe_load(open(sys.argv[1])),ensure_ascii=False))" %s\n'
            "（需你本机已安装 PyYAML）" % path
        )
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def resolve_ref(spec, ref):
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return {}
    node = spec
    for part in ref[2:].split("/"):
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return {}
    return node


def deref(spec, schema, depth=0):
    """递归解析 $ref，展开 allOf；depth 上限防环。"""
    if depth > 8 or not isinstance(schema, dict):
        return schema or {}
    if "$ref" in schema:
        return deref(spec, resolve_ref(spec, schema["$ref"]), depth + 1)
    out = dict(schema)
    if "allOf" in out:
        merged = {}
        for sub in out.pop("allOf"):
            merged.update(deref(spec, sub, depth + 1))
        out = {**merged, **out}
    for key in ("oneOf", "anyOf"):
        if key in out and out[key]:
            first = deref(spec, out[key][0], depth + 1)
            out = {**first, **{k: v for k, v in out.items() if k != key}}
    if out.get("type") == "array" and "items" in out:
        out["items"] = deref(spec, out["items"], depth + 1)
    if "properties" in out:
        out["properties"] = {k: deref(spec, v, depth + 1) for k, v in out["properties"].items()}
    return out


def constraints_of(schema):
    parts = []
    for key in CONSTRAINT_KEYS:
        if key in schema and schema[key] not in (None, ""):
            parts.append("%s=%s" % (key, schema[key]))
    if schema.get("type") == "array" and isinstance(schema.get("items"), dict):
        item_type = schema["items"].get("type", "object")
        parts.append("items:%s" % item_type)
    return "；".join(parts)


def walk_body(spec, schema, prefix=""):
    """展开请求体 schema 为参数行。"""
    rows = []
    schema = deref(spec, schema)
    props = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    for name, sub in props.items():
        sub = deref(spec, sub)
        full = ("%s.%s" % (prefix, name)) if prefix else name
        rows.append({"参数名": full, "参数位置": "body", "必填": "是" if name in required else "否",
                     "类型": sub.get("type", "object"), "约束": constraints_of(sub),
                     "说明": sub.get("description", "")})
        if sub.get("type") == "object" and sub.get("properties"):
            rows.extend(walk_body(spec, sub, full))
    return rows


def parse(spec):
    paths = spec.get("paths") or {}
    if not paths:
        raise RuntimeError("文档中未找到 paths（可能不是 OpenAPI / Swagger 文档）")
    global_security = bool(spec.get("security"))
    rows = []
    for path, methods in paths.items():
        if not isinstance(methods, dict):
            continue
        for method, op in methods.items():
            if method.lower() not in ("get", "post", "put", "patch", "delete", "head", "options"):
                continue
            op = deref(spec, op)
            name = op.get("summary") or op.get("operationId") or "%s %s" % (method.upper(), path)
            for param in (op.get("parameters") or []):
                param = deref(spec, param)
                schema = deref(spec, param.get("schema") or {})
                rows.append({
                    "接口名": name, "方法": method.upper(), "路径": path,
                    "参数名": param.get("name", ""), "参数位置": param.get("in", ""),
                    "必填": "是" if param.get("required") else "否",
                    "类型": schema.get("type", ""), "约束": constraints_of(schema),
                    "说明": param.get("description", ""),
                })
            body = op.get("requestBody") or {}
            body = deref(spec, body)
            content = (body.get("content") or {}).get("application/json") or {}
            if content.get("schema"):
                for item in walk_body(spec, content["schema"]):
                    item.update({"接口名": name, "方法": method.upper(), "路径": path})
                    rows.append(item)
            if not rows or rows[-1]["接口名"] != name:
                rows.append({"接口名": name, "方法": method.upper(), "路径": path,
                             "参数名": "（无参数）", "参数位置": "", "必填": "", "类型": "",
                             "约束": "需要认证" if (op.get("security") or global_security) else "",
                             "说明": op.get("description", "")})
    return rows


def main():
    parser = argparse.ArgumentParser(description="解析 OpenAPI / Swagger JSON → 接口清单（本地执行）")
    parser.add_argument("spec_path", help="OpenAPI / Swagger JSON 文件")
    parser.add_argument("--out", default="接口清单.csv", help="输出 CSV 路径")
    parser.add_argument("--list", action="store_true", help="只列出接口（用于让用户勾选）")
    args = parser.parse_args()

    if not os.path.exists(args.spec_path):
        return die("文件不存在：%s" % args.spec_path)
    try:
        spec = load_spec(args.spec_path)
    except RuntimeError as exc:
        return die(str(exc))
    except json.JSONDecodeError as exc:
        return die("JSON 解析失败：%s" % exc)

    try:
        rows = parse(spec)
    except RuntimeError as exc:
        return die(str(exc))

    endpoints = []
    seen = set()
    for r in rows:
        key = (r["方法"], r["路径"])
        if key not in seen:
            seen.add(key)
            endpoints.append(key)

    print("[解析] 共 %d 个接口、%d 条参数记录" % (len(endpoints), len(rows)))
    print("")
    print("接口清单（供勾选）")
    print("| # | 方法 | 路径 | 接口名 |")
    print("| --- | --- | --- | --- |")
    for i, (method, path) in enumerate(endpoints, 1):
        name = next((r["接口名"] for r in rows if r["方法"] == method and r["路径"] == path), "")
        print("| %d | %s | %s | %s |" % (i, method, path, name))

    if args.list:
        print("")
        print("[提示] 已列出接口清单，请让用户勾选本次要生成用例的接口。")
        return 0

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir and not os.path.isdir(out_dir):
        return die("输出目录不存在：%s" % out_dir)
    with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["# " + DISCLAIMER])
        writer.writerow(COLUMNS)
        for r in rows:
            writer.writerow([r.get(c, "") for c in COLUMNS])
    print("")
    print("[完成] 接口清单：%s" % os.path.abspath(args.out))
    print("[提醒] " + DISCLAIMER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
