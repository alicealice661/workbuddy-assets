#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""执行回归/冒烟套件，与基线对比，输出 run.json + junit.xml。

用法：
    python run_suite.py --suite suite.json --out runs/20261116-2200
    python run_suite.py --suite suite.json --out runs/x --promote      # 本轮作为新基线
    python run_suite.py --suite suite.json --out runs/x --only-new-failures

退出码：0 通过（或仅有已知失败）/ 1 有失败 / 2 套件或环境错误
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import requests

STATUS_PASS, STATUS_FAIL, STATUS_SKIP = "pass", "fail", "skip"
STATUS_MANUAL, STATUS_ERROR = "manual", "error"


def dig(obj: Any, path: str, default: Any = None) -> Any:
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


def build_session(suite: Dict[str, Any]) -> requests.Session:
    s = requests.Session()
    auth = suite.get("auth") or {"type": "none"}
    s.headers.update(suite.get("headers") or {})
    s.headers.setdefault("User-Agent", "reg-suite/1.0")
    if auth.get("type") == "bearer":
        token = os.environ.get(auth.get("token_env", ""), "") or auth.get("token", "")
        if not token:
            raise RuntimeError(f"bearer 认证缺少 token（{auth.get('token_env')}）")
        s.headers[auth.get("header", "Authorization")] = auth.get("prefix", "Bearer ") + token
    elif auth.get("type") == "login":
        body = dict(auth.get("json") or {})
        if auth.get("json_file"):
            with open(auth["json_file"], "r", encoding="utf-8") as f:
                body.update(json.load(f))
        r = s.request(auth.get("method", "POST"), suite.get("base_url", "").rstrip("/") + auth.get("path", "/login"),
                      json=body, timeout=20)
        if r.status_code >= 400:
            raise RuntimeError(f"登录失败 HTTP {r.status_code}: {r.text[:200]}")
        payload = r.json() if "json" in r.headers.get("Content-Type", "") else {}
        token = dig(payload, auth.get("token_path", "data.token"))
        if not token:
            raise RuntimeError("登录成功但未取到 token")
        s.headers[auth.get("header", "Authorization")] = auth.get("prefix", "Bearer ") + str(token)
    return s


# ---------------- http 适配器 ----------------
def run_http_case(case: Dict[str, Any], session: requests.Session, base_url: str,
                  default_timeout: int) -> Dict[str, Any]:
    req = case.get("request") or {}
    t0 = time.time()
    rec: Dict[str, Any] = {"status": STATUS_FAIL, "assertions": []}
    try:
        url = base_url.rstrip("/") + req.get("path", "")
        kwargs: Dict[str, Any] = {"timeout": int(req.get("timeout_s", default_timeout))}
        if req.get("json") is not None:
            kwargs["json"] = req["json"]
        if req.get("params"):
            kwargs["params"] = req["params"]
        r = session.request(req.get("method", "GET"), url, **kwargs)
        rec["duration_ms"] = int((time.time() - t0) * 1000)
        rec["http_status"] = r.status_code
        try:
            payload = r.json()
        except ValueError:
            payload = None

        ok = True
        exp_status = req.get("expect_status", "2xx")
        if exp_status == "2xx":
            st_ok = 200 <= r.status_code < 300
        elif isinstance(exp_status, list):
            st_ok = r.status_code in exp_status
        else:
            st_ok = r.status_code == int(exp_status)
        rec["assertions"].append({"label": f"状态码 {exp_status}", "pass": st_ok,
                                  "expected": exp_status, "actual": r.status_code})
        ok &= st_ok

        max_ms = req.get("max_ms")
        if max_ms:
            ms_ok = rec["duration_ms"] <= int(max_ms)
            rec["assertions"].append({"label": f"耗时 ≤{max_ms}ms", "pass": ms_ok,
                                      "expected": f"≤{max_ms}", "actual": rec["duration_ms"]})
            ok &= ms_ok

        for a in (req.get("assert") or []):
            path = a.get("path", "")
            actual = dig(payload, path)
            kind = a.get("kind", "equals")
            if kind == "exists":
                good = actual is not None
                expected = "存在"
            elif kind == "not_null":
                good = actual not in (None, "", [], {})
                expected = "非空"
            elif kind == "contains":
                good = a.get("value") in (actual if isinstance(actual, (list, str)) else str(actual or ""))
                expected = f"包含 {a.get('value')!r}"
            else:
                exp = a.get("value")
                try:
                    good = abs(float(actual) - float(exp)) < 1e-9
                except (TypeError, ValueError):
                    good = str(actual).strip() == str(exp).strip()
                expected = exp
            rec["assertions"].append({"label": a.get("label") or f"{path} {kind}", "pass": good,
                                      "expected": expected, "actual": actual})
            ok &= good

        rec["status"] = STATUS_PASS if ok else STATUS_FAIL
    except requests.RequestException as e:
        rec["duration_ms"] = int((time.time() - t0) * 1000)
        rec["status"] = STATUS_ERROR
        rec["message"] = f"{type(e).__name__}: {e}"
    return rec


