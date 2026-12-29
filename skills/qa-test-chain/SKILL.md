---
name: qa-test-chain
description: 测试全流程总控：把「需求审计 → 用例设计 → 用例评审 → 执行（Web/H5 或设备端/接口）→ 缺陷与报告 → 用例回填」串成一条链，按用户所处环节路由到对应技能，并统一产物目录与缺陷清单列。用户说「测一下这个系统」「按需求出用例」「走完整测试流程」「这次测试怎么安排」时使用。
version: 1.0.0
updated: 2026-11-16
agent_created: true
---

# 测试技能链总控（QA Test Chain）

一条链、六个环、七个目录。**别再每次从零想"该先干什么"**：先判断用户在第几环，再按下表调对应技能。

## 一、链的形状

```
① 需求审计 ──② 用例设计 ──③ 用例评审 ──④ 执行 ──⑤ 缺陷/报告 ──⑥ 回填
requirement   testcase      testcase       ┌ Web/H5  : playwright-cli
-auditor      -generator    -review        ├ 设备端  : android-adb-test-monitor（+ device-* 家族）
                                            └ 接口    : api-index-sync → api-testcase-generator → api-script-gen
                                                          └ 接口安全: api-security-scan（越权/注入/未授权）
                                                                         │
                                                    ⑤ defect-report-generator（HTML）
                                                       zentao-bug-autosubmit（→ 禅道）
                                                    ⑥ 用例表回填（xlsx-writeback / testcase-generator）
```

| 环 | 技能 | 什么时候进这一环 | 产出 | 出口条件（Gate） |
|---|---|---|---|---|
| ① | `requirement-auditor` | 有 PRD/用户故事/技术方案，且还没开始测 | `需求缺陷审计报告.md` | 无「阻断」级未澄清项 |
| ② | `testcase-generator` | 需求能测了，但还没有用例 | `test-cases.xlsx` / `.json`（测试点 + 用例） | 每条用例都有编号、前置、步骤、可判定预期 |
| ③ | `testcase-review` | 已有用例，要确认没漏 | 覆盖率表 + 缺失清单 | 核心模块覆盖率 ≥ 80%，P0 全覆盖 |
| ④ | 执行侧三选一，见第二节 | 用例就绪（**或用户直接要求"测一遍"**） | 截图/录屏/日志/接口响应 | 每条 P0 有结果，失败项有证据 |
| ⑤ | `defect-report-generator` / `zentao-bug-autosubmit` | 有缺陷清单了 | `缺陷报告.html` / 禅道 Bug 单 | 报告与单据条数、状态对得上 |
| ⑥ | `testcase-generator` 或 `android-adb-test-monitor` 的 xlsx 回填 | 缺陷已定级 | 更新后的用例表（实际结果/备注列） | 只增不改、编号续接、`未覆盖` 如实标 |

> **允许跳环，但要说明**：用户只说"帮我测一下这个系统"时，直接从 ④ 进，**测完必须倒推 ②⑥**（把实测页面/链路沉淀成用例，否则下一轮又从零开始）。跳环时在结论里写一句"本轮未走 ①②③，用例为测试后补录"。

## 二、④ 执行：三条执行链怎么选

