#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_scripts.py —— 从用例矩阵生成可运行的测试脚本（本地执行，无网络请求）。

默认生成**零依赖**产物：
  · 零依赖 Python 脚本（标准库 urllib.request + 自写断言），用户只要有 Python 3 就能跑
  · Postman collection JSON（无需本地 Python 环境）
可选生成 pytest 版本 —— **仅在用户确认本机已有 pytest / requests 时**。

安全红线：脚本用环境变量读取地址与 Token，**绝不硬编码真实凭证**；
**不生成越权 / 注入 / 重放用例，不生成攻击脚本**。

用法：
    python gen_scripts.py 用例矩阵.csv --out-dir apitestforge_output [--pytest] [--help]
"""

import argparse
import csv
import json
import os
import re
import sys
from collections import OrderedDict

DISCLAIMER = "生成物归用户所有；含接口信息，请勿外发；请在测试环境使用。"
PRIVATE_RE = re.compile(r"(^|\.)(10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|192\.168\.\d+\.\d+)$")

PY_HEADER = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 零依赖测试脚本，仅用 Python 标准库；无真实凭证；请在测试环境运行。
# 生成物归用户所有，可自由修改与二次分发。
# 生成时间：{stamp}
# 用法：python {filename}
#   环境变量：API_BASE_URL_ENV（被测服务地址，默认 http://127.0.0.1:8000）
#             AUTH_TOKEN_ENV（认证 Token，由你自己设置；脚本内无任何真实凭证）

import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("API_BASE_URL_ENV", "http://127.0.0.1:8000")
AUTH_TOKEN = os.environ.get("AUTH_TOKEN_ENV", "")

CASES = {cases}


def build_url(path, query=None):
    url = BASE_URL.rstrip("/") + path
    if query:
        url += "?" + "&".join("%s=%s" % (k, v) for k, v in query.items())
    return url


def request(method, path, headers=None, body=None, query=None, token=True):
    url = build_url(path, query)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token and AUTH_TOKEN:
        req.add_header("Authorization", "Bearer " + AUTH_TOKEN)
    for k, v in (headers or {{}}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except urllib.error.URLError as exc:
        print("  [网络错误] 无法连接到 %s" % url)
        print("  请确认：1) 被测服务是否已启动  2) API_BASE_URL_ENV 是否指向正确地址")
        print("  原始错误：%s" % exc)
        return None, ""


def expect_status(actual, expected):
    """expected 形如 '200' 或 '200 / 409'。"""
    options = [o.strip() for o in str(expected).split("/") if o.strip()]
    return str(actual) in options


def main():
    passed, failed, skipped = 0, 0, 0
    for case in CASES:
        print("\\n[%s] %s %s — %s" % (case["id"], case["method"], case["path"], case["desc"]))
        if case.get("skip_reason"):
            print("  [跳过] %s" % case["skip_reason"])
            skipped += 1
            continue
        status, text = request(case["method"], case["path"],
                               token=case.get("token", True))
        if status is None:
            skipped += 1
            continue
        if expect_status(status, case["expect_status"]):
            print("  [通过] 状态码 %s（期望 %s）" % (status, case["expect_status"]))
            passed += 1
        else:
            print("  [失败] 状态码 %s，期望 %s" % (status, case["expect_status"]))
            print("  响应片段：%s" % text[:200].replace("\\n", " "))
            failed += 1

    print("\\n===== 汇总：通过 %d / 失败 %d / 跳过 %d =====" % (passed, failed, skipped))
    print("提示：脚本只做语法与请求层面的自检，业务断言请按需补充。")
    print("安全提示：生成物含接口信息，请勿外发；请在测试环境运行。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
'''


def die(msg, code=2):
    print("[错误] " + msg, file=sys.stderr)
    print("建议：先跑 gen_cases.py 生成用例矩阵。", file=sys.stderr)
    return code


def read_cases(path):
    """读取用例矩阵 CSV。跳过文件开头以 # 开头的免责声明行（它们不是表头）。"""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        lines = fh.readlines()
    start = 0
    while start < len(lines) and lines[start].lstrip().startswith("#"):
        start += 1
    reader = csv.DictReader(lines[start:])
    return [r for r in reader if r.get("用例ID")]


def collect_private_hosts(text):
    found = set()
    for match in re.finditer(r"(?<![\d.])((?:10|172|192)\.\d+\.\d+\.\d+)(?![\d.])", text or ""):
        ip = match.group(1)
        if PRIVATE_RE.search(ip) or ip.startswith(("10.", "192.168.", "172.")):
            found.add(ip)
    for match in re.finditer(r"[\w.-]+\.local\b", text or ""):
        found.add(match.group(0))
    return sorted(found)


def to_python_cases(cases):
    out = []
    for c in cases:
        scenario = c.get("场景类型", "")
        skip = ""
        if scenario == "幂等":
            skip = "幂等语义需人工确认（是否支持 Idempotency-Key）"
        out.append(OrderedDict([
            ("id", c.get("用例ID", "")),
            ("method", c.get("方法", "GET")),
            ("path", c.get("路径", "/")),
            ("desc", "%s — %s" % (scenario, c.get("用例描述", ""))),
            ("expect_status", c.get("期望状态码", "200")),
            ("token", scenario != "权限"),
            ("skip_reason", skip),
        ]))
    return out