# ---------------- pytest 适配器 ----------------
def _nodeid(case: Dict[str, Any]) -> str:
    nid = case.get("nodeid") or case.get("id", "")
    func = case.get("func")
    if func and "::" not in nid:
        return f"{nid}::{func}"
    return nid


def parse_junit(path: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not os.path.exists(path):
        return out
    tree = ET.parse(path)
    for tc in tree.iter("testcase"):
        name = tc.get("name", "")
        classname = tc.get("classname", "")
        dur = float(tc.get("time", "0") or 0)
        status, msg = STATUS_PASS, ""
        for child in tc:
            if child.tag in ("failure", "error"):
                status = STATUS_FAIL
                msg = (child.get("message") or (child.text or "")).strip()[:400]
                break
            if child.tag == "skipped":
                status = STATUS_SKIP
                msg = (child.get("message") or "").strip()[:200]
        out.append({"name": name, "classname": classname, "status": status,
                    "duration_ms": int(dur * 1000), "message": msg})
    return out


def run_pytest_cases(cases: List[Dict[str, Any]], out_dir: str) -> Dict[str, Dict[str, Any]]:
    """一次调起 pytest 跑完所有用例，再按函数名回填结果。"""
    nodeids = [_nodeid(c) for c in cases]
    nodeids = [n for n in nodeids if n and os.path.exists(n.split("::")[0])]
    result: Dict[str, Dict[str, Any]] = {}
    if not nodeids:
        return result
    junit = os.path.join(out_dir, "pytest-junit.xml")
    cmd = [sys.executable, "-m", "pytest", "-q", "--junitxml", junit] + nodeids
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    elapsed = int((time.time() - t0) * 1000)
    parsed = parse_junit(junit)
    by_name: Dict[str, Dict[str, Any]] = {}
    for p in parsed:
        by_name[p["name"]] = p
        by_name.setdefault(p["name"].split("[")[0], p)

    covered = 0
    for c in cases:
        func = c.get("func") or _nodeid(c).split("::")[-1]
        hit = by_name.get(func)
        if hit:
            covered += 1
            result[c["id"]] = {"status": hit["status"], "duration_ms": hit["duration_ms"],
                               "message": hit["message"],
                               "assertions": [{"label": "pytest 断言", "pass": hit["status"] == STATUS_PASS}]}
        else:
            result[c["id"]] = {"status": STATUS_ERROR, "duration_ms": 0,
                               "message": f"pytest 未产出该用例结果（exit={proc.returncode}）；"
                                          f"stdout 尾部：{proc.stdout[-200:]}",
                               "assertions": []}
    print(f"  pytest 执行 {len(nodeids)} 个 nodeid，{covered} 条匹配到结果，耗时 {elapsed}ms")
    return result


# ---------------- 基线对比 ----------------
def diff_with_baseline(cur: Dict[str, str], base: Dict[str, str]) -> Dict[str, List[Dict[str, str]]]:
    new_fail, fixed, still_fail = [], [], []
    for cid, st in cur.items():
        prev = base.get(cid)
        if st in (STATUS_FAIL, STATUS_ERROR):
            (still_fail if prev in (STATUS_FAIL, STATUS_ERROR) else new_fail).append({"id": cid, "status": st})
        elif st == STATUS_PASS and prev in (STATUS_FAIL, STATUS_ERROR):
            fixed.append({"id": cid, "status": st})
    new_cases = [{"id": cid} for cid in cur if cid not in base]
    removed = [{"id": cid} for cid in base if cid not in cur]
    return {"new_failures": new_fail, "fixed": fixed, "still_failing": still_fail,
            "new_cases": new_cases, "removed": removed}


def main() -> int:
    ap = argparse.ArgumentParser(description="执行回归/冒烟套件")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--baseline", help="基线文件，默认 baselines/<套件名>.json")
    ap.add_argument("--promote", action="store_true", help="本轮结果存为基线")
    ap.add_argument("--only-new-failures", action="store_true", help="仅新失败导致非 0 退出")
    ap.add_argument("--min-pass-rate", type=float, default=None, help="通过率下限，如 0.95")
    ap.add_argument("--timeout", type=int, default=20)
    args = ap.parse_args()

    try:
        with open(args.suite, "r", encoding="utf-8") as f:
            suite = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[FATAL] 读取套件失败：{e}", file=sys.stderr)
        return 2

    cases = suite.get("cases") or []
    if not cases:
        print("[FATAL] 套件里没有用例", file=sys.stderr)
        return 2

    os.makedirs(args.out, exist_ok=True)
    base_url = suite.get("base_url", "")
    started = datetime.now()

    try:
        session = build_session(suite) if any(c.get("adapter") == "http" and (c.get("request") or {}).get("path")
                                              for c in cases) else requests.Session()
    except RuntimeError as e:
        print(f"[FATAL] {e}", file=sys.stderr)
        return 2

    def kind_of(c: Dict[str, Any]) -> str:
        a = c.get("adapter", "http")
        if a == "pytest":
            return "pytest"
        if a == "manual":
            return "manual"
        return "http" if (c.get("request") or {}).get("path") else "manual"

    http_cases = [c for c in cases if kind_of(c) == "http"]
    pytest_cases = [c for c in cases if kind_of(c) == "pytest"]
    manual_cases = [c for c in cases if kind_of(c) == "manual"]

    print(f"套件：{suite.get('name')}  共 {len(cases)} 条"
          f"（http {len(http_cases)} / pytest {len(pytest_cases)} / 人工 {len(manual_cases)}）")

    results: List[Dict[str, Any]] = []
    t_all = time.time()
    for c in cases:
        k = kind_of(c)
        rec = {"id": c.get("id"), "title": c.get("title", ""), "module": c.get("module", ""),
               "priority": c.get("priority", "P1"), "adapter": k}
        if k == "manual":
            rec.update(status=STATUS_MANUAL, duration_ms=0,
                       message="无自动化脚本，需人工执行并在结果里确认")
            results.append(rec)
            continue
        if k == "http":
            r = run_http_case(c, session, base_url, args.timeout)
        else:
            r = {"status": STATUS_ERROR, "duration_ms": 0, "message": "pytest 结果待回填", "assertions": []}
        rec.update(r)
        results.append(rec)
        if k == "http":
            flag = {"pass": "PASS", "fail": "FAIL", "error": "ERR ", "skip": "SKIP"}.get(rec["status"], "?")
            print(f"  [{flag}] {rec['id']} {rec['title']}")

    if pytest_cases:
        print(f"  执行 pytest {len(pytest_cases)} 条…")
        pres = run_pytest_cases(pytest_cases, args.out)
        for c in pytest_cases:
            rec = next(r for r in results if r["id"] == c.get("id"))
            rec.update(pres.get(c["id"], {"status": STATUS_ERROR, "message": "无结果"}))
            flag = {"pass": "PASS", "fail": "FAIL", "error": "ERR ", "skip": "SKIP"}.get(rec["status"], "?")
            print(f"  [{flag}] {rec['id']} {rec['title']}")

    execd = [r for r in results if r["status"] in (STATUS_PASS, STATUS_FAIL, STATUS_SKIP, STATUS_ERROR)]
    passed = sum(1 for r in execd if r["status"] == STATUS_PASS)
    failed = [r for r in execd if r["status"] in (STATUS_FAIL, STATUS_ERROR)]
    pass_rate = round(passed / len(execd), 4) if execd else 0.0

    slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(suite.get("name", "suite")))
    base_path = args.baseline or os.path.join(os.path.dirname(os.path.abspath(args.suite)),
                                              "baselines", f"{slug}.json")
    base_status: Dict[str, str] = {}
    if os.path.exists(base_path):
        try:
            with open(base_path, "r", encoding="utf-8") as f:
                base_status = (json.load(f) or {}).get("statuses", {})
        except (OSError, json.JSONDecodeError):
            print(f"[WARN] 基线读取失败，忽略：{base_path}", file=sys.stderr)

    cur_status = {r["id"]: r["status"] for r in results if r["status"] != STATUS_MANUAL}
    diff = diff_with_baseline(cur_status, base_status)

    summary = {
        "suite": suite.get("name"),
        "started_at": started.isoformat(timespec="seconds"),
        "duration_s": round(time.time() - t_all, 1),
        "cases": len(cases),
        "executed": len(execd),
        "passed": passed,
        "failed": len(failed),
        "manual": len(manual_cases),
        "pass_rate": pass_rate,
        "baseline": base_path if base_status else None,
        "baseline_matched": bool(base_status),
        "new_failures": len(diff["new_failures"]),
        "fixed": len(diff["fixed"]),
        "still_failing": len(diff["still_failing"]),
    }
    summary["verdict"] = "PASS" if not failed else "FAIL"
    summary["has_new_failures"] = bool(diff["new_failures"])

    out = {"summary": summary, "diff": diff, "results": results}
    with open(os.path.join(args.out, "run.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    write_junit(results, os.path.join(args.out, "junit.xml"))

    if args.promote or not base_status:
        os.makedirs(os.path.dirname(base_path), exist_ok=True)
        with open(base_path, "w", encoding="utf-8") as f:
            json.dump({"suite": suite.get("name"), "saved_at": datetime.now().isoformat(timespec="seconds"),
                       "statuses": cur_status}, f, ensure_ascii=False, indent=2)
        print(f"基线已{'更新' if args.promote else '建立'}：{base_path}")

    print("\n" + "=" * 64)
    print(f"用例 {summary['passed']}/{summary['executed']} 通过 · 通过率 {pass_rate:.1%}"
          f" · 失败 {summary['failed']} · 人工待执行 {summary['manual']}")
    if base_status:
        print(f"对比基线：新失败 {summary['new_failures']} · 已修复 {summary['fixed']}"
              f" · 仍失败 {summary['still_failing']}")
        for d in diff["new_failures"]:
            print(f"  [新失败] {d['id']}")
        for d in diff["fixed"]:
            print(f"  [已修复] {d['id']}")
    print(f"结论：{summary['verdict']} · 耗时 {summary['duration_s']}s")
    print(f"结果：{os.path.join(args.out, 'run.json')}")
    print("=" * 64)

    gate_fail = bool(diff["new_failures"]) if (args.only_new_failures and base_status) else bool(failed)
    if args.min_pass_rate is not None and pass_rate < args.min_pass_rate:
        print(f"[GATE] 通过率 {pass_rate:.1%} 低于下限 {args.min_pass_rate:.1%}")
        gate_fail = True
    return 1 if gate_fail else 0


def write_junit(results: List[Dict[str, Any]], path: str) -> None:
    """顺带产一份 junit，可被 CI / 禅道直接消费。"""
    suite_el = ET.Element("testsuite", {
        "name": "regression-suite",
        "tests": str(len(results)),
        "failures": str(sum(1 for r in results if r["status"] in (STATUS_FAIL, STATUS_ERROR))),
        "errors": "0",
        "skipped": str(sum(1 for r in results if r["status"] in (STATUS_SKIP, STATUS_MANUAL))),
    })
    for r in results:
        tc = ET.SubElement(suite_el, "testcase", {
            "classname": str(r.get("module") or "default"),
            "name": str(r.get("id")),
            "time": f"{r.get('duration_ms', 0) / 1000:.3f}",
        })
        if r["status"] in (STATUS_FAIL, STATUS_ERROR):
            ET.SubElement(tc, "failure", {"message": str(r.get("message") or "断言失败")[:400]})
        elif r["status"] in (STATUS_SKIP, STATUS_MANUAL):
            ET.SubElement(tc, "skipped", {"message": str(r.get("message") or "跳过")[:200]})
    ET.ElementTree(suite_el).write(path, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    sys.exit(main())
