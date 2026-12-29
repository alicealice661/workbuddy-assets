---
name: perf-load-test
description: 接口/页面压力测试与容量评估：按场景生成 locust 脚本、梯度加压、采集 QPS/响应时间/错误率，出带判据的压测报告，并给出瓶颈线索。用户说「压测」「压力测试」「性能测试」「并发多少能扛」「系统会不会被打挂」「接口 QPS 上限」「做一次容量评估」「响应慢是不是性能问题」时使用。
version: 1.0.0
updated: 2026-11-16
agent_created: true
---

# 压测（性能 / 容量验证）

> **测试链位置**：`qa-test-chain` 第 ④ 环的**第四条执行链**（Web/H5、设备端、接口之后）。
> 上游：`api-index-sync-apifoxmcp`（拿接口清单）、`testcase-generator`（拿关键业务链路）。
> 下游：缺陷进 `defect-report-generator` 的同一份 CSV；结论回填 `testcase-generator`。

压测不是"打一发看会不会崩"，是**带判据的容量验证**：压到什么量、P95 是多少、错误率多少、拐点在哪。

## 一、开工前必须先确认三件事

| 要确认 | 为什么 | 不确定就怎么办 |
|---|---|---|
| **目标环境能不能压** | 生产库被打爆、写接口灌脏数据是不可逆事故 | 只压测试/预发；生产必须**书面授权 + 只读接口 + 低并发**（≤5 用户） |
| **压哪条链路** | 打首页和打登录+列表，结论完全不同 | 从 `api-index-sync` 的索引里挑 3~5 个核心接口，按真实比例配权重 |
| **过不过的判据** | 没有判据的报告只能写"挺快的" | 默认：P95 ≤ 800ms、错误率 ≤ 1%、无 5xx；用户有 SLA 就用 SLA |

缺失的用户没给，就按默认值跑，并在报告里**显式写"判据为默认值，需与业务确认"**。

## 二、四步走

```
① 场景  gen_locust.py  ──→  locustfile.py + scenario.resolved.json
② 冒烟  1 用户 10s      ──→  登录通、接口 2xx，否则立刻停（别拿压测当调试）
③ 加压  run_load.py     ──→  梯度跑、超阈值自动停、summary.json
④ 报告  make_report.py  ──→  report.html（判据 / 拐点 / 瓶颈线索）
```

### ① 写场景（scenario.json）

```json
{
  "name": "数智系统-读接口基线",
  "host": "http://<REDACTED_PRIVATE_IP>:18082",
  "login": {"path": "/api/auth/h5Login", "method": "POST",
            "json": {"loginName": "***", "password": "***"},
            "token_json_path": "token", "header": "Authorization", "header_prefix": ""},
  "endpoints": [
    {"name": "员工列表", "method": "GET", "path": "/api/sk-oms-account/staff/list",
     "weight": 5, "query": {"pageNum": 1, "pageSize": 10}}
  ],
  "stages": [{"users": 5, "spawn_rate": 1, "duration": "30s"},
             {"users": 20, "spawn_rate": 2, "duration": "1m"}],
  "gates": {"max_error_rate": 0.01, "max_p95_ms": 800}
}
```

- **权重按真实流量比例配**：列表页权重高、导出接口低，别一律 1。
- **写接口要单独成组**并说明造了什么数据、怎么清理；没清理方案就别压写接口。
- 完整字段见 `templates/scenario.example.json`。

### ② 生成脚本

```bash
python ~/.workbuddy/skills/perf-load-test/scripts/gen_locust.py \
  --scenario scenario.json --out ./perf-run
```

也可以直接从合并后的 OpenAPI 挑接口：

```bash
python ~/.workbuddy/skills/perf-load-test/scripts/gen_locust.py \
  --oas ~/.workbuddy/apifox-oas/sk-oms-merged.json \
  --pick "/sk-oms-account/staff/list,/sk-oms-app/medicineOrder/list" \
  --host http://<REDACTED_PRIVATE_IP>:18082 --out ./perf-run
```

生成物：`locustfile.py`（自包含，不依赖本技能目录）、`scenario.resolved.json`。

### ③ 执行

```bash
python ~/.workbuddy/skills/perf-load-test/scripts/run_load.py --dir ./perf-run
```

- 先跑 **1 用户 / 10s 冒烟**，有失败就停并打印错误摘要（不做这一步，后面全是脏数据）
- 按 `stages` 逐级加，每级单独一次 locust 进程，避免上一级残留 users 污染
- 任一级 **错误率超阈值 → 立即停后续级**（`--keep-going` 可关掉），并在报告里标「在此级出现劣化」
- 产物：`perf-run/runs/stage<N>-*.json` + `summary.json`

### ④ 出报告

```bash
python ~/.workbuddy/skills/perf-load-test/scripts/make_report.py \
  --summary ./perf-run/summary.json --out 压测报告.html
```

报告含：结论（通过/不通过）、判据、梯度表（QPS/P50/P95/P99/错误率）、最慢接口 TOP5、错误分布、复现命令。
报告给业务看结论，给开发看瓶颈——**每个结论后面必须有数字**。

## 三、指标口径（别混着说）

