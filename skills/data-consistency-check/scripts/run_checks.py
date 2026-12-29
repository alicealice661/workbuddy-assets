#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据一致性核对执行器：接口写 → 查库读回 → 断言比对。

用法：
    python run_checks.py --spec checks.json --out 运行目录 [--only CHK-001] [--dry-run]

退出码：0 全部通过 / 1 存在不一致 / 2 配置或环境错误
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dbc import Db, SqlGuardError, mask_row  # noqa: E402

PLACEHOLDER = re.compile(r"\$\{([^}]+)\}")
SENSITIVE_HINTS = ("password", "passwd", "pwd", "token", "secret", "id_card", "idcard",
                   "phone", "mobile", "salt", "private_key")


# ---------- 取值与占位符 ----------
def dig(obj: Any, path: str, default: Any = None) -> Any:
    """按 a.b.0.c 路径取值，支持列表下标。"""
    if path in ("", None):
        return obj
    cur = obj
    for part in str(path).split("."):
        if cur is None:
            return default
        if isinstance(cur, dict):
            cur = cur.get(part, default)
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return default
        else:
            return default
    return cur


def resolve(value: Any, ctx: Dict[str, Any]) -> Any:
    """把 "${resp.data.id}" 之类替换成实际值；整串就是一个占位符时保留原始类型。"""
    if not isinstance(value, str):
        return value
    whole = PLACEHOLDER.fullmatch(value.strip())
    if whole:
        return lookup(whole.group(1), ctx)
    return PLACEHOLDER.sub(lambda m: str(lookup(m.group(1), ctx)), value)


def lookup(expr: str, ctx: Dict[str, Any]) -> Any:
    expr = expr.strip()
    if expr.startswith("env."):
        return os.environ.get(expr[4:])
    if expr.startswith("resp."):
        return dig(ctx.get("resp", {}), expr[5:])
    if expr.startswith("capture."):
        return ctx.get("capture", {}).get(expr[8:])
    if expr.startswith("db."):
        return dig(ctx.get("db_values", {}), expr[3:])
    return ctx.get("capture", {}).get(expr)


def eq(actual: Any, expected: Any) -> bool:
    if actual is None and expected is None:
        return True
    if isinstance(actual, bool) or isinstance(expected, bool):
        return bool(actual) == bool(expected)
    try:
        return abs(float(actual) - float(expected)) < 1e-9
    except (TypeError, ValueError):
        return str(actual).strip() == str(expected).strip()


# ---------- 认证 ----------
def build_session(spec: Dict[str, Any]) -> tuple[requests.Session, Dict[str, Any]]:
    s = requests.Session()
    auth = spec.get("auth") or {"type": "none"}
    base = spec.get("base_url", "").rstrip("/")
    info: Dict[str, Any] = {"type": auth.get("type", "none")}
    s.headers.update(spec.get("headers") or {})
    s.headers.setdefault("User-Agent", "dc-check/1.0")

    if auth.get("type") in (None, "none"):
        return s, info

    if auth.get("type") == "bearer":
        token = os.environ.get(auth.get("token_env", ""), "") or auth.get("token", "")
        if not token:
            raise RuntimeError(f"bearer 认证缺少 token（环境变量 {auth.get('token_env')}）")
        s.headers[auth.get("header", "Authorization")] = auth.get("prefix", "Bearer ") + token
        info.update({"header": auth.get("header", "Authorization"), "token_from": auth.get("token_env", "literal")})
        return s, info

    if auth.get("type") == "login":
        body = dict(auth.get("json") or {})
        if auth.get("json_file"):
            with open(auth["json_file"], "r", encoding="utf-8") as f:
                body.update(json.load(f))
        url = base + auth.get("path", "/login")
        t0 = time.time()
        r = s.request(auth.get("method", "POST"), url, json=body, timeout=20)
        info.update({"login_url": url, "login_status": r.status_code,
                     "login_ms": int((time.time() - t0) * 1000)})
        if r.status_code >= 400:
            raise RuntimeError(f"登录失败 HTTP {r.status_code}: {r.text[:200]}")
        payload = r.json() if "json" in r.headers.get("Content-Type", "") else {}
        token = dig(payload, auth.get("token_path", "data.token")) or r.headers.get(auth.get("header", "Authorization"))
        if not token:
            raise RuntimeError(f"登录成功但没取到 token（token_path={auth.get('token_path')}）")
        s.headers[auth.get("header", "Authorization")] = auth.get("prefix", "Bearer ") + str(token)
        info.update({"header": auth.get("header", "Authorization"), "token_masked": str(token)[:4] + "***"})
        return s, info

    raise RuntimeError(f"不支持的 auth.type：{auth.get('type')}")


