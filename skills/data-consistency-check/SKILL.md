---
name: data-consistency-check
description: 数据一致性核对——接口写入后直接查库读回，字段级比对接口返回与数据库实际记录，抓「页面显示对、库里是错的」类缺陷。用户说「核对数据」「接口写完库里有吗」「落库对不对」「数据不一致」「页面对但库里不对」时使用。
version: 1.0.0
updated: 2026-11-16
---

# 数据一致性核对

> **测试链位置（接口子链的收口环）**：`api-testcase-generator` 出的用例只断言 HTTP 响应，
> 本技能补上"响应之外"的那一半——**库里的数据到底对不对**。
> 上游：接口用例 / 接口索引；下游：`defect-report-generator`（不一致直接进缺陷清单）。

## 一、为什么需要它

接口断言 `code=0` + `data.amount=100` 只能证明**返回体**说得通。真实事故长这样：

| 症状 | 只测接口的结论 | 查库后的真相 |
|---|---|---|
| 页面订单金额 100 | 通过 | 库里存了 10000（分/元单位错） |
| 列表显示 3 条 | 通过 | 库里 5 条，其中 2 条被软删标记漏了 |
| 提交成功提示 | 通过 | 事务回滚了，实际没落库 |
| 员工离职状态已变 | 通过 | 关联表 `account` 仍是启用 |

所以判据是：**同一笔业务，接口说的和库里存的一致**。

## 二、红线

1. **必须用只读账号**（仅 `SELECT` 权限）。脚本自带 SQL 守卫只放行单条 `SELECT/WITH`，
   但账号权限才是最后一道闸——不要用业务账号、更不要用 root 跑。
2. **只查不写**。脚本里不存在任何 DML 执行路径；需要构造数据请走接口或测试数据脚本，不要直接 `INSERT` 业务库。
3. **生产库默认不连**。要连必须书面授权 + 只读账号 + 精确到单表的查询条件（带主键/时间范围），禁止全表扫描。
4. **报告脱敏**。`password/token/phone/id_card` 等列自动打码，样本行也只展示脱敏后的值。

## 三、四步流程

### ① 定检查点：先问"这笔操作应该改哪张表哪几列"

从接口语义落到表结构，产出 `checks.json`。最小可用的一条检查 = 一次请求 + 一到三条断言。

```json
{
  "id": "CHK-001",
  "title": "创建订单后 t_order 落库且状态为待支付",
  "request": {
    "method": "POST",
    "path": "/api/order/create",
    "json": {"skuId": "S001", "qty": 2},
    "capture": {"orderId": "data.id"}
  },
  "assert": [
    {"type": "row_exists", "sql": "SELECT id,amount,status FROM t_order WHERE id=:orderId",
     "params": {"orderId": "${capture.orderId}"}},
    {"type": "field_equals", "sql": "SELECT status FROM t_order WHERE id=:orderId",
     "params": {"orderId": "${capture.orderId}"}, "column": "status", "expect": "UNPAID"},
    {"type": "field_equals", "sql": "SELECT amount FROM t_order WHERE id=:orderId",
     "params": {"orderId": "${capture.orderId}"}, "column": "amount", "expect": "${resp.data.amount}"}
  ]
}
```

模板见 `templates/checks.example.json`，字段全量说明见 `references/spec-format.md`。

### ② 先 dry-run，再连库

```bash
python ~/.workbuddy/skills/data-consistency-check/scripts/run_checks.py \
  --spec checks.json --out runs/20261116 --dry-run
```

dry-run 不连库不发请求，只校验 spec 结构与**每条 SQL 是否只读**。写语句、多语句、`for update` 会在这里被拦下。

### ③ 执行并看结论

```bash
python ~/.workbuddy/skills/data-consistency-check/scripts/run_checks.py \
  --spec checks.json --out runs/20261116
```

退出码：`0` 全一致 / `1` 有不一致 / `2` 配置或环境错误。控制台直接打印 `期望=… 实际=…`，
可以直接粘进缺陷单。

### ④ 出报告

```bash
python ~/.workbuddy/skills/data-consistency-check/scripts/make_report.py \
  --result runs/20261116/results.json --out 一致性报告.html
```

报告给结论横幅、通过率、逐条断言对照表；不一致的行整行标红，附样本行（脱敏）与失败 SQL。

## 四、断言类型

| 类型 | 用途 | 关键字段 |
|---|---|---|
| `row_exists` | 该业务数据确实存在（用主键/唯一键查） | `sql` `params` |
| `row_absent` | 应删除/应回滚的数据确实不在了 | `sql` `params` |
| `field_equals` | 单字段值相等，最常用 | `column` `expect`（可 `"${resp.x}"`） |
| `field_not_null` | 关键字段不允许空（避免"通知发了但收件人是空"） | `column` |
| `count_match` | 库内行数 == 接口返回的总数（分页 total 造假神器） | `response_path` |
| `count_op` | 库内计数满足比较（`>= 1`、`== 0`） | `op` `value` |

值占位符：`${resp.data.id}` 取本次响应 · `${capture.xxx}` 取上一步捕获 · `${env.NAME}` 取环境变量。
整个字符串就是一个占位符时保留原始类型（数字不会变字符串），这点直接影响 `field_equals` 的数值比较。

## 五、常见坑

| 现象 | 多半是 | 处理 |
|---|---|---|
| 断言全过但明显不对 | SQL 条件太松（没带主键，查到了别人的行） | 每条 SQL 必须带唯一键或时间窗 |
| `field_equals` 永远失败 | 类型差异（`"100"` vs `100`）或单位不同（分/元） | 已做数值容差比较；单位问题属于真缺陷，别改断言迁就 |
| 查不到行但在页面上看得到 | 读写分离从库延迟 | 加 `--retry` 思路：把该检查重复 2 次、间隔 500ms 再判 |
| 连库超时 | 查询没走索引 / 全表扫描 | 补索引条件；禁止无条件 `SELECT *` 大表 |
| 账号报权限不足 | 只读账号确实无该表权限 | 找 DBA 开该表 SELECT，不要换高权账号 |

## 六、与相邻技能的分工

- `api-testcase-generator`：管"接口契约与响应"，不碰库。
- **本技能**：管"数据落库与跨表一致"，必须有库连接。
- `perf-load-test`：管"扛不扛得住"，不做数据正确性。
- `defect-report-generator`：把本技能 `results.json` 里的失败项转成缺陷清单 CSV。
- 只在能拿到库连接时用；拿不到库就别硬造，退回接口断言 + 让开发提供只读账号。
