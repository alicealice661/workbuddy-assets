---
name: chinaz-site-http-status
display_name: 网站 HTTP 状态
display_name_en: Website HTTP Status Check
description: 查询网站的 HTTP 请求响应状态，判断站点可访问性与请求执行情况。
description_zh: 查询网站的 HTTP 请求响应状态，判断站点可访问性与请求执行情况。
description_en: Check a website's HTTP response status to verify availability and request handling.
allowed-tools: get_site_http_status
version: 1.0.0
author: 站长之家
---

# 网站 HTTP 状态

当用户需要检查网站能否正常访问、查看 HTTP 响应状态码、排查站点异常或验证请求执行情况时使用。

## MCP 工具

- MCP：`https://aidata.chinaz.net/agent/mcp/10413`
- 工具：`get_site_http_status`
- 参数：
  - `domain`，字符串，必填，填写用户提供的网址，例如 `https://www.chinaz.com`。
  - `allowAutoRedirect`，字符串，必填，是否跟随重定向，填写 `true` 或 `false`；用户没有特别要求时填写 `false`，以便看到原始响应状态。

## 调用规则

1. 缺少目标时先询问，不要猜测；用户只给出域名时按原值传入，不要自行补全协议或 `www` 前缀。
2. 只调用 `get_site_http_status`，不要自行访问目标站点或其他未声明的检测服务。
3. 使用中文整理工具实际返回的状态码、响应状态和请求结果；缺失字段写“接口未返回”。
4. 输出时说明本次 `allowAutoRedirect` 取值；填写 `false` 时状态码可能是 301/302 等重定向响应，这不代表站点异常，需要最终状态时再以 `true` 重新查询。
5. 根据状态码区分“正常响应”“重定向”“客户端错误”“服务端错误”和“检测失败/结果未知”；超时、DNS 或网络失败不能描述为站点无法访问，也不据此判定站点整体可用性或安全性。
6. 首次连接或授权失效时使用标准 MCP OAuth，不要求用户粘贴 Token、Cookie、API Key、授权码或客户端密钥。
7. 参数错误、积分不足、目标非法或服务失败时如实说明平台返回的错误。
