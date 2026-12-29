# checks.json 字段全量说明

## 顶层

| 字段 | 必填 | 说明 |
|---|---|---|
| `name` | 是 | 报告标题，建议「模块 + 核对主题」 |
| `base_url` | 是 | 接口根地址，不带结尾 `/` |
| `auth` | 否 | 认证方式，见下；缺省 `{"type":"none"}` |
| `headers` | 否 | 全局请求头，会被单条 `request.headers` 覆盖 |
| `db` | 是 | 数据库连接（不一致检查无从谈起） |
| `request_timeout_s` | 否 | 单次请求超时，默认 20 |
| `reset_between_checks` | 否 | `true` 时每条检查前清空 capture，默认 `false`（后一条可复用前一条的 id） |
| `checks` | 是 | 检查数组 |

## db

| 字段 | 说明 |
|---|---|
| `driver` | `mysql` / `postgres` / `sqlite`（默认 mysql） |
| `host` `port` `database` | 连接信息；sqlite 用 `path` |
| `user` | **只读账号** |
| `password_env` | 密码所在环境变量名，**推荐**；也可写 `password`（仅本地调试） |
| `timeout_s` | 连接与查询超时，默认 5；MySQL 会同时下发 `MAX_EXECUTION_TIME` |

## auth

```json
{"type": "none"}
{"type": "bearer", "token_env": "API_TOKEN", "header": "Authorization", "prefix": "Bearer "}
{"type": "login", "path": "/api/auth/h5Login", "method": "POST",
 "json_file": "C:/tmp/creds.json", "token_path": "data.token",
 "header": "Authorization", "prefix": "Bearer "}
```

- `login` 会先登录，再按 `token_path`（点号路径）从响应体取 token；取不到会直接报错，不会带着空 token 继续跑。
- 账号密码建议放 `json_file`（如 `{"username":"...","password":"..."}`），避免出现在命令行历史里。

## checks[]

| 字段 | 说明 |
|---|---|
| `id` | 唯一编号，建议 `CHK-001` |
| `title` | 一句话说清"什么操作之后、哪张表、应该是什么状态" |
| `module` `priority` | 用于报告分组与缺陷优先级 |
| `request` | 见下 |
| `assert` | 断言数组，全部通过该检查才算通过 |

### request

| 字段 | 说明 |
|---|---|
| `method` `path` | `path` 拼在 `base_url` 后 |
| `json` / `params` / `headers` | 请求体 / 查询串 / 单条请求头，值支持占位符 |
| `capture` | `{"key": "data.id"}` 从响应体按点号路径捕获，供后续断言与后续检查使用 |
| `expect_status` | 默认 `"2xx"`；可写 `200` 或 `[200, 201]` |

### assert[] 每种类型的完整写法

```json
{"type": "row_exists", "sql": "SELECT id FROM t WHERE a=:a", "params": {"a": "1"}}

{"type": "row_absent", "sql": "SELECT id FROM t WHERE a=:a", "params": {"a": "1"}}

{"type": "field_equals", "sql": "SELECT amount FROM t WHERE id=:id",
 "params": {"id": "${capture.orderId}"}, "column": "amount", "expect": "${resp.data.amount}"}

{"type": "field_not_null", "sql": "SELECT user_id FROM t WHERE id=:id",
 "params": {"id": "${capture.orderId}"}, "column": "user_id"}

{"type": "count_match", "sql": "SELECT COUNT(*) FROM t WHERE status='UNPAID'",
 "response_path": "data.total"}

{"type": "count_op", "sql": "SELECT COUNT(*) FROM t WHERE order_id=:id",
 "params": {"id": "${capture.orderId}"}, "op": ">=", "value": 1}
```

- `label` 可选，报告里显示的名字；不写就用类型名。
- `expect` 的取值：字面量（`"CANCELED"`、`100`）或占位符（`"${resp.data.amount}"`）。
- `count_match` 的 `response_path` 是相对响应体的点号路径（`data.total`、`data.list.0.id`）。

## 占位符

| 写法 | 含义 |
|---|---|
| `${resp.data.id}` | 本次接口响应体里的值 |
| `${capture.orderId}` | `request.capture` 捕获的值 |
| `${env.DB_PASSWORD}` | 环境变量 |

整串就是一个占位符时保留类型（数字仍是数字）；混在文本里则转字符串。

## 一个好的检查长什么样

1. **一条检查只验证一笔业务**，别把"下单 + 支付 + 退款"塞进一条；
2. SQL **一定带唯一键**（主键/UUID），不要 `WHERE status='UNPAID'` 然后取第一行；
3. 至少一条 `field_equals` 指向**业务关键值**（金额、状态、数量、归属人），只断言"行存在"价值有限；
4. 涉及列表页，加一条 `count_match` 核对 `total`——分页总数造假是非常常见且隐蔽的缺陷。
