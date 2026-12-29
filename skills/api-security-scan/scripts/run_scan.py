#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_scan.py — 接口安全扫描执行器：未授权访问 / 水平越权 / 垂直越权 / 注入 / 路径穿越 / 敏感信息泄露。

安全红线（脚本内硬编码，不靠人记）：
  1. 默认只允许内网与回环地址，压公网域名必须显式 --allow-public；
  2. 默认不发 DELETE/PUT/PATCH，写接口需 --allow-write；
  3. 默认限速 --rps 5，单轮请求上限 --max-requests 400，防止把被测系统打挂；
  4. 响应证据落盘前按敏感键脱敏（password / token / idCard / phone ...）。

用法：
  python run_scan.py --config accounts.json --targets targets.json --out runs/scan1
  python run_scan.py ... --dry-run            # 只打印将要发的请求，不发包
  python run_scan.py ... --only idor,vertical
"""
import argparse
import csv
import ipaddress
import json
import os
import random
import re
import sys
import time
from urllib.parse import urljoin, urlparse

import requests
import urllib3
urllib3.disable_warnings()

# ---------------------------------------------------------------- payload 库

PAYLOADS = {
    "sql": ["'", "\"", "1' AND '1'='1", "1' AND '1'='2", "1 AND 1=2",
            "1' ORDER BY 99--", "') OR ('1'='1"],
    "path": ["../../../../etc/passwd", "..%2f..%2f..%2f..%2fetc%2fpasswd",
             "..\\..\\..\\..\\windows\\win.ini", "/etc/passwd"],
    "cmd": [";id", "|id", "$(id)", "`id`", "&&id"],
    "ssti": ["${7*7}", "{{7*7}}", "#{7*7}", "<%= 7*7 %>"],
    "xss": ["<script>alert(1)</script>", "\"><img src=x onerror=alert(1)>"],
    "nosql": ["' || '1'=='1", "{\"$ne\":null}"],
}

# 判定特征
ERROR_SIG = [
    "sql syntax", "sqlstate", "syntax error", "unclosed quotation", "quoted string not properly terminated",
    "ora-0", "pg::syntaxerror", "mysql_fetch", "you have an error in your sql",
    "java.lang.", "org.springframework", "com.mysql", "at java.", "stacktrace",
    "traceback (most recent call last)", "system.data.sqlclient", "sqlite3.operationalerror",
    "undefined index", "warning: mysqli", "odbc sql server driver",
]
TRAVERSAL_SIG = ["root:x:0:0", "root:/bin/bash", "[extensions]", "for 16-bit app support", "daemon:x:"]
CMD_SIG = [re.compile(r"uid=\d+\([a-z_]+\)"), re.compile(r"gid=\d+\(")]
SENSITIVE_KEY = re.compile(
    r'"(password|passwd|pwd|idcard|id_card|idNo|bankCard|secret|secretKey|accessKey|privateKey|'
    r'salt|token|refreshToken)"\s*:\s*"?([^",}]{4,})', re.I)
PHONE = re.compile(r'(?<!\d)(1[3-9]\d{9})(?!\d)')
IDCARD = re.compile(r'(?<!\d)(\d{17}[\dXx])(?!\d)')
SERVER_LEAK_HDR = ("server", "x-powered-by", "x-aspnet-version", "x-generator")

SEV_ORDER = {"严重": 4, "高": 3, "中": 2, "低": 1, "信息": 0}
SEV_MAP = {  # 检查项 → 默认严重程度
    "unauth": "严重", "idor": "高", "vertical": "严重", "sql": "高",
    "path_traversal": "高", "cmd": "严重", "ssti": "高", "xss": "中",
    "nosql": "中", "sensitive": "中", "error_leak": "低", "header_leak": "低",
}

BLOCK_STATUS = (401, 403, 404)
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")


# ---------------------------------------------------------------- 工具函数

def jget(obj, path, default=None):
    """支持 a.b[0].c 的取值，取不到返回 default。"""
    if path in (None, "", "."):
        return obj
    cur = obj
    for tok in re.split(r"\.(?![^\[]*\])", path):
        if not tok:
            continue
        for name, idx in re.findall(r"([^.\[\]]*)(?:\[(\d+)\])?", tok):
            if idx:
                name = name or ""
            if name:
                if isinstance(cur, dict):
                    cur = cur.get(name, default)
                elif isinstance(cur, list) and name.isdigit():
                    cur = cur[int(name)] if int(name) < len(cur) else default
                else:
                    return default
            if idx:
                if isinstance(cur, list) and int(idx) < len(cur):
                    cur = cur[int(idx)]
                else:
                    return default
            if cur is default:
                return default
    return cur


def fill_path(path, params):
    """把 {id}/:id 替换成真实值，并返回「被用于路径的键」，其余键作为 query 发送。"""
    used = set()

    def rep(m):
        k = m.group(1) or m.group(2)
        v = params.get(k)
        if v in (None, ""):
            return "{" + k + "}"
        used.add(k)
        return str(v)
    return re.sub(r"\{([^}]+)\}|:([A-Za-z_]\w*)", rep, path), used


def is_private_host(url):
    host = urlparse(url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return False  # 域名一律视为公网，需要显式放行


def mask(text, extra_keys=()):
    if not isinstance(text, str):
        return text
    def _k(m):
        val = m.group(2)
        keep = val[:2] + "*" * max(0, len(val) - 4) + val[-2:] if len(val) > 6 else "****"
        return f'"{m.group(1)}":"{keep}'
    out = SENSITIVE_KEY.sub(_k, text)
    out = PHONE.sub(lambda m: m.group(1)[:3] + "****" + m.group(1)[-4:], out)
    out = IDCARD.sub(lambda m: m.group(1)[:6] + "********" + m.group(1)[-4:], out)
    return out


def has_sig(body, sigs):
    low = (body or "").lower()
    return [s for s in sigs if s.lower() in low]


class Scanner:
    def __init__(self, cfg, args):
        self.cfg = cfg
        self.args = args
        self.base = cfg["base_url"].rstrip("/")
        self.accounts = cfg.get("accounts", {})
        self.auth_hdr = (cfg.get("auth") or {}).get("header", "Authorization")
        self.auth_prefix = (cfg.get("auth") or {}).get("prefix", "Bearer ")
        self.sessions, self.tokens, self.user_ids, self.roles = {}, {}, {}, {}
        self.requests_made = 0
        self.t0 = time.time()
        self.last = 0.0
        self.findings = []
        self.covered, self.skipped = [], []
        self._hdr_reported = False

    # ---------------- 发包 ----------------
    def _throttle(self):
        if self.args.rps and self.args.rps > 0:
            gap = 1.0 / self.args.rps
            wait = gap - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait + random.uniform(0, gap * 0.2))
        self.last = time.time()

    def request(self, method, path, account=None, params=None, json_body=None, headers=None):
        params = dict(params or {})
        path, used = fill_path(path, params)
        query = {k: v for k, v in params.items() if k not in used}
        url = path if path.startswith("http") else urljoin(self.base + "/", path.lstrip("/"))
        method = method.upper()
        if self.requests_made >= self.args.max_requests:
            raise RuntimeError(f"已达本轮请求上限 {self.args.max_requests}，停止发包（--max-requests 可调）")
        if self.args.dry_run:
            self.requests_made += 1
            qs = ("?" + "&".join(f"{k}={v}" for k, v in query.items())) if query else ""
            print(f"    [dry-run] {method} {url}{qs}"
                  f"{' body=' + json.dumps(json_body, ensure_ascii=False)[:80] if json_body else ''}")
            return {"dry": True, "status": 0, "body": "", "json": None, "headers": {}, "url": url}

        self._throttle()
        self.requests_made += 1
        sess = self.sessions.setdefault(account or "anon", requests.Session())
        hdrs = {"User-Agent": self.args.ua, "Accept": "application/json, */*"}
        hdrs.update(self.cfg.get("headers") or {})
        if headers:
            hdrs.update(headers)
        tok = self.tokens.get(account)
        if tok:
            hdrs[self.auth_hdr] = f"{self.auth_prefix}{tok}" if self.auth_prefix else tok
        try:
            r = sess.request(method, url, params=query or None, json=json_body, headers=hdrs,
                             timeout=self.args.timeout, verify=False, allow_redirects=False)
        except requests.RequestException as e:
            return {"status": -1, "body": "", "json": None, "headers": {}, "url": url, "error": str(e)}
        body = r.text or ""
        try:
            j = r.json()
        except ValueError:
            j = None
        return {"status": r.status_code, "body": body, "json": j,
                "headers": dict(r.headers), "url": r.url, "len": len(body)}

    # ---------------- 登录 ----------------
    def login_all(self):
        for name, acc in self.accounts.items():
            if name == "anon" or not acc.get("login"):
                if acc.get("token"):
                    self.tokens[name] = acc["token"]
                self.roles[name] = acc.get("role", "unknown")
                self.user_ids[name] = acc.get("user_id")
                continue
            lg = acc["login"]
            body = dict(lg.get("json") or {})
            if self.args.dry_run:
                print(f"  [dry-run] 登录 {name}: {lg.get('method', 'POST')} {lg.get('path')}")
                self.roles[name] = acc.get("role", "unknown")
                continue
            r = self.request(lg.get("method", "POST"), lg["path"], None,
                             json_body=body if body else None)
            if r["status"] not in (200, 201):
                print(f"  [WARN] 账号 {name} 登录失败 status={r['status']} {r.get('error', '')}")
                self.roles[name] = acc.get("role", "unknown")
                continue
            tok = jget(r["json"], lg.get("token_path", "data.token"))
            if not tok:
                tok = (r["headers"].get(self.auth_hdr) or "").replace(self.auth_prefix, "").strip()
            if tok:
                self.tokens[name] = tok
            uid = jget(r["json"], lg.get("id_path")) if lg.get("id_path") else acc.get("user_id")
            self.user_ids[name] = uid
            self.roles[name] = acc.get("role", "unknown")
            print(f"  登录 {name} ok  role={self.roles[name]}  uid={uid}  token={'有' if tok else '无(可能走 Cookie)'}")

    # ---------------- 记账 ----------------
    def add(self, target, check, severity, title, detail, req_ev, resp_ev, fix, confidence="确认"):
        f = {
            "id": f"{target['id']}-{check.upper()}",
            "target_id": target["id"],
            "module": target.get("module", ""),
            "check": check,
            "severity": severity,
            "confidence": confidence,
            "title": title,
            "detail": detail,
            "request": req_ev,
            "response": resp_ev,
            "fix": fix,
            "method": target["method"],
            "path": target["path"],
        }
        self.findings.append(f)
        icon = {"严重": "🔴", "高": "🔴", "中": "🟠", "低": "🟤"}.get(severity, "")
        print(f"    [!] {icon}{severity}/{check}: {title}")

    def ev(self, r, limit=500):
        return {"status": r.get("status"), "url": mask(r.get("url", "")),
                "body": mask((r.get("body") or "")[:limit]),
                "headers": {k: v for k, v in (r.get("headers") or {}).items()
                            if k.lower() in SERVER_LEAK_HDR}}

    # ---------------- 各检查项 ----------------
    def resolve_id(self, t):
        """取一个真实的资源 ID：优先 resource.id，其次用 discover 接口从 owner 账号列出来。"""
        res = t.get("resource") or {}
        if res.get("id"):
            return res["id"]
        disc = res.get("discover") or {}
        if not disc.get("path"):
            return None
        d = self.request(disc.get("method", "GET"), disc["path"],
                         res.get("owner", t.get("auth", "userA")), params=disc.get("params"))
        if d.get("dry") or d.get("status", -1) == -1:
            return None
        return jget(d.get("json"), disc.get("id_path", "data.list[0].id"))

    def resource_request(self, t, rid):
        """把资源 ID 填进路径或参数，返回 (path, params)。"""
        path = t["path"]
        params = dict(t.get("params") or {})
        idparam = t.get("_hint_id_param")
        if rid in (None, ""):
            return path, params
        if idparam:
            params[idparam] = str(rid)
        else:
            path = re.sub(r"\{[^}]+\}|:[A-Za-z_]\w*", str(rid), path, count=1)
        return path, params

    def check_unauth(self, t, base):
        acc = t.get("auth", "userA")
        if not (self.tokens.get(acc) or self.sessions.get(acc)):
            self.skipped.append((t["id"], "unauth", "无有效登录态，未授权探测无参照"))
            return
        path, params = t["path"], dict(t.get("params") or {})
        rid = None
        if (t.get("resource") or {}).get("discover") and re.search(r"\{[^}]+\}|:[A-Za-z_]\w*", path):
            rid = self.resolve_id(t)
            if rid is not None:
                path, params = self.resource_request(t, rid)
        r = self.request(t["method"], path, None, params=params)
        if r.get("dry"):
            return
        if r["status"] in BLOCK_STATUS or r["status"] == -1:
            return
        ok_shape = r["status"] in (200, 201) and (r.get("len") or 0) > 2
        if not ok_shape:
            return
        sev = "严重" if self._looks_like_data(r) else "高"
        self.add(t, "unauth", sev, f"{t.get('title') or t['path']} 未登录即可访问",
                 f"不携带任何凭证请求返回 {r['status']} 且带业务数据，鉴权未在服务端生效"
                 f"（{t['method']} {path}）。",
                 {"method": t["method"], "path": r.get("url") or path, "auth": "无（匿名）"},
                 self.ev(r),
                 "在网关或服务侧统一校验 token，匿名请求返回 401；不要只靠前端路由守卫。")

    def _looks_like_data(self, r):
        j = r.get("json")
        if isinstance(j, dict):
            for k in ("data", "result", "rows", "records", "list"):
                v = j.get(k)
                if v not in (None, "", [], {}):
                    return True
            return False
        return (r.get("len") or 0) > 60

    def check_idor(self, t):
        res = t.get("resource") or {}
        owner, other = res.get("owner", "userA"), res.get("other", "userB")
        if not (self.tokens.get(owner) or self.sessions.get(owner)) or \
           not (self.tokens.get(other) or self.sessions.get(other)):
            self.skipped.append((t["id"], "idor", f"账号 {owner}/{other} 无有效登录态"))
            return
        disc = res.get("discover") or {}
        rid = self.resolve_id(t)
        if not rid:
            self.skipped.append((t["id"], "idor", "缺 resource.id 或 discover 接口，取不到真实资源 ID"))
            return

        path, params = self.resource_request(t, rid)

        mine = self.request(t["method"], path, owner, params=params)
        if mine.get("dry"):
            return
        if mine["status"] not in (200, 201):
            self.skipped.append((t["id"], "idor",
                                 f"owner 自身取数失败 status={mine['status']}，无法构造越权对照"))
            return

        cross = self.request(t["method"], path, other, params=params)
        if cross["status"] in BLOCK_STATUS:
            return
        if cross["status"] not in (200, 201) or (cross.get("len") or 0) < 2:
            return

        owner_uid = self.user_ids.get(owner)
        markers = res.get("owner_markers") or []
        confirmed = False
        for mk in markers:
            v = jget(cross.get("json"), mk)
            if v is not None and owner_uid is not None and str(v) == str(owner_uid):
                confirmed = True
                break
        same_as_mine = (mine.get("body") or "")[:200] == (cross.get("body") or "")[:200]
        if not confirmed and same_as_mine:
            confirmed = True

        sev = "严重" if confirmed else "高"
        conf = "确认" if confirmed else "疑似"
        self.add(t, "idor", sev,
                 f"{t.get('title') or t['path']} 可用他人身份读取同一资源（水平越权）",
                 f"账号 {other} 使用账号 {owner} 的资源 ID（{rid}）请求成功返回 {cross['status']}，"
                 f"{'响应中的归属标识与 ' + owner + ' 一致' if confirmed else '响应与 owner 自身请求高度一致'}。",
                 {"method": t["method"], "path": cross.get("url") or path, "auth": f"{other}（非资源所有者）", "resource_id": str(rid)},
                 self.ev(cross),
                 "在数据访问层按当前登录用户过滤（where user_id = 当前用户），"
                 "不要只在 Controller 判断资源是否存在；越权判断放在取数 SQL 里最稳。", conf)

    def check_vertical(self, t):
        as_acc = (t.get("vertical") or {}).get("as", "userA")
        if self.roles.get(as_acc) in ("admin", "superadmin"):
            self.skipped.append((t["id"], "vertical", f"账号 {as_acc} 本身是管理员，不适合做越级对照"))
            return
        r = self.request(t["method"], t["path"], as_acc, params=t.get("params"))
        if r.get("dry"):
            return
        if r["status"] in BLOCK_STATUS or r["status"] == -1:
            return
        if r["status"] not in (200, 201):
            return
        self.add(t, "vertical", "严重",
                 f"{t.get('title') or t['path']} 普通账号可调管理接口（垂直越权）",
                 f"低权账号（role={self.roles.get(as_acc)}）请求 {t['method']} {t['path']} "
                 f"返回 {r['status']}，服务端未校验角色。",
                 {"method": t["method"], "path": r.get("url") or t["path"], "auth": f"{as_acc}（role={self.roles.get(as_acc)}）"},
                 self.ev(r),
                 "按角色/权限点做服务端鉴权（如 @PreAuthorize 或网关权限表），"
                 "不要用前端隐藏菜单来控制权限。")

    def check_injection(self, t):
        inj = t.get("injection") or {}
        loc = inj.get("location", "query")
        pnames = inj.get("params") or ["q"]
        groups = inj.get("groups") or ["sql", "ssti", "xss"]
        acc = t.get("auth", "userA")
        base_params = dict(t.get("params") or {})
        base = self.request(t["method"], t["path"], acc, params=base_params)
        if base.get("dry"):
            return
        if base["status"] == -1:
            return
        base_len = base.get("len") or 0

        for pname in pnames:
            for group in groups:
                if group == "sql":
                    self._sql(t, acc, pname, loc, base_params, base, base_len)
                elif group == "path":
                    self._path_traversal(t, acc, pname, loc, base_params)
                elif group == "cmd":
                    self._cmd(t, acc, pname, loc, base_params)
                elif group == "ssti":
                    self._ssti(t, acc, pname, loc, base_params)
                elif group == "xss":
                    self._xss(t, acc, pname, loc, base_params)

    def _send(self, t, acc, loc, params, pname, payload):
        p = dict(params)
        if loc == "query":
            p[pname] = payload
            return self.request(t["method"], t["path"], acc, params=p)
        body = dict((t.get("body") or {}))
        body[pname] = payload
        return self.request(t["method"], t["path"], acc, params=p, json_body=body)

    def _sql(self, t, acc, pname, loc, params, base, base_len):
        e1 = self._send(t, acc, loc, params, pname, "'")
        if e1.get("dry") or e1["status"] == -1:
            return
        hits = has_sig(e1["body"], ERROR_SIG)
        if hits or e1["status"] >= 500:
            self.add(t, "sql", "高", f"{pname} 参数存在 SQL 注入迹象（报错型）",
                     f"注入单引号后返回 {e1['status']}，响应出现数据库/框架报错特征：{hits or 'HTTP 5xx'}。",
                     {"method": t["method"], "path": e1.get("url") or t["path"], "param": pname, "payload": "'"},
                     self.ev(e1),
                     "全部 SQL 走参数化查询（MyBatis 用 #{} 而非 ${}），"
                     "并关闭生产环境详细报错（自定义 error handler）。")
            return

        t1 = self._send(t, acc, loc, params, pname, "1' AND '1'='1")
        t2 = self._send(t, acc, loc, params, pname, "1' AND '1'='2")
        if t1.get("dry") or t2.get("dry") or t1["status"] == -1 or t2["status"] == -1:
            return
        if t1["status"] in (200, 201) and t2["status"] in (200, 201):
            l1, l2 = t1.get("len") or 0, t2.get("len") or 0
            if abs(l1 - l2) > max(80, base_len * 0.2) and abs(l1 - l2) / max(base_len, 1) > 0.2:
                self.add(t, "sql", "高", f"{pname} 参数存在 SQL 注入迹象（布尔盲注）",
                         f"真条件与假条件响应长度差异显著：{l1} vs {l2}（基线 {base_len}）。",
                         {"method": t["method"], "path": t["path"], "param": pname,
                          "payload": "1' AND '1'='1  vs  1' AND '1'='2"},
                         self.ev(t2), "同上：参数化查询 + 统一入参校验。")

    def _path_traversal(self, t, acc, pname, loc, params):
        for pl in PAYLOADS["path"]:
            r = self._send(t, acc, loc, params, pname, pl)
            if r.get("dry") or r["status"] == -1:
                return
            if has_sig(r["body"], TRAVERSAL_SIG):
                self.add(t, "path_traversal", "高", f"{pname} 参数存在路径穿越",
                         f"传入 {pl} 后响应包含系统文件内容特征。",
                         {"method": t["method"], "path": r.get("url") or t["path"], "param": pname, "payload": pl},
                         self.ev(r),
                         "文件名与路径做白名单校验，服务端拼路径前 realpath 并校验前缀在允许目录内；"
                         "禁止把用户输入直接传 File/Paths.get。")
                return

    def _cmd(self, t, acc, pname, loc, params):
        for pl in PAYLOADS["cmd"]:
            r = self._send(t, acc, loc, params, pname, pl)
            if r.get("dry") or r["status"] == -1:
                return
            if any(sig.search(r["body"] or "") for sig in CMD_SIG):
                self.add(t, "cmd", "严重", f"{pname} 参数存在命令注入",
                         f"传入 {pl} 后响应包含命令执行结果（uid=/gid=）。",
                         {"method": t["method"], "path": r.get("url") or t["path"], "param": pname, "payload": pl},
                         self.ev(r),
                         "禁止拼接 shell 命令；必须调用时用参数数组形式且做白名单。")
                return

    def _ssti(self, t, acc, pname, loc, params):
        for pl in PAYLOADS["ssti"]:
            r = self._send(t, acc, loc, params, pname, pl)
            if r.get("dry") or r["status"] == -1:
                return
            if "49" in (r["body"] or "") and pl not in (r["body"] or ""):
                self.add(t, "ssti", "高", f"{pname} 参数疑似模板注入",
                         f"传入 {pl} 被服务端求值（响应出现 49 且不含原始表达式）。",
                         {"method": t["method"], "path": r.get("url") or t["path"], "param": pname, "payload": pl},
                         self.ev(r),
                         "模板变量与用户输入分离；不要 render_template_string(用户输入)。")
                return

    def _xss(self, t, acc, pname, loc, params):
        pl = PAYLOADS["xss"][0]
        r = self._send(t, acc, loc, params, pname, pl)
        if r.get("dry") or r["status"] == -1:
            return
        if pl in (r["body"] or ""):
            self.add(t, "xss", "中", f"{pname} 参数原样反射（反射型 XSS 风险）",
                     f"payload 未经转义出现在响应体中。若该响应被浏览器渲染为 HTML 即可执行脚本。",
                     {"method": t["method"], "path": r.get("url") or t["path"], "param": pname, "payload": pl},
                     self.ev(r),
                     "输出编码（HTML escape）；接口返回 JSON 时确保 Content-Type: application/json。")

    def check_sensitive(self, t, base):
        if base.get("dry") or not base:
            return
        body = base.get("body") or ""
        hits = {k.lower() for k, v in SENSITIVE_KEY.findall(body)
                if not re.match(r"^[0-9]{1,3}$", v or "")}
        ignore = {x.lower() for x in (t.get("sensitive_ignore") or [])}
        if not t.get("flag_token"):
            ignore.add("token")  # 登录/刷新类接口返回 token 属正常，需显式 flag_token 才报
        real = hits - ignore
        if real:
            self.add(t, "sensitive", "中", f"{t.get('title') or t['path']} 响应包含敏感字段",
                     f"响应体出现敏感键：{', '.join(sorted(real))}（已脱敏展示）。",
                     {"method": t["method"], "path": t["path"]},
                     self.ev(base, 300),
                     "列表/详情接口不返回密码、身份证、完整手机号等字段；"
                     "确需返回时做掩码，并在网关层做响应脱敏。")
        errs = has_sig(body, ERROR_SIG)
        if errs:
            self.add(t, "error_leak", "低", f"{t.get('title') or t['path']} 响应泄露内部报错信息",
                     f"响应包含技术栈特征：{errs[:2]}，可被用来定位框架版本与内部路径。",
                     {"method": t["method"], "path": t["path"]}, self.ev(base, 300),
                     "生产环境关闭 debug/堆栈输出，统一异常响应体。")
        leak = {k: v for k, v in (base.get("headers") or {}).items()
                if k.lower() in SERVER_LEAK_HDR and v and len(str(v)) > 3}
        if leak and not self._hdr_reported:
            self._hdr_reported = True  # 全站共性问题，只在首个命中的接口上报一次
            self.add(t, "header_leak", "低", "响应头泄露服务与框架版本",
                     f"响应头：{leak}（全站共性，仅此处上报一次）。",
                     {"method": t["method"], "path": t["path"]},
                     {"status": base.get("status"), "headers": leak},
                     "网关/反向代理隐藏 Server、X-Powered-By 等版本头。")

    # ---------------- 主流程 ----------------
    def run(self, doc):
        targets = doc.get("targets", [])
        only = {s.strip() for s in (self.args.only or "").split(",") if s.strip()}
        print(f"\n目标 {self.base}  候选 {len(targets)} 条  检查项 {only or '全部'}")
        for i, t in enumerate(targets, 1):
            checks = [c for c in t.get("checks", []) if not only or c in only]
            m = t["method"].upper()
            if m in WRITE_METHODS and not self.args.allow_write:
                self.skipped.append((t["id"], "all", f"{m} 写接口，默认跳过（--allow-write 开启）"))
                continue
            if m not in ("GET", "HEAD", "POST") and not self.args.allow_write:
                self.skipped.append((t["id"], "all", f"{m} 非只读方法，默认跳过"))
                continue
            print(f"  [{i}/{len(targets)}] {t['id']} {m} {t['path']}  {checks}")
            base = None
            if "unauth" in checks:
                base = self.request(m, t["path"], t.get("auth", "userA"), params=t.get("params"))
                self.check_unauth(t, None)
            if base is None:
                base = self.request(m, t["path"], t.get("auth", "userA"), params=t.get("params"))
            if "idor" in checks:
                self.check_idor(t)
            if "vertical" in checks:
                self.check_vertical(t)
            if "injection" in checks:
                self.check_injection(t)
            if "path_traversal" in checks:
                tmp = dict(t)
                tmp["injection"] = {"location": "query",
                                    "params": (t.get("injection") or {}).get("params", ["name"]),
                                    "groups": ["path"]}
                self.check_injection(tmp)
            if "sensitive" in checks:
                self.check_sensitive(t, base)
            self.covered.append(t["id"])

    def summary(self):
        sev = {}
        for f in self.findings:
            sev[f["severity"]] = sev.get(f["severity"], 0) + 1
        top = max([SEV_ORDER.get(f["severity"], 0) for f in self.findings], default=0)
        verdict = "PASS" if not self.findings else ("FAIL" if top >= 3 else "WARN")
        return {
            "ok": True,
            "target": self.base,
            "verdict": verdict,
            "severity": sev,
            "findings": self.findings,
            "covered": self.covered,
            "skipped": [{"id": a, "check": b, "reason": c} for a, b, c in self.skipped],
            "stats": {"requests": self.requests_made,
                      "duration_s": round(time.time() - self.t0, 1),
                      "targets": len(self.covered)},
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }


# ---------------------------------------------------------------- 落盘

CSV_COLS = ["编号", "标题", "严重程度", "状态", "端类型", "模块", "重现步骤",
            "实际结果", "预期结果", "解决方案建议", "发现日期"]


def write_csv(findings, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CSV_COLS)
        for i, x in enumerate(sorted(findings, key=lambda y: -SEV_ORDER.get(y["severity"], 0)), 1):
            step = (f"1. 使用 {x['request'].get('auth', '已登录账号')} 获取凭证；\n"
                    f"2. 发送 {x['method']} {x['request'].get('path', x['path'])}"
                    + (f"，参数 {x['request']['param']}={x['request'].get('payload')}"
                       if x['request'].get('payload') else "")
                    + f"；\n3. 观察响应状态码与响应体。")
            w.writerow([
                f"SEC-{i:03d}", x["title"], x["severity"], "待确认", "接口",
                x.get("module", ""), step,
                f"HTTP {x['response'].get('status')}；{x['detail']}",
                "应返回 401/403 或仅返回当前用户数据，且无数据库报错/敏感字段",
                x.get("fix", ""), time.strftime("%Y-%m-%d"),
            ])


def main():
    ap = argparse.ArgumentParser(description="接口安全扫描（未授权/越权/注入）")
    ap.add_argument("--config", required=True, help="账号与目标配置 json")
    ap.add_argument("--targets", required=True, help="扫描矩阵 json（gen_matrix.py 产出后人工补全）")
    ap.add_argument("--out", default="runs/scan", help="输出目录")
    ap.add_argument("--only", help="只跑指定检查项，逗号分隔：unauth,idor,vertical,injection,sensitive")
    ap.add_argument("--rps", type=float, default=5, help="限速（请求/秒），默认 5")
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--max-requests", type=int, default=400)
    ap.add_argument("--allow-write", action="store_true", help="允许对写接口发包（会改数据，慎用）")
    ap.add_argument("--allow-public", action="store_true", help="允许对公网目标扫描（需已获授权）")
    ap.add_argument("--dry-run", action="store_true", help="只打印将发的请求，不实际发包")
    ap.add_argument("--ua", default="SecScan/1.0 (authorized-internal-test)")
    args = ap.parse_args()

    cfg = json.load(open(args.config, encoding="utf-8"))
    doc = json.load(open(args.targets, encoding="utf-8"))
    base = cfg["base_url"]

    if not is_private_host(base) and not args.allow_public:
        print(f"[拒绝] {base} 不是内网/回环地址。对公网目标做扫描必须有书面授权，"
              f"确认后加 --allow-public。")
        sys.exit(2)

    os.makedirs(args.out, exist_ok=True)
    sc = Scanner(cfg, args)
    print("== 登录账号 ==")
    sc.login_all()
    sc.run(doc)
    res = sc.summary()

    json.dump(res, open(os.path.join(args.out, "scan.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    write_csv(res["findings"], os.path.join(args.out, "findings.csv"))

    print(f"\n== 结论：{res['verdict']} ==")
    print("风险分布：" + ("  ".join(f"{k} {v}" for k, v in
                                 sorted(res["severity"].items(), key=lambda x: -SEV_ORDER.get(x[0], 0)))
                          or "未发现"))
    print(f"覆盖 {len(res['covered'])} 条目标，跳过 {len(res['skipped'])} 项，"
          f"发包 {res['stats']['requests']} 次，耗时 {res['stats']['duration_s']}s")
    if res["skipped"]:
        print("未覆盖原因（前 8 条）：")
        for s in res["skipped"][:8]:
            print(f"  - {s['id']} {s['check']}: {s['reason']}")
    print(f"产物：{args.out}/scan.json  {args.out}/findings.csv")

    if res["verdict"] == "FAIL" and not args.dry_run:
        sys.exit(1)


if __name__ == "__main__":
    main()
