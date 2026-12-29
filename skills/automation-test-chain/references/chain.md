# automation-test-chain · 链路明细参考

SKILL.md 只保留路由与裁剪规则；本文件存放各链完整明细，需要时加载。

## 1. 接口与 Web 链 · 环节依赖图

```
requirement-auditor ──┐
                      ├─→ testcase-generator / api-testcase-generator
Swagger/OpenAPI ──────┘         │
                                ↓
              api-index-sync-apifoxmcp（刷新 Apifox 索引缓存）
                                ↓
              api-script-gen-with-apifoxmcp（接口串联脚本，api-auto-test 框架）
                                ↓
   ┌────────────┬──────────────┼───────────────┐
   ↓            ↓              ↓               ↓
api-security-  perf-load-   data-consistency  regression-suite
scan(可选)     test(可选)    -check(可选)      (有用例集时)
   └────────────┴──────────────┴───────────────┘
                                ↓ 缺陷清单（统一 CSV 列）
                  defect-report-generator（HTML 报告）
                                ↓ 用户确认
                  zentao-bug-autosubmit（禅道提单）
```

## 2. 缺陷清单统一列（CSV 表头）

```
编号,标题,前置条件,重现步骤,实际结果,期望结果,严重级别,模块,附件路径,来源环节
```

- `重现步骤` 内多步用 `1) 2) 3)` 编号写在同一单元格，zenTao 提单脚本会自动切「步骤/结果/期望」。
- `来源环节` 取值：审计 / 用例 / 脚本 / 安全 / 压测 / 一致性 / 回归 / 设备。
- 各环节技能输出的原生格式（如安全扫描自带 CSV、回归自带 junit）在汇总时**转换**到上表，不要求专项技能改输出。

## 3. 环节级汇报模板

每个环节结束输出：

```
【环节 N：<名称>】状态：完成/跳过(原因)
技能：<skill 名>
产物：<相对路径列表>
结论：<2-3 句关键发现/数字>
下一步：<下一环节名，或"等待确认">
```

## 4. 设备端链 · 完整顺序与条件

| # | 环节 | 技能 | 条件 |
|---|---|---|---|
| 1 | 研究计划/测试方案 | device-auto-test-plan-authoring | 新设备首次做自动化 |
| 2 | 验收规范 + AI 扫描 | device-acceptance-spec-scan | 已有过程档案或首次验收 |
| 3 | 接口层自动化骨架 | device-api-layer-autotest-scaffold | 已逆向出接口签名（配合 apk-network-pentest-recon / springboot-jar-config-reverse 的产物） |
| 4 | 自绘 UI 控件定位 | selfdrawn-ui-template-locate | uiautomator dump 无效的自绘界面 |
| 5 | 多路监测与取证 | android-adb-test-monitor | adb 可接入（5555 被拒时改走 network-only-device-recon） |
| 6 | 端到端流程驱动 | device-e2e-flow-driver | 多步业务流程（晨检/留样/取盘等） |
| 7 | 组件入口判定 | android-component-entry-verify | 需要核实入口/死代码/配置项可配性 |
| 8 | 交付包改造 | device-pack-ai-handoff | 测试工程要交给同事或 AI 接手 |

- 设备端缺陷同样汇入第 2 节统一清单；报告与提单复用 defect-report-generator / zentao-bug-autosubmit（提单标题前缀走 PC/APK/IGW 分档）。
- 无 adb 的嵌入式设备（IPC/门禁）：入口改 network-only-device-recon，产出并链后直接进报告环节。

## 5. 常见裁剪场景速查

| 用户说 | 实际执行 |
|---|---|
| 「进行自动化测试」+ PRD + Swagger | 1→2→3，第 4/5 环节问询后默认停 |
| 「进行自动化测试并扫一遍安全」 | 1→2→3→4，含缺陷清单 |
| 「发版前跑个自动化回归」 | 只跑 7→8（用例集已存在时） |
| 「自动化测完提到禅道」 | 全链 + 9（提单前二次确认） |
| 「给 XX 设备做自动化」 | 设备端链 1 起步 |
| 「继续上次的自动化」 | 查 `auto_test_*` 目录定位中断环节，续跑 |

## 5. 站点侦察链（无文档场景：只给 URL + 账号）

进接口与 Web 链之前先做侦察，产出《侦察记录》（落 03_脚本/08_报告）。每一步都是踩过坑的实证。

### 5.1 四步侦察

1. **登录通道探测**：curl 登录页 → 提取静态资源与登录接口 → 试探验证码接口（若依族 `GET /code` 返回 `captchaEnabled`）。
   - 无验证码 → **直接 API 登录**拿 token，后续数据采集全走 API；UI 只做渲染复核与取证截图。
   - 有验证码（拼图/滑块/算式）→ 走 UI 登录，验证码处理方案写进《侦察记录》，失败兜底为人工登录后接管会话。
2. **全模块地图**：登录态下调菜单/路由接口（若依族 `GET /system/menu/getRouters` + `GET /system/menu/list`），解析出一级/二级模块与叶子路由清单。**不要靠点侧栏菜单摸模块**——点击不稳定且拿不全（曾有 766 节点路由 vs 菜单点击漏页的实测差）。
3. **SPA 路由模式判定**（批量走查前必须做）：
   - Vue2：读 `document.querySelector('#app').__vue__.$router.currentRoute`；看 URL 是否带 `#`。
   - **hash 模式**：`location.hash = path` 可用；**history 模式：改 hash 无效（视图不切换、接口不请求），必须 `router.push(path)`**。未判定就批量走查会产出全假的"成功"结果（实测 649 页全变首页）。
4. **加密判定**：请求/响应若为密文（SM4/AES+签名），先试钩前端解密点（如 `JSON.parse`）拿明文；重放被拒（防重放生效）则记录为安全正面项，压测改打静态资源与公开接口。

### 5.2 执行陷阱（实测踩坑）

| 陷阱 | 后果 | 对策 |
|---|---|---|
| 浏览器会话跨命令被回收 | 第二条命令"Browser not open" | open + 登录 + run-code 在**同一条 shell 命令**内完成 |
| shell cwd 在命令间重置 | 读到错误路径下的同名文件 | 每条命令显式 `cd` 到产物目录，产物读写用绝对路径 |
| token 短时效（如 expires_in=120s） | 跨命令采集时 token 已过期 | 登录+拉数写在**同一个脚本**里一次完成 |
| 用文本正则判 404（正文含数字"404"） | 大量误报 | 404 判定以**接口状态码**为准；空白页区分「敬请期待占位」「组件空白」「移动端页在 PC 不渲染」三类 |
| API 登录响应 HTTP 200 包 body code=401 | 只看状态码会漏判 | 若依族按 body code 判定鉴权结果 |

### 5.3 走查与闭环

- **页面走查**：按模块分片（每片 ≤100 页防超时），逐页记录：渲染长度、表格行数、接口调用（方法/状态码/耗时）、控制台错误；大屏/BIM 类页面单独放宽等待。
- **CRUD 闭环**：API 层做 新增→查询→修改→回读→删除→复查（测试数据统一 `autotest` 前缀，测后清理，清理结果写报告）；抽查字段一致性与分页 total/rows 对应。
- **安全基线**：无 Token 探测核心列表接口、敏感路径（actuator/swagger/druid）、SQL 报错详情是否回传前端。