| 指标 | 口径 | 怎么看 |
|---|---|---|
| QPS | 成功请求数 / 实际压测秒数 | 随并发上升而**不再增长**的位置就是拐点 |
| P95 | 95% 请求的响应时间上限 | 体验判据用它，不用平均值（平均值会掩盖长尾） |
| 错误率 | (失败请求 / 总请求) | 含连接超时、5xx；4xx 要区分"业务正常拒绝"和"接口坏了" |
| 拐点 | QPS 停滞 + P95 陡升 + 错误抬头 三者同时出现 | 报告里必须写"在 N 并发出现拐点" |

## 四、安全红线（违反就是事故）

1. **没授权不压生产**；不确定是不是生产，就当生产处理。
2. **先 1 用户跑通**再谈并发；接口 500 的时候加压毫无意义。
3. **写接口必须用测试数据**，并写清清理方式；不压删除类接口除非用户明确要求。
4. **梯度必须从低到高**（5 → 20 → 50），禁止上来直接 200 并发。
5. **发现错误率飙升立即停**，不要"再压一会儿看看"。停完先看服务端日志/CPU，别只看客户端。
6. 只在**用户明确同意的时间窗**内压（避开业务高峰与巡检时段）。

## 五、产物与目录

```
test-artifacts/<项目>-<版本>/07-性能/
├── scenario.json          场景定义（可复跑的资产）
├── locustfile.py          生成的脚本
├── runs/                  每级原始统计
├── summary.json           汇总
└── 压测报告.html
```

## 六、反模式

1. **只报平均响应时间**：平均 200ms 但 P99 5s，等于没测。
2. **一台客户端压到极限还怪服务端**：先看客户端 CPU/网络是否是瓶颈（locust 单进程约几千 RPS 上限，必要时 `--processes`）。
3. **不带登录态压受保护接口**：全 401，错误率 100% 但服务端毫无压力，结论完全错。
4. **压完不给拐点**：只写"最大 50 并发通过"，不写"再往上 QPS 不涨"，业务方拿不到容量结论。
5. **忽略请求间 think time**：把 wait_time 设 0 压出来的是极限吞吐，不等于真实用户体验。

## 七、常见问题速查

| 现象 | 多半是 | 处理 |
|---|---|---|
| 全 401 / 302 | 登录态没带上 | 检查 `login` 配置与 `token_json_path` |
| 错误率 100% 但响应很快 | 接口路径错/网关拦了 | 手动 curl 同一路径确认 |
| QPS 上不去、locust 自身 CPU 满 | 客户端瓶颈 | `--processes 4` 或换机器 |
| 压测中出现大量 ConnectionError | 服务端连接数打满或 TIME_WAIT 耗尽 | 降 spawn_rate，看服务端 `ss -s` / 连接池配置 |
| Windows 下 locust 起不来 | 缺 pywin32 / 端口占用 | `pip install pywin32`，确认 8089 未被占 |

> 深入写法（登录态、参数化、断言、分组标签）见 `references/locust-patterns.md`；
> 判据矩阵与报告模板见 `references/metrics-and-gates.md`。

## 八、本机已装引擎与调用方式

三个引擎都在 PATH 上，直接敲命令即可，无需激活环境：

| 引擎 | 版本 | 入口 | 定位 |
|---|---|---|---|
| **locust**（主） | 2.47.0 | `locust`（Windows 走 `%USERPROFILE%\bin\locust.cmd`，Git Bash 走同名 shim，均转 `python -m locust`） | 复杂业务链路、登录态、参数化、Web UI、本技能三件套（gen/run/report） |
| **k6** | v2.4.0 | `k6` → `~\bin\k6.exe` | JS 脚本、阈值门禁（thresholds）、CI 里跑很轻 |
| **autocannon** | 9.0.0 | `autocannon`（npm 全局） | 30 秒内看原始 QPS 上限，验证"这接口到底能扛多少" |

```bash
# 最快：裸测一个接口的吞吐上限（-c 并发 -d 秒）
autocannon -c 50 -d 30 http://<host>/api/xxx

# k6：带阈值判据，退出码即结论（0=通过 99=阈值失败）
k6 run --vus 20 --duration 60s script.js

# locust：本技能标准流程（场景→梯度→报告）
python ~/.workbuddy/skills/perf-load-test/scripts/run_load.py --dir <工作目录> --stages 5,20,50
```

### 必读：本机有全局代理

环境里存在 `HTTP_PROXY/HTTPS_PROXY=http://127.0.0.1:57091`（`NO_PROXY=127.0.0.1,localhost`）。
压内网或本机地址时，k6 / autocannon 可能仍走代理导致**全部连接失败**——典型症状是 `2xx=0`、
`errors` 计数疯涨、`latency` 全是 0。压之前先显式排除：

```bash
NO_PROXY=127.0.0.1,localhost,<REDACTED_PRIVATE_IP>/16 no_proxy=127.0.0.1,localhost,<REDACTED_PRIVATE_IP>/16 k6 run script.js
```

判断"工具装没装好"只需一条：跑完后 **2xx > 0 且响应时间非 0**。若 2xx=0 先查代理，再查目标是否存活，
最后才怀疑工具。注意 `python -m http.server` 这类单线程样例服务会被自己的连接拒绝干扰（errors 非 0 属正常），
不要拿它当"工具坏了"的依据。