| 被测对象 | 走哪个技能 | 典型触发 |
|---|---|---|
| Web / H5 / 管理后台 | `playwright-cli` | "测这个网址""遍历页面""按钮点一遍" |
| Android 终端（RK3568 一体机、PDA、秤、取盘机） | `android-adb-test-monitor`；要出方案/验收规范/端到端驱动时叠加 `device-auto-test-plan-authoring`、`device-acceptance-spec-scan`、`device-e2e-flow-driver` | "adb 连设备测""这台机器功能验收" |
| 后端接口 | `api-index-sync-apifoxmcp` → `api-testcase-generator` → `api-script-gen-with-apifoxmcp` | "按 Swagger 生接口用例""接口自动化" |
| 数据一致性（接口写 → 查库比对） | `data-consistency-check`（接口写后 SELECT 读回，字段级比对，只读守卫） | "核对数据""落库对不对""页面对但库里不对" |
| 性能 / 容量（接口为主） | `perf-load-test`（locust 梯度加压） | "压测""压力测试""并发多少能扛""容量评估""接口 QPS 上限" |
| 回归 / 冒烟（发版必跑） | `regression-suite`（挑集 → 执行 → 基线 diff → 报告/junit） | "跑个回归""冒烟一下""这版有没有改坏""和上次比怎么样" |
| 接口安全（越权/注入） | `api-security-scan`（挑靶 → 双账号对照扫描 → 证据报告/缺陷 CSV） | "测越权""扫一遍接口安全""有没有注入""未授权访问""IDOR" |

三条链**共用同一套产物目录与缺陷列**（见第三、四节），所以一条需求可以同时走 Web 与设备两条链，缺陷汇总到同一份 CSV。

## 三、产物目录（一次测试一个目录，别散落在桌面）

```
test-artifacts/<项目>-<版本>/
├── 00-需求/        原始 PRD、原型截图、接口文档
├── 01-审计/        需求缺陷审计报告.md
├── 02-用例/        test-cases.xlsx / test-cases.json
├── 03-执行/        逐页结果.json、点击矩阵、pytest 报告、junit.xml
├── 04-证据/        截图 shots/、录屏 mp4、logcat/dmesg、接口原始响应
├── 05-缺陷/        缺陷清单.csv、缺陷报告.html
└── 06-报告/        测试报告.md / .html（版本化：v1、v2…）
```

规矩：**证据只增不删**；文件名带判定（`01_首页_判正常.png` 而不是 `01.png`）；每轮结束写一行 `MANIFEST.md`（本轮覆盖了什么、哪些未覆盖）。

**外部已指定产出目录时**：以它作为本轮根目录，**其下仍建 `02-用例 / 03-执行 / 04-证据 / 05-缺陷 / 06-报告`**，交付件沿用 `NN-名称`。不许把产物平铺在根下，也不许另起 `01_测试报告`、`05_用例表` 这种与 00~06 编号打架的名字。

## 四、缺陷清单 CSV 标准列（一份 CSV，两个消费者）

`defect-report-generator`（出 HTML 报告）与 `zentao-bug-autosubmit`（提禅道）**吃同一份文件**，别写两遍：

| 列名 | 必填 | 说明 |
|---|---|---|
| 编号 | ✔ | 稳定不重复（`BUG-001`）；截图文件名含此编号可自动挂附件 |
| 标题 | ✔ | 一句话说清"哪里不对"，不写"疑似/可能" |
| 严重程度 | ✔ | 阻断 / 严重 / 一般 / 细节（禅道侧映射为 1/2/3/4） |
| 状态 | ✔ | 待确认 / 修复中 / 已修复 / 已验收 / 已拒绝（报告据此分桶） |
| 端类型 | ○ | PC / APK / IGW / 攻防（禅道标题前缀用） |
| 设备名 | ○ | 如"晨检仪""出入库秤"（与端类型匹配，别重复拼两遍） |
| 模块 | ○ | 报告按模块统计；标题里写了 `【模块】` 也可自动识别 |
| 负责人 | ○ | 处理人 |
| 重现步骤 | ✔ | 编号步骤 + 具体数据，能照着重放 |
| 实际结果 / 预期结果 | ○ | 报告不强制，提单必须有 |
| 解决方案建议 | ○ | 提单用 |
| 发现版本 / 发现日期 / 逾期 | ○ | 版本化复测与逾期统计 |

> 两份脚本都按**关键词模糊匹配**表头，多余列不影响；但列名要含关键词（如"标题/状态/负责人/模块/逾期"）。

## 五、每次开工的开场三问（省掉来回）

