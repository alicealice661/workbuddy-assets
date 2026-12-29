---
name: api-security-scan
description: 接口安全与越权注入扫描：从 OpenAPI/接口索引挑高危候选，自动执行未授权访问、水平越权（IDOR）、垂直越权、SQL 注入、路径穿越、模板注入、XSS 反射、敏感信息泄露八类检查，产出带证据与修复建议的 HTML 报告和可直接提单的缺陷 CSV。用户说「测越权」「扫一遍接口安全」「有没有注入」「未授权访问」「IDOR」「接口有没有漏洞」时使用。
version: 1.0.0
updated: 2026-11-16
agent_created: true
---

# 接口安全扫描（api-security-scan）

对**已授权的内网/测试系统**做接口层的鉴权与注入体检。不装 sqlmap、不跑字典爆破——
用「双账号对照 + 差异判定」的方法，把越权和注入变成可复现、可提单的证据。

## 〇、安全红线（先读，脚本也会强制）

1. **只扫有书面授权的目标**。脚本默认拒绝公网域名，必须显式 `--allow-public` 才放行；
2. **默认不发写请求**（POST/PUT/DELETE 一律跳过），开 `--allow-write` 前先确认测试数据可回滚；
3. 默认限速 5 req/s、单轮上限 400 请求，防止把被测环境打挂；
4. 证据落盘前自动脱敏（password/token/idCard/手机号/身份证号）；
5. **注入 payload 只做探测不做利用**：不拖库、不写文件、不反弹 shell，命中即止。

## 一、四步流程

```
① 挑靶（gen_matrix.py）──② 补料（账号/资源发现接口）──③ 扫描（run_scan.py）──④ 报告（make_report.py）
   从 OAS 按风险排序挑候选        填两个账号 + 一个"列我数据"的接口      双账号对照 + 差异判定        HTML + 缺陷 CSV
```

### ① 挑靶：从接口索引生成扫描矩阵

```bash
# 全量索引（三坤数智 1670 操作）→ 高危候选，默认只取 GET、按风险排序
python <skill>/scripts/gen_matrix.py --oas ~/.workbuddy/apifox-oas/sk-oms-merged.json -o targets.json --max 40

# 只挑某一类：--check idor / vertical / injection
# 只挑某模块：--module sk-oms-system；或某服务：--keyword sk-oms-account
```

风险排序规则：vertical(管理类路径) > idor(带资源 ID) > injection(可注入参数) >
path_traversal(文件路径) > unauth > sensitive。**写接口默认不进矩阵**（扫了也发不了包），
确实要测加 `--include-write` 并配合 `--allow-write`。

### ② 补料：填账号与资源发现（最关键的一步，别跳）

自动生成的矩阵里带 `_hint` 的字段必须人工补，否则对应项会标「未覆盖」而不是瞎猜：

- `accounts.json`：至少 **userA / userB 两个同角色普通账号**（越权对照的前提），
  可选 admin（管理接口基线）。登录方式、token/id 的 JSON 路径都要写实；
  凭证放文件里，别写在命令行。
- `targets[].resource.discover`：一个"userA 能列出自己数据"的接口 + 取 ID 的路径
  （如 `data.list[0].id`）。脚本从这里拿真实资源 ID 去做越权对照。
- `owner_markers`：响应里能证明"这数据是 userA 的"的字段路径（如 `data.userId`）。
  有它才能把越权标成「确认」，没有就只能是「疑似」。

### ③ 扫描

```bash
python <skill>/scripts/run_scan.py --config accounts.json --targets targets.json --out runs/s1
# 先用 --dry-run 看将发的请求；--only idor,vertical 只跑指定项
```

### ④ 报告

```bash
python <skill>/scripts/make_report.py --result runs/s1/scan.json --out 接口安全扫描报告.html
```

产物三件套：`scan.json`（机读）、`findings.csv`（**列名兼容缺陷清单标准列**，可直接交给
`defect-report-generator` / `zentao-bug-autosubmit`）、HTML 报告（结论横幅 + 风险分布 + 逐条证据 + 修复建议）。
退出码：有严重/高危问题时为 1，可直接接 CI 门禁。

## 二、检查项与判定口径

