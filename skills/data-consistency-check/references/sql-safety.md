# SQL 安全与准确使用约定

## 一、三道闸，缺一不可

1. **账号权限**：只读账号，仅授予需要的表的 `SELECT`。这是硬约束，脚本无法替代。
2. **脚本守卫**：`dbc.assert_select_only()` 拒绝非只读语句——只允许以 `select` / `with` 开头的单条语句，
   命中 `insert|update|delete|drop|truncate|alter|create|grant|replace|merge|call|load_file|outfile|dumpfile|for update|lock in share mode|sleep|pg_sleep` 直接抛错。
   注释会被剥掉再判断，防止 `/*x*/delete` 绕过；分号多语句一律拒绝。
3. **查询超时**：连接/读超时默认 5s，MySQL 额外下发 `MAX_EXECUTION_TIME`。慢查询会失败而不是拖住业务库。

## 二、只读账号怎么申请

给 DBA 的申请内容照抄即可：

```
用途：QA 数据一致性核对（接口写后查库比对）
账号：readonly_qa
权限：仅 SELECT，限定库/表清单：<库名>.<表1>, <表2> ...
限制：禁止 INSERT/UPDATE/DELETE/DDL；建议限制来源 IP 为测试机
```

验收：用该账号执行一次 `SELECT 1` 成功、执行 `UPDATE` 报权限错误，两个都要验。

## 三、SQL 怎么写才不出错

| 反模式 | 为什么危险 | 正确写法 |
|---|---|---|
| `SELECT * FROM t_order` | 全表扫描，大表直接拖库 | 带主键/时间窗：`WHERE id=:id` |
| `WHERE status='UNPAID' LIMIT 1` | 查到别人的行，断言随机真假 | 用本次响应捕获的 id |
| `SELECT ... FOR UPDATE` | 加锁，阻塞业务写入 | 守卫已禁止；读一致性用普通 SELECT |
| 拼字符串传参 | 注入风险 + 类型错误 | 一律 `params` 绑定 |
| 拿 `create_time` 当唯一条件 | 秒级并发会撞车 | 用返回的 id / 业务单号 |

## 四、报告里的脱敏

`mask_row()` 命中列名包含 `password/passwd/pwd/token/secret/id_card/idcard/phone/mobile/salt/private_key`
时保留首尾各 2 位其余打码。样本行会展示但已脱敏。

注意：脱敏只作用于**报告**，SQL 执行本身不脱敏——不要为了让报告好看而在 SQL 里 `substr(password,1,2)`，
那样比对的是截断值，会漏掉"密码明文落库"这种真缺陷。

## 五、读写分离延迟怎么办

从库延迟会导致"接口写成功、从库查不到"。处理顺序：

1. 先确认连的是主库还是从库（`SELECT @@read_only`，MySQL）；
2. 一致性核对**必须连主库**，从库一致性属于另一类问题；
3. 只有确实只能连从库时，才把该检查重复执行（间隔 ≥500ms）并接受偶发失败。

## 六、典型的"假失败"

| 现象 | 判断 | 处理 |
|---|---|---|
| 期望 `100`、实际 `100.00` | 数值比较已做容差，不会失败 | — |
| 期望 `UNPAID`、实际 `unpaid` | 大小写差异 | 属真缺陷（状态值不规范），不要降低断言 |
| 金额差 100 倍 | 分/元单位错 | 真缺陷，最值得报的一类 |
| 时间字段差 8 小时 | 时区/存储类型 | 真缺陷或环境约定，确认后记录 |
| 查不到行但页面有数据 | 缓存/ES/从库 | 逐层排查，别直接改断言 |
