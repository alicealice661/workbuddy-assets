---
name: regression-suite
description: 回归与冒烟编排——把已有用例挑成「发版必跑」的集合，一键执行、与基线对比，自动标出新失败/已修复/仍失败，产出可进 CI 的报告与 junit。用户说「跑个回归」「冒烟一下」「发版前跑哪些」「这版有没有改坏」「和上次比怎么样」时使用。
version: 1.0.0
updated: 2026-11-16
---

# 回归与冒烟编排

> **测试链位置（执行侧收口环）**：`testcase-generator` 出用例、`api-*` 出脚本、`playwright/adb` 出执行，
> 本技能回答最后一个问题——**这版到底改坏了没有，跟上一版比呢**。
> 上游：任意用例表 / pytest 工程 / 已有 suite；下游：`defect-report-generator`、`zentao-bug-autosubmit`。

## 一、两种集，别混

| | 冒烟集（smoke） | 回归集（regression） |
|---|---|---|
| 何时跑 | 每次部署 / 每次提测 | 发版前、大改后 |
| 规模 | 10~30 条，P0 为主 | 全量或按模块 |
| 时长要求 | **≤10 分钟**，否则没人跑 | 可到 1~2 小时 |
| 判据 | 有一条失败就拦 | 新失败必须为 0 |

判断标准很简单：**冒烟集跑不完，等于没有冒烟**。宁可只留 15 条核心链路，也不要 200 条跑一小时。

## 二、红线

1. **基线只能人工提升**。`--promote` 是把本轮结果写成新基线，等于"把当前状态当成正确"。
   自动 promote 会让"一直失败"变成"一直通过"，回归就废了。默认行为已改成：**没有基线时才自动建立第一版**。
2. **写接口要放在专用测试数据上**。回归集经常含创建/删除，跑之前确认不是共享环境的关键数据。
3. **待人工不算通过**。用例表来的条目缺请求体，会被标成"待人工"，不参与通过率，避免虚高。
4. **失败先看是不是环境问题**。连续多条同时失败，先查服务是否存活，不要急着提单。

## 三、四步流程

### ① 挑集

```bash
# 从用例表挑 P0 冒烟集（最多 20 条）
python ~/.workbuddy/skills/regression-suite/scripts/select_cases.py \
  --xlsx 用例.xlsx --priority P0 --limit 20 --name "发版冒烟" \
  --base-url http://<REDACTED_PRIVATE_IP>:18082 --out suite.smoke.json

# 或从 pytest 工程把 test 函数全收进来
python ~/.workbuddy/skills/regression-suite/scripts/select_cases.py \
  --from-pytest tests/ --name "接口回归" --out suite.api.json
```

用例表来的条目只有步骤描述，`adapter` 是 `manual`；要让它自动跑，在 `suite.json` 里补 `request` 并把 `adapter` 改成 `http`。

### ② 执行

```bash
python ~/.workbuddy/skills/regression-suite/scripts/run_suite.py \
  --suite suite.smoke.json --out runs/20261116-2230
```

- 首次执行会自动把结果存为 `baselines/发版冒烟.json`；
- 之后再跑，自动对比出**新失败 / 已修复 / 仍失败**；
- 退出码 `0` 通过 / `1` 有失败 / `2` 套件或环境错误，可直接接 CI 门禁。

常用开关：

| 开关 | 用途 |
|---|---|
| `--only-new-failures` | 历史失败不拦，只拦新引入的（老项目接入期用） |
| `--min-pass-rate 0.95` | 通过率低于阈值即失败 |
| `--promote` | 人工确认后把本轮存为新基线（**升级/已知问题修复后用**） |

### ③ 出报告

```bash
python ~/.workbuddy/skills/regression-suite/scripts/make_report.py \
  --run runs/20261116-2230/run.json --out 回归报告.html
```

报告：结论横幅、通过率、基线 diff（新失败/已修复/仍失败分色）、按模块分组的用例表、失败断言明细、最慢 5 条。
同目录还有 `junit.xml`，可直接给 CI 或 `zentao-bug-autosubmit`。

### ④ 处置

- **新失败** → 立刻定位，必要时回滚，别急着提缺陷单（先确认是代码问题还是用例过时）；
- **仍失败** → 历史欠账，进缺陷池排期，不影响本次放行判断；
- **已修复** → 提醒开发删掉相关豁免；
- **用例过时** → 改套件而不是改断言迁就现状。

## 四、suite.json 长什么样

```json
{
  "name": "发版冒烟",
  "base_url": "http://<REDACTED_PRIVATE_IP>:18082",
  "auth": {"type": "login", "path": "/api/auth/h5Login", "json_file": "C:/tmp/h5/creds.json",
           "token_path": "data.token"},
  "cases": [
    {
      "id": "SMK-001", "title": "首页可访问", "module": "框架", "priority": "P0",
      "adapter": "http",
      "request": {"method": "GET", "path": "/api/system/menu/list", "expect_status": "2xx",
                  "max_ms": 1500,
                  "assert": [{"path": "code", "kind": "equals", "value": 0},
                             {"path": "data", "kind": "not_null"}]}
    },
    {"id": "SMK-002", "title": "登录接口冒烟", "priority": "P0", "adapter": "pytest",
     "nodeid": "tests/test_login.py", "func": "test_login_ok"},
    {"id": "SMK-003", "title": "食堂下单流程（人工）", "priority": "P1", "adapter": "manual"}
  ]
}
```

完整字段见 `references/suite-format.md`，模板见 `templates/suite.example.json`。

## 五、断言能力（http 适配器）

| 能力 | 写法 |
|---|---|
| 状态码 | `"expect_status": "2xx"` / `200` / `[200,201]` |
| 耗时上限 | `"max_ms": 1500` |
| 字段等值 | `{"path": "data.status", "kind": "equals", "value": "UNPAID"}` |
| 字段存在 | `{"path": "data.id", "kind": "exists"}` |
| 字段非空 | `{"path": "data.list", "kind": "not_null"}` |
| 列表包含 | `{"path": "data.roles", "kind": "contains", "value": "admin"}` |

需要"写后查库"的深度断言，交给 `data-consistency-check`，两套结果可以并进同一份缺陷清单。

## 六、常见坑

| 现象 | 多半是 | 处理 |
|---|---|---|
| 首次跑全是失败 | 服务没起 / base_url 错 / 账号不对 | 先手动 curl 一条确认环境 |
| 每次都"新失败"但代码没动 | 用例依赖了时间、随机数、存量数据 | 让用例自带数据或换成幂等断言 |
| 通过率虚高 | 一堆 `manual` 被算进去 | 看 `executed` 而不是 `cases` |
| 基线越来越松 | 有人习惯性 `--promote` | 基线变更要走评审，报告里记录 promote 时间 |
| pytest 条目全 ERR | 依赖没装到当前解释器 | 用 `python -m pytest` 同一个解释器装齐依赖 |

## 七、和其它技能怎么串

```
testcase-generator ─┐
api-testcase-generator ─┼→ select_cases.py → suite.json → run_suite.py → run.json/junit.xml
playwright / adb 脚本 ─┘                                      │
                                                              ├→ make_report.py（回归报告.html）
                                                              ├→ data-consistency-check（深度核对）
                                                              └→ zentao-bug-autosubmit --from junit.xml
```

节奏建议与 CI 写法见 `references/cadence-and-ci.md`。