| 检查项 | 做法 | 判定为缺陷 | 默认定级 |
|---|---|---|---|
| unauth 未授权 | 不带凭证重放 | 2xx 且带业务数据 | 严重 |
| idor 水平越权 | B 账号请求 A 账号的资源 ID | 2xx 且归属标识=A（确认）/响应与 A 一致（疑似） | 严重/高 |
| vertical 垂直越权 | 低权账号访问管理接口 | 2xx | 严重 |
| sql 注入 | 单引号报错特征 + 布尔真假长度差 | 数据库报错 / 长度差 >20% | 高 |
| path_traversal | `../../etc/passwd` 等 | 响应含系统文件特征 | 高 |
| cmd 命令注入 | `;id` 等 | 响应含 `uid=`/`gid=` | 严重 |
| ssti 模板注入 | `${7*7}` 等 | 响应出现求值结果且无原始表达式 | 高 |
| xss 反射 | `<script>...` | payload 原样出现在响应体 | 中 |
| sensitive 泄露 | 扫响应键名/手机号/身份证模式 | 出现密码/证件/完整手机号等 | 中 |
| error/header 泄露 | 报错特征与版本头 | 命中特征 | 低 |

**对照思想贯穿始终**：每个风险点都要求先跑通"owner 正常访问"，再跑"越权访问"；
对照组（已知安全的接口）应零命中——**对照组误报说明扫描器有问题，先修扫描器**。

## 二点五、危级定稿前必须网查 + 灯色标记（2026-11-20 用户定稿）

1. **网查定级**：表里的「默认定级」只是起点。每个 finding 落报告/提单前，用 **WebSearch 核对主流口径**
   （SRC 收录标准、OWASP Risk Rating、同类案例的公开定级），按「可利用性 + 影响面」调级，并在
   md 报告里写一句依据（例：「验证码无频控可 OCR 撞库 → 主流判中危」）。拿不准时宁低不高，
   疑似项不定高危。
2. **灯色标记**：危级词前必须带灯色 emoji，写报告、写演练记录 md、写禅道标题时都一样：
   - 🔴 = 高危（内部值「严重/高」统一展示为 🔴 高危）
   - 🟠 = 中危
   - 🟤 = 低危
   - 信息级不加灯。
   HTML 报告的 `sev_label()` 已自动带灯；**findings.csv 保持纯文字危级**（机器可读，
   下游 zentao-bug-autosubmit 的 SEV_TO_LEVEL 不吃 emoji）。

## 三、报告怎么读（别只看总数）

1. **先看「未覆盖项」**：缺账号、缺资源 ID、写接口被跳过都算未覆盖，未覆盖 ≠ 通过；
2. **疑似 ≠ 确认**：越权没配 `owner_markers` 时只能标疑似，需人工点开证据确认；
3. **误报排查顺序**：登录失败（token 没取到）→ discover 接口 404 → 被测接口本来就不存在；
4. 修复建议每条都给了方向（网关统一鉴权 / SQL 参数化 / 归属过滤），可直接填进缺陷单。

## 四、在本机（2026-11-16 实测）

- 依赖：仅 `requests`（已装）。无需 sqlmap/nmap。
- 靶场验证：`C:/tmp/secdemo/server.py` 是一个带 7 类故意缺陷 + 4 个对照接口的本地靶场，
  扫描器 12 处命中、对照组零误报、退出码 1（已验证）。
- 对真实系统（18082 / 18080）扫描时：账号用测试账号；`NO_PROXY` 排除内网地址
  （本机全局代理 `127.0.0.1:57091` 会把请求劫走，见 qa-test-chain 环境表）。

## 五、与技能链的关系

- 上游：`api-index-sync-apifoxmcp` / `~/.workbuddy/apifox-oas/` 提供接口索引（gen_matrix 直接吃）；
- 下游：`defect-report-generator` / `zentao-bug-autosubmit` 直接消费 `findings.csv`；
- 兄弟：`perf-load-test`（压性能不压安全）、`data-consistency-check`（查数据对不对，不查权限）。
  **安全扫描和压测不要同时跑**——注入探测会产生 5xx，会污染压测的错误率门禁。

> 深入写法见 `references/payloads-and-signatures.md`（payload 全集与判定细节）、
> `references/authz-recipe.md`（越权测试的账号矩阵设计与真实案例步骤）。
