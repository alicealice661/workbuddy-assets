# suite.json 字段说明

## 顶层

| 字段 | 必填 | 说明 |
|---|---|---|
| `name` | 是 | 套件名，同时决定基线文件名 `baselines/<name>.json` |
| `base_url` | http 用例必填 | 接口根地址 |
| `headers` | 否 | 全局请求头 |
| `auth` | 否 | `none` / `bearer` / `login`，与 data-consistency-check 一致 |
| `cases` | 是 | 用例数组 |

## cases[]

| 字段 | 说明 |
|---|---|
| `id` | 唯一编号，基线按 id 对比，**不要随意改 id** |
| `title` | 报告展示名 |
| `module` | 报告分组维度 |
| `priority` | `P0`~`P3`，`select_cases.py` 按它筛 |
| `adapter` | `http`（默认）/ `pytest` / `manual` |

### adapter = http

```json
{
  "adapter": "http",
  "request": {
    "method": "POST",
    "path": "/api/xxx/create",
    "json": {"a": 1},
    "params": {"pageNo": 1},
    "headers": {"X-Tenant": "t1"},
    "expect_status": "2xx",
    "max_ms": 1500,
    "timeout_s": 10,
    "assert": [
      {"label": "业务码", "path": "code", "kind": "equals", "value": 0},
      {"path": "data.id", "kind": "exists"},
      {"path": "data.list", "kind": "not_null"},
      {"path": "data.roles", "kind": "contains", "value": "admin"}
    ]
  }
}
```

- `path` 是**相对** base_url 的路径；`expect_status` 支持 `"2xx"` / 数字 / 数组。
- `assert.path` 用点号路径，支持数组下标（`data.list.0.name`）。
- `kind`：`equals`（默认，数值有容差）/ `exists` / `not_null` / `contains`。
- 不加任何 `assert` 时，只判状态码与 `max_ms`。

### adapter = pytest

```json
{"adapter": "pytest", "nodeid": "tests/test_login.py", "func": "test_login_ok"}
```

- 执行器会把这些用例合并成**一次** `python -m pytest` 调用，用 junit xml 回填每条结果，不会一条一起进程。
- `nodeid` 也可以是 `tests/test_x.py::test_a` 形式；此时 `func` 可省。
- 依赖必须装在**当前 python** 下（执行器用的是 `sys.executable`）。

### adapter = manual

```json
{"adapter": "manual", "title": "食堂下单（人工）"}
```

- 结果里状态是 `manual`，**不计入通过率**，报告单独计数。
- 用例表经 `select_cases.py` 导入时默认就是这类，需人工补 `request` 才升级为 http。

## 基线

- 位置：`<suite 所在目录>/baselines/<套件名>.json`
- 内容：`{"suite": "...", "saved_at": "...", "statuses": {"SMK-001": "pass"}}`
- 语义：`statuses` 只存最后一次**被确认**的状态；对比时

| 基线 | 本轮 | 归类 |
|---|---|---|
| pass | fail/error | **新失败**（本次引入，优先处理） |
| fail/error | pass | 已修复 |
| fail/error | fail/error | 仍失败（历史遗留） |
| 无 | 任意 | 新增用例，不参与新失败统计 |
| 有 | 无 | 用例被移除，报告里计数提示 |

## 命名与版本

- 一个业务域一个套件：`发版冒烟`、`接口回归-账号`、`接口回归-食堂`。
- 套件跟代码一起进 Git，改动要有记录——套件是资产，不是临时文件。
