# 越权测试配方：账号矩阵与真实步骤

## 一、为什么要两个普通账号

越权测试的本质是**对照**：同一个请求，换一个"不该有权限"的人再发一次。
一个账号只能验证"能用"，验证不了"谁能用"。最少配置：

| 账号 | 用途 | 要求 |
|---|---|---|
| userA | 资源所有者（基线） | 普通角色，能创建/查看自己的业务数据 |
| userB | 越权方 | **与 A 同角色**、不同部门/不同人——同角色才能证明"不是角色差异造成的 403" |
| admin | 管理接口基线 | 用于确认管理接口本身是好的 |

> 常见翻车：用 admin 当基线、user 当越权方，结果接口返回 403——
> 这只能说明"有角色校验"，不能说明"没有水平越权"。水平与垂直要分开测。

## 二、资源发现接口（discover）怎么选

脚本需要一个"userA 能列出自己数据"的接口来取真实 ID。挑选标准：

1. 返回列表的 GET 接口（`/xxx/page`、`/xxx/my`、`/xxx/list`）；
2. 响应里 ID 路径明确（`data.list[0].id`）；
3. **列出的必须是 userA 自己的数据**——如果返回全部数据，先记一条"数据范围过大"的疑点；
4. ID 类型对得上（订单详情要订单 ID，别拿用户 ID 去填）。

```json
"resource": {
  "owner": "userA",
  "other": "userB",
  "discover": {"method": "GET", "path": "/api/order/page", "id_path": "data.list[0].id"},
  "owner_markers": ["data.userId"]
}
```

`owner_markers` 选"响应里必然出现、且值等于 userA 本人"的字段：
`data.userId`、`data.createBy`、`data.ownerId` 都行。有它 → 「确认」；没有 → 只能「疑似」。

## 三、真实系统实操步骤（以 18082 数智转型 H5 为例）

1. **拿两个测试账号**（找开发要，或从已存在的用户里挑两个同角色）；
2. 从抓包/H5 页面确定登录接口与 token 字段（该系统为 `/api/auth/h5Login`，token 在
   `data.token`，.userId 在 `data.userId`）；
3. `gen_matrix.py --oas ~/.workbuddy/apifox-oas/sk-oms-merged.json -o targets.json --max 40`
   生成候选（role/menu/admin 类接口会排在最前）；
4. 给 vertical 类填 `"vertical": {"as": "userA"}`；给 idor 类补 resource 配置；
5. `--dry-run` 确认请求形态 → 正式跑 → 看「未覆盖项」→ 补料 → 重跑；
6. `findings.csv` 交给 defect-report-generator 出报告 / zentao-bug-autosubmit 提单。

## 四、环境注意事项

- **NO_PROXY 必须排除内网地址**（本机全局代理 127.0.0.1:57091 会把请求劫走，
  表现为全部 status=-1 或 407）；
- `--rps 5` 别调太大：安全扫描的请求都带"异常参数"，打太快容易触发网关风控把测试 IP 封了；
- 一次扫描结束后把 findings 里"疑似"的人工确认完再提单，避免开发收到一堆假缺陷。

## 五、修复验证（复测）

修复后重跑同一份 targets.json：
- 原命中项应变成：未授权→401；越权→403/404 且不回数据；注入→参数化后无差异；
- 对照组应保持零命中；
- 报告里 compare 上一轮 scan.json（人工或 diff），确认「已修复」数量与开发说法一致。