def build_postman(cases, name):
    items = []
    for c in cases:
        scenario = c.get("场景类型", "")
        raw = "{{API_BASE_URL_ENV}}%s" % c.get("路径", "/")
        header = [{"key": "Content-Type", "value": "application/json"}]
        if scenario != "权限":
            header.append({"key": "Authorization", "value": "Bearer {{AUTH_TOKEN_ENV}}"})
        items.append({
            "name": "%s %s — %s" % (c.get("用例ID", ""), c.get("方法", "GET"), c.get("用例描述", "")),
            "request": {
                "method": c.get("方法", "GET"),
                "header": header,
                "url": {"raw": raw, "host": ["{{API_BASE_URL_ENV}}"],
                        "path": [p for p in c.get("路径", "/").split("/") if p]},
                "description": "场景：%s；期望状态码：%s；断言：%s"
                               % (scenario, c.get("期望状态码", ""), c.get("断言要点", "")),
            },
            "event": [{
                "listen": "test",
                "script": {"type": "text/javascript", "exec": [
                    "pm.test(\"状态码符合期望\", function () {",
                    "    var expected = \"%s\".split(\"/\").map(function (s) { return s.trim(); });"
                    % c.get("期望状态码", "200"),
                    "    pm.expect(expected).to.include(String(pm.response.code));",
                    "});",
                ]},
            }],
        })
    return {
        "info": {
            "name": name,
            "description": DISCLAIMER + "\n变量 API_BASE_URL_ENV / AUTH_TOKEN_ENV 由你在 Collection Variables 中设置。",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [
            {"key": "API_BASE_URL_ENV", "value": "http://127.0.0.1:8000"},
            {"key": "AUTH_TOKEN_ENV", "value": ""},
        ],
        "item": items,
    }


def build_pytest(cases):
    lines = [
        "# -*- coding: utf-8 -*-",
        "# pytest 版本（可选）—— 需要本机已安装 pytest >= 7 与 requests >= 2.28",
        "# 无真实凭证：从环境变量读取 API_BASE_URL_ENV / AUTH_TOKEN_ENV",
        "import os",
        "import pytest",
        "import requests",
        "",
        'BASE_URL = os.environ.get("API_BASE_URL_ENV", "http://127.0.0.1:8000")',
        'AUTH_TOKEN = os.environ.get("AUTH_TOKEN_ENV", "")',
        "",
        "CASES = [",
    ]
    for c in cases:
        lines.append("    (%r, %r, %r, %r),"
                     % (c.get("方法", "GET"), c.get("路径", "/"),
                        c.get("期望状态码", "200"), c.get("用例描述", "")))
    lines += [
        "]",
        "",
        "",
        "@pytest.mark.parametrize('method,path,expected,desc', CASES)",
        "def test_case(method, path, expected, desc):",
        "    headers = {}",
        "    if AUTH_TOKEN:",
        '        headers["Authorization"] = "Bearer " + AUTH_TOKEN',
        "    resp = requests.request(method, BASE_URL.rstrip('/') + path, headers=headers, timeout=15)",
        "    options = [o.strip() for o in str(expected).split('/')]",
        "    assert str(resp.status_code) in options, '%s: 期望 %s，实际 %s' % (desc, expected, resp.status_code)",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="生成可运行的测试脚本（零依赖优先）")
    parser.add_argument("csv_path", help="用例矩阵 CSV")
    parser.add_argument("--out-dir", default="apitestforge_output", help="输出目录")
    parser.add_argument("--pytest", action="store_true",
                        help="同时生成 pytest 版本（仅在用户确认本机已有 pytest / requests 时使用）")
    args = parser.parse_args()

    if not os.path.exists(args.csv_path):
        return die("CSV 不存在：%s" % args.csv_path)
    cases = read_cases(args.csv_path)
    if not cases:
        return die("CSV 中没有用例记录")
    os.makedirs(args.out_dir, exist_ok=True)

    import datetime
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    py_cases = to_python_cases(cases)
    py_path = os.path.join(args.out_dir, "test_api.py")
    with open(py_path, "w", encoding="utf-8") as fh:
        fh.write(PY_HEADER.format(
            stamp=stamp, filename="test_api.py",
            cases=json.dumps(py_cases, ensure_ascii=False, indent=4)))

    pm_path = os.path.join(args.out_dir, "postman_collection.json")
    with open(pm_path, "w", encoding="utf-8") as fh:
        json.dump(build_postman(cases, "APITestForge 生成集合"), fh, ensure_ascii=False, indent=2)

    outputs = [py_path, pm_path]
    if args.pytest:
        pytest_path = os.path.join(args.out_dir, "test_api_pytest.py")
        with open(pytest_path, "w", encoding="utf-8") as fh:
            fh.write(build_pytest(cases) + "\n")
        outputs.append(pytest_path)

    private = collect_private_hosts(" ".join(str(c.get("入参摘要", "")) for c in cases))

    print("[完成] 生成 %d 个文件（共 %d 条用例）：" % (len(outputs), len(cases)))
    for path in outputs:
        print("  - %s" % os.path.abspath(path))
    print("")
    print("【使用许可】生成物归您所有，可自由用于商业项目、放入公司仓库、修改与二次分发，无需署名、无附加限制。")
    print("【环境变量】API_BASE_URL_ENV（默认 http://127.0.0.1:8000）/ AUTH_TOKEN_ENV（由你设置）")
    print("【安全提示】生成物含企业接口信息，请勿外发。")
    if private:
        print("【内网地址】检出内网地址：%s —— 请勿外发。" % "、".join(private))
    else:
        print("【内网地址】本次未检出内网地址。")
    print("[提醒] 请勿对生产环境发起真实请求；本技能不生成越权 / 注入 / 重放用例与攻击脚本。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
