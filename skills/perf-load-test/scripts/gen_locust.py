#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""按场景生成 locustfile.py（自包含，不依赖本技能目录）。

两种入口：
  1) 已有场景定义
     python gen_locust.py --scenario scenario.json --out ./perf-run
  2) 从合并后的 OpenAPI 里挑接口
     python gen_locust.py --oas sk-oms-merged.json --pick "/a/b,/c/d" \
            --host http://host:port --out ./perf-run

产物：<out>/locustfile.py、<out>/scenario.resolved.json
"""
import argparse
import json
import os
import re
import sys

TEMPLATE = '''# -*- coding: utf-8 -*-
"""自动生成，请勿手改。改场景 -> 改 scenario.resolved.json 或源 scenario.json -> 重跑 gen_locust.py"""
import json

from locust import HttpUser, between, task

CFG = json.loads(r"""__CFG__""")


def _dig(data, path):
    """按 a.b.c 取值；path 为空则原样返回。"""
    if not path:
        return data
    cur = data
    for part in str(path).split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit():
            cur = cur[int(part)] if int(part) < len(cur) else None
        else:
            return None
        if cur is None:
            return None
    return cur


class ApiUser(HttpUser):
    wait_time = between(*CFG.get("think_time", [0.3, 1.0]))

    def on_start(self):
        self.client.headers.update({"Content-Type": "application/json"})
        login = CFG.get("login")
        if not login:
            return
        with self.client.request(login.get("method", "POST"), login["path"],
                                 json=login.get("json"),
                                 catch_response=True, name="[login]") as r:
            if r.status_code >= 400:
                r.failure("login HTTP %s" % r.status_code)
                return
            try:
                body = r.json()
            except Exception:
                r.failure("login 返回非 JSON")
                return
            token = _dig(body, login.get("token_json_path", "token"))
            if not token:
                r.failure("login 没取到 token（检查 token_json_path）")
                return
            header = login.get("header", "Authorization")
            self.client.headers.update({header: "%s%s" % (login.get("header_prefix", ""), token)})
            r.success()

    def _call(self, idx):
        ep = CFG["endpoints"][idx]
        expect = ep.get("expect_status") or [200]
        kwargs = {"catch_response": True, "name": ep.get("name") or ep["path"]}
        if ep.get("query"):
            kwargs["params"] = ep["query"]
        if ep.get("json") is not None:
            kwargs["json"] = ep["json"]
        with self.client.request(ep.get("method", "GET"), ep["path"], **kwargs) as r:
            if r.status_code not in expect:
                r.failure("状态码 %s" % r.status_code)
                return
            key = ep.get("expect_json_key")
            if key and key not in (r.text or ""):
                r.failure("响应缺字段 %s" % key)
                return
            r.success()
'''

TASK_BLOCK = '''
    @task({weight})
    def ep_{idx}(self):
        self._call({idx})
'''


def op_name(op, path):
    return op.get("summary") or op.get("operationId") or path


def from_oas(oas_path, picks, host):
    doc = json.load(open(oas_path, encoding="utf-8"))
    eps = []
    missing = []
    for p in picks:
        p = "/" + p.strip().lstrip("/")     # Git Bash 会把 /开头的参数转成 Windows 路径，这里兜底归一
        item = doc.get("paths", {}).get(p)
        if not item:
            missing.append(p)
            continue
        method = "get" if "get" in item else sorted(item.keys())[0]
        op = item[method]
        query = {}
        for prm in op.get("parameters") or []:
            if prm.get("in") == "query" and prm.get("required"):
                t = (prm.get("schema") or {}).get("type", "string")
                query[prm["name"]] = 1 if t in ("integer", "number") else "1"
        eps.append({"name": op_name(op, p), "method": method.upper(), "path": p,
                    "weight": 1, "query": query or None,
                    "expect_status": [200], "expect_json_key": "code"})
    if missing:
        print("  [WARN] OpenAPI 里没有这些路径，已跳过：")
        for m in missing:
            print("         " + m)
    if not eps:
        sys.exit("没有可用接口，检查 --pick 是否与 Spec 里的 path 完全一致（含服务前缀）")
    return {"name": "OAS 选接口压测", "host": host or "", "login": None,
            "endpoints": eps,
            "stages": [{"users": 5, "spawn_rate": 1, "duration": "30s"},
                       {"users": 20, "spawn_rate": 2, "duration": "1m"}],
            "gates": {"max_error_rate": 0.01, "max_p95_ms": 800}}


def validate(cfg):
    problems = []
    if not cfg.get("host"):
        problems.append("缺 host（被测系统地址）")
    eps = cfg.get("endpoints") or []
    if not eps:
        problems.append("endpoints 为空")
    for i, e in enumerate(eps):
        if not e.get("path"):
            problems.append("endpoints[%d] 缺 path" % i)
    if not cfg.get("stages"):
        problems.append("stages 为空（至少一级梯度）")
    if problems:
        sys.exit("场景有问题：\n  - " + "\n  - ".join(problems))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", help="场景 JSON")
    ap.add_argument("--oas", help="合并后的 OpenAPI Spec")
    ap.add_argument("--pick", help="逗号分隔的接口 path，配合 --oas")
    ap.add_argument("--host", default="", help="被测系统地址，配合 --oas")
    ap.add_argument("--out", default="./perf-run")
    args = ap.parse_args()

    if args.scenario:
        cfg = json.load(open(args.scenario, encoding="utf-8"))
    elif args.oas and args.pick:
        cfg = from_oas(args.oas, [p.strip() for p in args.pick.split(",") if p.strip()], args.host)
    else:
        sys.exit("要么给 --scenario，要么给 --oas + --pick")

    validate(cfg)
    cfg.setdefault("think_time", [0.3, 1.0])
    cfg.setdefault("gates", {"max_error_rate": 0.01, "max_p95_ms": 800})

    os.makedirs(args.out, exist_ok=True)
    code = TEMPLATE.replace("__CFG__", json.dumps(cfg, ensure_ascii=False))
    for i, e in enumerate(cfg["endpoints"]):
        code += TASK_BLOCK.format(weight=max(1, int(e.get("weight", 1))), idx=i)

    # 用户类名固定，run_load 靠它找类
    code = code.replace("class ApiUser(HttpUser):", "class ApiUser(HttpUser):")
    locustfile = os.path.join(args.out, "locustfile.py")
    json.dump(cfg, open(os.path.join(args.out, "scenario.resolved.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    open(locustfile, "w", encoding="utf-8", newline="\n").write(code)

    total_w = sum(max(1, int(e.get("weight", 1))) for e in cfg["endpoints"])
    print("已生成：%s" % locustfile)
    print("  场景：%s ｜ 接口 %d 个（权重合计 %d）｜ 梯度 %d 级 ｜ host=%s"
          % (cfg.get("name", "-"), len(cfg["endpoints"]), total_w,
             len(cfg["stages"]), cfg.get("host")))
    print("  判据：错误率 ≤ %.0f%% ｜ P95 ≤ %sms"
          % (cfg["gates"].get("max_error_rate", 0.01) * 100, cfg["gates"].get("max_p95_ms", 800)))
    print("  下一步：python run_load.py --dir %s" % args.out)


if __name__ == "__main__":
    main()