1. **测什么**：Web/H5、设备端、接口，还是整条业务流？
2. **有没有输入**：PRD / 已有用例 / 上一轮报告？有上一轮报告就先读它的"遗留未验证项"，直接转成本轮目标。
3. **能不能动数据**：能不能提交表单/审批/删除？不能的话，破坏性操作只验"入口可达 + 提示正确"，其余标 `未覆盖`。

有账号就先登进去，**以实测为准**：菜单树、接口、页面清单都从系统里捞，不靠文档猜。

## 六、链外的两个常驻角色

- `knowledge-base-manager`：需求/接口/缺陷结构化作入库；第二轮开始，先查库再问人。
- `zentao-cli`：不提单，只做查询与状态流转（"这批 bug 现在什么进度"）。

## 七、反面清单（踩过的坑，别重复）

1. **只点不判**：点完 213 个按钮却不写"预期应该是什么"，等于没测。每个动作要有判据。
2. **把截图当证据链**：一张图证明"点了"，证不了"业务值对不对"。界面证据 + 落盘数据（接口/DB/prefs）双源才算闭环。
3. **拿报告当用例**：报告是结果，用例是可复跑的资产；没沉淀用例，下一轮还得重跑一遍人工。
4. **缺陷只写现象不写判据**：`orderDetail 白屏` 是现象，`带 id 能打开、不带 id 应提示"缺少参数"却白屏` 才是可复现的缺陷。
5. **覆盖率看数字不看风险**：80% 覆盖但漏了支付/权限，等于没测；先保 P0 主流程。
6. **不问就动手改数据**：删除/审批/交卷这类操作先问，得到明确同意再点。

## 八、一句话起手

> "按链走一遍：①有没有需求要审 → ②出用例 → ③评审缺口 → ④执行（选链）→ ⑤缺陷汇总成 CSV 出报告/提单 → ⑥回填用例表。"

不确定从哪进，就先做 ④ 的**只读扫描**（打开系统、列出页面/菜单/接口），扫描结果自然告诉你该补 ① 还是 ②。

## 九、本机环境（2026-11-16 已配好，直接用）

| 依赖 | 状态 | 说明 |
|---|---|---|
| Apifox MCP `Apifox接口文档` | ✅ `--oas` 模式 | 指向 `~/.workbuddy/apifox-oas/sk-oms-merged.json`（三坤数智 8 服务合并，1670 操作）。**无需令牌**；接口更新后先 `python ~/.workbuddy/apifox-oas/refresh_oas.py` |
| python 依赖 | ✅ 已装进 `python`（3.13.12） | pymupdf / pdfplumber / pyyaml / jinja2 / openpyxl / pytest / pytest-html / requests / python-docx / pymysql（psycopg2 未装，需要 PG 时再补） |
| playwright 浏览器 | ✅ 默认通道可用 | chromium-1254 已装（走 npmmirror 镜像）；`open` 不再需要 `--browser=msedge`，若换机再遇到 "Browser not installed" 仍可退回 msedge |
| adb | ✅ 37.0.0 | `D:\adb\platform-tools\adb.exe` |
| 压测引擎 | ✅ locust 2.47.0 / k6 v2.4.0 / autocannon 9.0.0 | 均在 PATH：`locust`（shim→`python -m locust`）、`k6.exe`、`autocannon`，装在 `%USERPROFILE%\bin`；配套技能 `perf-load-test`。压内网前记得 `NO_PROXY` 排除系统代理 |
| 安全扫描 | ✅ `api-security-scan` v1.0 | 仅依赖 requests；靶场验证 7 类漏洞全命中、对照零误报。**与压测不要同时跑**（注入探测的 5xx 会污染压测错误率门禁） |
| 环境自检 | — | `python ~/.workbuddy/apifox-oas/check_env.py`（`--fix` 可在 WorkBuddy 升级后自动修 mcp.json 的 node 路径） |

**跑脚本统一用 `python`**（本机 PATH 里就是 3.13.12 那个，依赖已齐）；不要再写死 `python3` 或绝对路径解释器。