# ---------- 断言 ----------
def run_assertion(a: Dict[str, Any], resp: requests.Response, resp_json: Any,
                  db: Db, ctx: Dict[str, Any]) -> Dict[str, Any]:
    atype = (a.get("type") or "").lower()
    sql = a.get("sql", "")
    params = {k: resolve(v, ctx) for k, v in (a.get("params") or {}).items()}
    label = a.get("label") or atype
    rec: Dict[str, Any] = {"label": label, "type": atype, "sql": sql, "params": params, "pass": False}

    try:
        if atype == "row_exists":
            rows = db.query(sql, params)
            rec.update(expected="≥1 行", actual=f"{len(rows)} 行")
            rec["pass"] = bool(rows)
            if rows:
                rec["sample"] = mask_row(rows[0])
            return rec

        if atype == "row_absent":
            rows = db.query(sql, params)
            rec["expected"] = "0 行"
            rec["actual"] = f"{len(rows)} 行"
            rec["pass"] = len(rows) == 0
            return rec

        if atype == "field_equals":
            rows = db.query(sql, params)
            col = a.get("column")
            expect = resolve(a.get("expect"), ctx)
            actual = rows[0].get(col) if rows else None
            rec.update(expected=expect, actual=actual, column=col, rows=len(rows))
            rec["pass"] = bool(rows) and eq(actual, expect)
            if rows:
                rec["sample"] = mask_row(rows[0])
            return rec

        if atype == "field_not_null":
            rows = db.query(sql, params)
            col = a.get("column")
            actual = rows[0].get(col) if rows else None
            rec.update(expected="非空", actual=actual, column=col, rows=len(rows))
            rec["pass"] = bool(rows) and actual not in (None, "", 0, "0")
            if rows:
                rec["sample"] = mask_row(rows[0])
            return rec

        if atype == "count_match":
            actual = db.scalar(sql, params)
            expect = dig(resp_json or {}, a.get("response_path", ""))
            rec.update(expected=expect, actual=actual, response_path=a.get("response_path"))
            rec["pass"] = eq(actual, expect)
            return rec

        if atype == "count_op":
            actual = db.scalar(sql, params)
            value = resolve(a.get("value"), ctx)
            op = a.get("op", "==")
            ok = {
                "==": lambda x, y: eq(x, y),
                "!=": lambda x, y: not eq(x, y),
                ">": lambda x, y: float(x) > float(y),
                ">=": lambda x, y: float(x) >= float(y),
                "<": lambda x, y: float(x) < float(y),
                "<=": lambda x, y: float(x) <= float(y),
            }.get(op)
            if ok is None:
                raise ValueError(f"count_op 不支持 op={op}")
            rec.update(expected=f"{op} {value}", actual=actual)
            rec["pass"] = ok(actual, value)
            return rec

        raise ValueError(f"未知断言类型：{atype}（可用 row_exists/row_absent/field_equals/"
                         f"field_not_null/count_match/count_op）")

    except (SqlGuardError, ValueError) as e:
        rec.update(error=str(e), pass_=False)
        rec["pass"] = False
        return rec
    except Exception as e:  # 连接/超时等
        rec.update(error=f"{type(e).__name__}: {e}")
        rec["pass"] = False
        return rec


def mask_params(params: Dict[str, Any]) -> Dict[str, Any]:
    return {k: ("***" if any(h in k.lower() for h in SENSITIVE_HINTS) else v) for k, v in params.items()}


