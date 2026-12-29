---
name: automation-test-chain
description: 自动化测试总控链——当用户说「进行自动化测试」「跑自动化」「自动化测试一下」「走自动化链」时使用。把需求审计、用例生成、接口自动化、安全扫描、压测、数据一致性、回归、缺陷报告、禅道提单等已有技能串成一条统一链路执行：先按输入材料判断目标类型（Web/接口 或 设备端），再按链路顺序路由到对应技能，统一产物目录与缺陷清单格式，保证上下游技能的产物能直接衔接。
agent_created: true
---

# automation-test-chain · 自动化测试总控链

把用户的一句「进行自动化测试」转成一次有结构的、按链路推进的自动化测试执行。本技能**不重复实现**各环节能力，只做**判断、路由、串联、产物对齐**；每个环节的能力由已安装的专项技能承担。

## 执行总则

1. **先判断目标类型，再进链**。按用户给出的材料判定走哪条链：
   - 给了 PRD/需求文档/接口文档/Swagger/Apifox → **接口与 Web 链**（默认链）
   - 给了设备/APK/adb 目标 → **设备端链**（references/chain.md 第 4 节）
   - **只给了站点 URL（可带账号密码）、没有任何文档** → 先走**站点侦察**（references/chain.md 第 5 节）：探测登录/验证码/路由模式，用接口拉全模块地图后并入接口与 Web 链执行
   - 两类都有 → 先接口链后设备链，缺陷合并进同一份清单
2. **产物目录统一**：在当前工作区建 `auto_test_<YYYYMMDD>_<目标名>/`（日期 8 位，如 `auto_test_20261123_xx系统`），下分 `01_审计 / 02_用例 / 03_脚本 / 04_安全 / 05_压测 / 06_一致性 / 07_回归 / 08_报告 / 09_缺陷`。所有环节产物落对应子目录，最终报告引用这些路径。
3. **缺陷清单列格式全程对齐**：从第一份缺陷记录起就按 zentao-bug-autosubmit 可直接消费的 CSV **10 列**（编号/标题/前置条件/重现步骤/实际结果/期望结果/严重级别/模块/附件路径/**来源环节**），第 10 列取值见 references/chain.md 第 2 节，**不可用「状态」等其他列名替换**，避免末端返工。
4. **每个环节结束先汇报再推进**：输出该环节产物路径 + 关键结论，用户未叫停才进下一环节；用户说「只跑到 XX」则执行到该环节为止。
5. **调用专项技能用 Skill 工具加载对应 skill**，不要凭记忆复述其内部流程——以技能加载后的指令为准。

## 接口与 Web 链（默认链）

| # | 环节 | 承载技能 | 触发条件 | 产物 |
|---|---|---|---|---|
| 1 | 需求审计 | requirement-auditor | 有 PRD/需求文档 | 《需求缺陷审计报告》 |
| 2 | 用例设计 | testcase-generator（功能）；api-testcase-generator（接口，依赖 Swagger/OpenAPI） | 有需求/接口文档 | 用例集（可导 Excel/CSV） |
| 3 | 接口索引与脚本 | api-index-sync-apifoxmcp → api-script-gen-with-apifoxmcp | Apifox 可用、要接口串联脚本 | 自动化脚本（api-auto-test 框架） |
| 4 | 接口安全扫描 | api-security-scan | 用户要求测安全/越权，或默认链含安全项 | HTML 安全报告 + 缺陷 CSV |
| 5 | 压测 | perf-load-test | 用户提压测/容量/QPS | 压测报告 |
| 6 | 数据一致性 | data-consistency-check | 有写接口且可查库 | 一致性核对记录 |
| 7 | 回归 | regression-suite | 已有用例集、发版前 | 回归报告 + junit |
| 8 | 缺陷报告 | defect-report-generator | 缺陷清单成型 | 自包含 HTML 缺陷报告 |
| 9 | 禅道提单 | zentao-bug-autosubmit | 用户确认提单（自动化来源必须二次确认才真提交） | 禅道单号回收表 |

链路裁剪规则：
- 缺接口文档时跳过 3，用 testcase-generator 出的功能用例替代，并向用户说明缺口。
- 第 4、5 环节默认**不自动跑**：安全扫描与压测对环境有影响，仅当用户在指令中明确包含（如「进行自动化测试并扫安全」「做一次全链」）或单独要求时执行；否则记为待办。
- 第 9 环节永远需要用户显式确认后才真正提交禅道。
- 用户已有用例只要求回归时，直接从第 7 环节进入，不回头重跑。

## 执行顺序示例

用户输入「进行自动化测试，目标 XX 系统，附件 PRD 和 Swagger」：
1. 建产物目录 → 2. 加载 requirement-auditor 审计 → 3. 加载 testcase-generator + api-testcase-generator 出用例 → 4. 若用户给了 Apifox 权限则同步索引并生成脚本 → 5. 询问是否继续安全扫描/压测（默认停） → 6. 汇总缺陷清单 → 7. 出缺陷报告 → 8. 询问是否提禅道。

## 设备端链

见 references/chain.md。核心顺序：device-auto-test-plan-authoring（计划）→ device-acceptance-spec-scan（验收规范+AI 扫描）→ device-api-layer-autotest-scaffold（接口层骨架）→ selfdrawn-ui-template-locate（自绘 UI 定位，按需）→ android-adb-test-monitor（监测/取证）→ device-e2e-flow-driver（端到端驱动）→ android-component-entry-verify（入口判定，按需）→ device-pack-ai-handoff（交付包）。缺陷汇入同一份清单，报告走 defect-report-generator。

## 边界

- 本技能是**编排器**：不跳过环节自创流程，也不替代专项技能的内部判定。
- 环节间有硬依赖（如接口脚本依赖索引同步、提单依赖缺陷清单），依赖不满足时先补前置而不是硬跑。
- 全程不做用户未授权的动作（真实提交禅道、对生产环境压测、对授权外系统扫描）。
