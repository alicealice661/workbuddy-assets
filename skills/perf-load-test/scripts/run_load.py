#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""梯度加压执行器：先 1 用户冒烟，再按 stages 逐级压，超阈值自动停。

用法：
    python run_load.py --dir ./perf-run
    python run_load.py --dir ./perf-run --preflight 0 --keep-going --processes 2

产物（<dir> 下）：
    runs/stage<N>.json.json   locust 原始统计（每接口一行）
    runs/stage<N>_failures.csv 错误明细
    runs/stage<N>.log          locust 日志
    summary.json              汇总（报告脚本吃它）
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time


def parse_duration(s):
    """'30s' / '1m' / '2m30s' / '1h' -> 秒"""
    if isinstance(s, (int, float)):
        return int(s)
    total = 0
    for num, unit in re.findall(r"(\d+)\s*([smh])", str(s)):
        total += int(num) * {"s": 1, "m": 60, "h": 3600}[unit]
    return total or 30


def pct(hist, p):
    """hist: {ms_bucket_str: count} -> 百分位（ms）"""
    items = sorted((int(k), v) for k, v in hist.items())
    total = sum(v for _, v in items)
    if not total:
        return 0.0
    target = total * p
    acc = 0
    for bucket, cnt in items:
        acc += cnt
        if acc >= target:
            return float(bucket)
    return float(items[-1][0])


def summarize(stats, duration_s):
    """locust json（list）-> 汇总 dict"""
    reqs = sum(x.get("num_requests", 0) for x in stats)
    fails = sum(x.get("num_failures", 0) for x in stats)
    hist = {}
    for x in stats:
        for k, v in (x.get("response_times") or {}).items():
            hist[k] = hist.get(k, 0) + v
    total_time = sum(x.get("total_response_time", 0) for x in stats)
    per = []
    for x in stats:
        n = x.get("num_requests", 0)
        per.append({
            "name": x.get("name"),
            "method": x.get("method"),
            "requests": n,
            "failures": x.get("num_failures", 0),
            "avg_ms": round(total_time_of(x) / n, 1) if n else 0,
            "p95_ms": round(pct(x.get("response_times") or {}, 0.95), 1),
            "max_ms": round(x.get("max_response_time") or 0, 1),
            "error_rate": round((x.get("num_failures", 0) / n), 4) if n else 0,
        })
    per.sort(key=lambda d: (-d["p95_ms"], -d["requests"]))
    return {
        "requests": reqs,
        "failures": fails,
        "qps": round(reqs / duration_s, 1) if duration_s else 0,
        "avg_ms": round(total_time / reqs, 1) if reqs else 0,
        "p50_ms": round(pct(hist, 0.50), 1),
        "p95_ms": round(pct(hist, 0.95), 1),
        "p99_ms": round(pct(hist, 0.99), 1),
        "error_rate": round(fails / reqs, 4) if reqs else (1.0 if not reqs else 0),
        "per_endpoint": per,
    }


def total_time_of(x):
    return x.get("total_response_time", 0)


def read_failures(prefix):
    path = prefix + "_failures.csv"
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            try:
                cnt = int(row.get("Occurrences") or row.get("occurrences") or 0)
            except ValueError:
                cnt = 0
            out.append({"name": row.get("Name") or row.get("name"),
                        "error": (row.get("Error") or row.get("error") or "").strip()[:200],
                        "count": cnt})
    out.sort(key=lambda d: -d["count"])
    return out


