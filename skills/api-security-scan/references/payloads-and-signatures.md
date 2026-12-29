# payload 全集与判定细节

## 一、payload 库（run_scan.py 内置，按组组织）

| 组 | payload | 判定特征 | 备注 |
|---|---|---|---|
| sql | `'` `"` | 响应含数据库/框架报错特征，或 HTTP 5xx | 报错型，最快 |
| sql | `1' AND '1'='1` vs `1' AND '1'='2` | 两次响应长度差 > max(80, 基线 20%) 且相对差 >20% | 布尔盲注 |
| sql | `1' ORDER BY 99--`、`') OR ('1'='1` | 同上 | 变体 |
| path | `../../../../etc/passwd` 及 URL 编码版 | `root:x:0:0` / `root:/bin/bash` / `daemon:x:` | Linux |
| path | `..\..\..\..\windows\win.ini` | `[extensions]` / `for 16-bit app support` | Windows |
| cmd | `;id` `|id` `$(id)` `` `id` `` `&&id` | 正则 `uid=\d+\(...` / `gid=\d+\(` | |
| ssti | `${7*7}` `{{7*7}}` `#{7*7}` `<%= 7*7 %>` | 响应含 `49` 且不含原始表达式 | 防把回显当命中 |
| xss | `<script>alert(1)</script>` | payload 原样出现在响应体 | 反射型风险 |
| nosql | `' || '1'=='1` `{"$ne":null}` | 命中报错特征 | MongoDB/LDAP 场景 |

## 二、报错特征清单（ERROR_SIG，命中即判报错型注入/信息泄露）

```
sql syntax / sqlstate / syntax error / unclosed quotation /
quoted string not properly terminated / ora-0 / pg::syntaxerror /
mysql_fetch / you have an error in your sql / java.lang. /
org.springframework / com.mysql / at java. / stacktrace /
traceback (most recent call last) / system.data.sqlclient /
sqlite3.operationalerror / undefined index / warning: mysqli /
odbc sql server driver
```

## 三、误报与漏报的已知边界

1. **统一错误页**：网关把 5xx 包装成统一文案时，报错特征失效 → 只剩布尔盲注；
   若接口对真假条件返回同样长度，只能人工验证。
2. **JSON API 的 XSS**：响应是 `application/json` 时浏览器不会执行脚本 → 定级「中」并
   在详情里注明"需以 HTML 渲染才可利用"，不要直接当高危报。
3. **递增 ID ≠ 可越权**：IDOR 判定必须看归属标识（owner_markers），纯靠状态码 2xx 会误报
   "公共资源"类接口。
4. **登录接口本身**：默认被 SKIP_PATH_KW 排除（logout/login/token/captcha/sms），
   不要对着登录接口做注入爆破——那是撞库，不是扫描。
5. **布尔盲注阈值**：20% 是经验值，列表接口分页大小变化就能造成 >20% 波动；
   判疑似时人工看两次响应的业务差异再定级。
6. **WAF/限流**：连续 429/403 说明被拦了，扫描结果只代表"绕过了的"，报告里注明即可。

## 四、脱敏规则（证据落盘前强制执行）

- 键名匹配 `password|passwd|pwd|idcard|id_card|idNo|bankCard|secret|secretKey|accessKey|privateKey|salt|token|refreshToken` → 值保留前 2 后 2，中间 `*`；
- 手机号 `1[3-9]\d{9}` → 前 3 + `****` + 后 4；
- 身份证号 18 位 → 前 6 + `********` + 后 4。