# ---------- 主流程 ----------
def run(spec: Dict[str, Any], only: Optional[str], dry_run: bool) -> Dict[str, Any]:
    started = datetime.now()
    t_start = time.time()
    checks = spec.get("checks") or []
    if only:
        checks = [c for c in checks if c.get("id") == only]
        if not checks:
            raise RuntimeError(f"没有 id={only} 的检查")

    db_cfg = spec.get("db") or {}
    db = Db(db_cfg)
    timeout = int(spec.get("request_timeout_s", 20))

    session, auth_info = (None, {"type": "skipped"})
    reset = spec.get("reset_between_checks", False)
    if not dry_run:
        session, auth_info = build_session(spec)

    results: List[Dict[str, Any]] = []
    for c in checks:
        rec: Dict[str, Any] = {"id": c.get("id", ""), "title": c.get("title", ""),
                               "module": c.get("module", ""), "priority": c.get("priority", "P1"),
                               "assertions": []}
        t0 = time.time()
        ctx: Dict[str, Any] = {"capture": {}, "db_values": {}}
        req = c.get("request") or {}
        try:
            if dry_run:
                rec["request"] = {"dry_run": True, "method": req.get("method"), "path": req.get("path")}
                rec["pass"] = True
                results.append(rec)
                continue

            url = spec.get("base_url", "").rstrip("/") + req.get("path", "")
            kwargs: Dict[str, Any] = {"timeout": timeout}
            if req.get("json") is not None:
                kwargs["json"] = {k: resolve(v, ctx) for k, v in req["json"].items()}
            if req.get("params"):
                kwargs["params"] = {k: resolve(v, ctx) for k, v in req["params"].items()}
            headers = {k: resolve(v, ctx) for k, v in (req.get("headers") or {}).items()}
            if headers:
                kwargs["headers"] = headers

            r = session.request(req.get("method", "GET"), url, **kwargs)
            dur = int((time.time() - t0) * 1000)
            try:
                body_json = r.json()
            except ValueError:
                body_json = None
            ctx["resp"] = body_json if body_json is not None else {}

            for name, path in (req.get("capture") or {}).items():
                ctx["capture"][name] = dig(body_json or {}, path)

            expect_status = req.get("expect_status", "2xx")
            status_ok = (200 <= r.status_code < 300) if expect_status == "2xx" else (
                r.status_code in expect_status if isinstance(expect_status, list)
                else r.status_code == int(expect_status))
            status_assert = {"label": f"HTTP 状态码 {expect_status}", "type": "http_status",
                             "expected": expect_status, "actual": r.status_code, "pass": status_ok}
            rec["assertions"].append(status_assert)

            rec["request"] = {"method": req.get("method", "GET"), "path": req.get("path"),
                              "url": url, "status": r.status_code, "duration_ms": dur,
                              "content_type": r.headers.get("Content-Type", ""),
                              "body_snippet": (r.text or "")[:400],
                              "captured": ctx["capture"]}
            rec["module"] = rec["module"] or (c.get("module") or "")

            for a in (c.get("assert") or []):
                rec["assertions"].append(run_assertion(a, r, body_json, db, ctx))

        except requests.RequestException as e:
            rec["request"] = {"method": req.get("method"), "path": req.get("path"), "error": str(e)}
            rec["assertions"].append({"label": "请求发送", "type": "http", "pass": False,
                                      "actual": f"{type(e).__name__}: {e}", "expected": "无异常"})
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {e}"
            rec["assertions"].append({"label": "检查执行", "type": "runtime", "pass": False,
                                      "actual": rec["error"], "expected": "无异常"})

        if reset:
            ctx["capture"].clear()
        rec["duration_ms"] = int((time.time() - t0) * 1000)
        rec["pass"] = bool(rec["assertions"]) and all(a.get("pass") for a in rec["assertions"])
        results.append(rec)

    db.close()

    total_a = sum(len(r["assertions"]) for r in results)
    passed_a = sum(1 for r in results for a in r["assertions"] if a.get("pass"))
    summary = {
        "spec": spec.get("name", ""),
        "base_url": spec.get("base_url", ""),
        "db": db.describe() if db_cfg else {},
        "auth": auth_info,
        "started_at": started.isoformat(timespec="seconds"),
        "duration_s": round(time.time() - t_start, 1),
        "checks": len(results),
        "checks_passed": sum(1 for r in results if r.get("pass")),
        "assertions": total_a,
        "assertions_passed": passed_a,
        "verdict": "PASS" if results and all(r.get("pass") for r in results) else "FAIL",
    }
    return {"summary": summary, "results": results}


def main() -> int:
    ap = argparse.ArgumentParser(description="数据一致性核对")
    ap.add_argument("--spec", required=True, help="检查定义 JSON")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--only", help="只跑某一条检查 id")
    ap.add_argument("--dry-run", action="store_true", help="只校验 spec 与 SQL，不发请求不连库")
    args = ap.parse_args()

    try:
        with open(args.spec, "r", encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[FATAL] 读取 spec 失败：{e}", file=sys.stderr)
        return 2

    # dry-run 也要先把 SQL 过一遍守卫，尽早暴露写语句
    if args.dry_run:
        from dbc import assert_select_only
        bad = []
        for c in spec.get("checks", []):
            for a in (c.get("assert") or []):
                try:
                    assert_select_only(a.get("sql", ""))
                except SqlGuardError as e:
                    bad.append(f"{c.get('id')}: {e}")
        if bad:
            print("[FAIL] SQL 违反只读约束：")
            for b in bad:
                print("  -", b)
            return 2
        print(f"[OK] spec 结构可解析，{len(spec.get('checks', []))} 条检查，SQL 全部只读")

    try:
        out = run(spec, args.only, args.dry_run)
    except RuntimeError as e:
        print(f"[FATAL] {e}", file=sys.stderr)
        return 2

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "results.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    s = out["summary"]
    print(f"\n{'='*64}\n一致性核对：{s['spec']}")
    print(f"接口 {s['base_url']}  |  库 {s['db'].get('driver','')} {s['db'].get('target','')} {s['db'].get('database','')}")
    print(f"{'='*64}")
    for r in out["results"]:
        flag = "PASS" if r.get("pass") else "FAIL"
        print(f"[{flag}] {r['id']} {r['title']}  ({r.get('duration_ms', 0)}ms)")
        for a in r["assertions"]:
            if a.get("pass"):
                continue
            exp = a.get("expected")
            act = a.get("actual")
            print(f"       × {a.get('label')}: 期望={exp!r} 实际={act!r}")
            if a.get("error"):
                print(f"         {a['error']}")
    print("-" * 64)
    print(f"检查 {s['checks_passed']}/{s['checks']} 通过 | 断言 {s['assertions_passed']}/{s['assertions']} | 结论 {s['verdict']} | {s['duration_s']}s")
    print(f"结果文件：{path}")
    return 0 if s["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