def run_stage(workdir, stage, idx, processes):
    workdir = os.path.abspath(workdir)
    base = os.path.join(workdir, "runs", "stage%d" % idx)
    os.makedirs(os.path.dirname(base), exist_ok=True)
    cmd = [sys.executable, "-m", "locust",
           "-f", os.path.join(workdir, "locustfile.py"),
           "--headless",
           "-u", str(stage["users"]),
           "-r", str(stage.get("spawn_rate", 1)),
           "-t", str(stage.get("duration", "30s")),
           "--only-summary",
           "--exit-code-on-error", "0",
           "--json-file", base,
           "--csv", base]
    host = stage.get("host") or stage.get("_host")
    if host:
        cmd += ["--host", host]
    if processes and processes > 1:
        cmd += ["--processes", str(processes)]
    log = open(base + ".log", "w", encoding="utf-8")
    t0 = time.time()
    subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=workdir)
    log.close()
    elapsed = time.time() - t0
    stats_path = base + ".json"
    if not os.path.exists(stats_path):
        stats_path = base + ".json.json"      # 旧版 locust 会在已有后缀后再补一个
    if not os.path.exists(stats_path):
        return None, [], "没生成统计文件，见 %s" % (base + ".log")
    stats = json.load(open(stats_path, encoding="utf-8"))
    dur = parse_duration(stage.get("duration", "30s"))
    return summarize(stats, dur), read_failures(base), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="gen_locust.py 的输出目录")
    ap.add_argument("--preflight", type=int, default=1, help="1=先跑 1 用户冒烟（默认）")
    ap.add_argument("--keep-going", action="store_true", help="超阈值也继续后续梯度")
    ap.add_argument("--processes", type=int, default=0, help="locust 多进程（客户端压不满时用）")
    args = ap.parse_args()

    d = os.path.abspath(args.dir)
    cfg = json.load(open(os.path.join(d, "scenario.resolved.json"), encoding="utf-8"))
    host = cfg.get("host", "")
    gates = cfg.get("gates") or {}
    max_err = float(gates.get("max_error_rate", 0.01))
    max_p95 = float(gates.get("max_p95_ms", 800))

    print("场景：%s" % cfg.get("name", "-"))
    print("目标：%s ｜ 接口 %d 个 ｜ 判据：错误率 ≤ %.0f%%、P95 ≤ %sms"
          % (host, len(cfg["endpoints"]), max_err * 100, max_p95))

    summary = {"name": cfg.get("name"), "host": host, "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "gates": {"max_error_rate": max_err, "max_p95_ms": max_p95},
               "stages": [], "verdict": "unknown", "notes": []}

    if args.preflight:
        print("\n[冒烟] 1 用户 / 10s，确认登录与接口能通 …")
        smoke, fails, err = run_stage(d, {"users": 1, "spawn_rate": 1, "duration": "10s", "_host": host}, 0, 0)
        if err or smoke is None:
            print("  [FAIL] %s" % err)
            summary["verdict"] = "abort"
            summary["notes"].append("冒烟阶段未产出统计：" + str(err))
            json.dump(summary, open(os.path.join(d, "summary.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            return 2
        print("  请求 %d ｜ 失败 %d ｜ 错误率 %.1f%% ｜ P95 %.0fms"
              % (smoke["requests"], smoke["failures"], smoke["error_rate"] * 100, smoke["p95_ms"]))
        if smoke["requests"] == 0:
            print("  [FAIL] 一个请求都没发出去，检查 host / 登录 / 路径")
            summary["verdict"] = "abort"
            summary["notes"].append("冒烟 0 请求")
            json.dump(summary, open(os.path.join(d, "summary.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            return 2
        if smoke["failures"] > 0:
            print("  [FAIL] 冒烟就有失败，先修通再压。错误样例：")
            for f in fails[:3]:
                print("         %s ×%d：%s" % (f["name"], f["count"], f["error"]))
            summary["verdict"] = "abort"
            summary["notes"].append("冒烟失败 %d 次，已中止" % smoke["failures"])
            summary["preflight"] = smoke
            json.dump(summary, open(os.path.join(d, "summary.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            return 2
        summary["preflight"] = smoke
        print("  [OK] 通路正常，进入梯度加压")

    degraded_at = None
    for i, stage in enumerate(cfg["stages"], start=1):
        stage = dict(stage)
        stage["_host"] = host
        label = "%d 用户 × %s" % (stage["users"], stage.get("duration", "30s"))
        print("\n[第 %d 级] %s，ramp-up %s/s …" % (i, label, stage.get("spawn_rate", 1)))
        s, fails, err = run_stage(d, stage, i, args.processes)
        if err:
            print("  [ERROR] %s" % err)
            summary["notes"].append("第 %d 级执行失败：%s" % (i, err))
            summary["verdict"] = "error"
            break
        s.update({"stage": i, "users": stage["users"], "duration": stage.get("duration"),
                  "failures_top": fails[:5]})
        bad_err = s["error_rate"] > max_err
        bad_p95 = s["p95_ms"] > max_p95
        s["gate"] = "fail" if (bad_err or bad_p95) else "pass"
        summary["stages"].append(s)
        print("  请求 %d ｜ QPS %.1f ｜ P50 %.0f ｜ P95 %.0f ｜ P99 %.0f ｜ 错误率 %.2f%% ｜ %s"
              % (s["requests"], s["qps"], s["p50_ms"], s["p95_ms"], s["p99_ms"],
                 s["error_rate"] * 100, "达标" if s["gate"] == "pass" else "未达标"))
        if fails:
            print("  错误 TOP：%s ×%d（%s）" % (fails[0]["name"], fails[0]["count"], fails[0]["error"][:80]))
        if s["gate"] == "fail":
            degraded_at = label
            if not args.keep_going:
                summary["notes"].append("在「%s」出现劣化（错误率 %.2f%% / P95 %.0fms），已停止后续梯度"
                                        % (label, s["error_rate"] * 100, s["p95_ms"]))
                break

    ok_stages = [x for x in summary["stages"] if x["gate"] == "pass"]
    if summary["verdict"] != "error":
        if degraded_at:
            summary["verdict"] = "fail"
            summary["capacity"] = ("最高稳定档：%d 用户（QPS %.1f）；%s 出现劣化"
                                   % (ok_stages[-1]["users"], ok_stages[-1]["qps"], degraded_at)
                                   if ok_stages else "第一级就未达标")
        elif len(ok_stages) == len(cfg["stages"]):
            summary["verdict"] = "pass"
            last = summary["stages"][-1]
            summary["capacity"] = "全部 %d 级达标；最高档 %d 用户 / QPS %.1f / P95 %.0fms" % (
                len(ok_stages), last["users"], last["qps"], last["p95_ms"])
        else:
            summary["verdict"] = "fail"

    out = os.path.join(d, "summary.json")
    json.dump(summary, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n结论：%s" % (summary.get("capacity") or summary["verdict"]))
    print("汇总：%s" % out)
    print("下一步：python make_report.py --summary %s --out 压测报告.html" % out)
    return 0 if summary["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
