# -*- coding: utf-8 -*-
# pytest 模板脚本（模板，不是可直接运行的成品）
#
# 用途：当用户**确认本机已安装 pytest ≥ 7 与 requests ≥ 2.28** 时，
#       gen_scripts.py --pytest 会按此模板生成可运行的 pytest 用例。
# 本文件本身是**模板脚本**（官方 templates/ 语义：存放模板脚本或配置文件），
# 不被 AI 作为上下文读取；实际生成逻辑在 scripts/gen_scripts.py。
#
# 安全：无任何真实凭证 —— 一律从环境变量读取。

import os

import pytest
import requests

BASE_URL = os.environ.get("API_BASE_URL_ENV", "http://127.0.0.1:8000")  # 用户自己的环境变量
AUTH_TOKEN = os.environ.get("AUTH_TOKEN_ENV", "")                        # 用户自己的环境变量

# 由 gen_scripts.py 填充：(method, path, expected_status, description)
CASES = [
    # ("GET", "/api/users/1", "200", "正常路径 — 合法 ID 查询"),
    # ("GET", "/api/users/1", "401", "权限 — 未带 Token"),
]


@pytest.mark.parametrize("method,path,expected,desc", CASES)
def test_case(method, path, expected, desc):
    """expected 支持 '200' 或 '200 / 409' 两种写法。"""
    headers = {"Content-Type": "application/json"}
    if AUTH_TOKEN:
        headers["Authorization"] = "Bearer " + AUTH_TOKEN
    resp = requests.request(method, BASE_URL.rstrip("/") + path, headers=headers, timeout=15)
    options = [o.strip() for o in str(expected).split("/")]
    assert str(resp.status_code) in options, "%s：期望 %s，实际 %s" % (desc, expected, resp.status_code)
