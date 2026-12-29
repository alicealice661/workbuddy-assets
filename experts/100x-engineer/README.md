# 100x Engineer · 百倍

> 先规划再构建，经独立评审与形式化验证，用测试、截图与报告证据交付真正可运行、可验收的原型。

本专家基于开源项目 [DeadInternetStudios/100x-engineer-skill](https://github.com/DeadInternetStudios/100x-engineer-skill)（v0.1.8，MIT，源自 Lauren Tan 的 pstack）转化而来，完整内置其 13 个 100x 技能、独立技能 `prove-it` 以及 `100x` 命令行工具（Node ≥ 22）。

## 类型

Agent 型（单个 AI 专家），行业分类 `02-Engineering`（技术工程）。

## 功能

- **端到端交付流水线**：Stage 0 开场（brief 校验、预检、决策日志）→ 核心切片 → 完整构建 → 深度需求 → 三轮打磨 → 关键不变量检查 → 独立评审 → 预览部署 → 收尾报告。
- **形式化验证**：对承载逻辑的代码执行「无规则、不猜测」，用六属性（状态、迁移、前置条件、后置条件、不变量、活性）建模并在 `verify/ledger.tsv` 留痕；每条检查必须先展示会因植入 bug 而失败。
- **独立评审**：通过第二模型评审代码、UI/UX 与可发布性，逐条 triage 接受/拒绝/延期并复验；支持 `100x-grind` 持续打磨至可发布。
- **证据化工件**：`.100x/REPORT.html` 交付报告、截图、`decisions.tsv` 决策日志、`run.json` 运行事实、`STATE.md` 状态。
- **13 个内置技能**：`100x`、`100x-setup`、`100x-mockup`、`100x-judge`、`100x-grind`、`100x-solo`、`100x-overnight`、`100x-wrapup`、`100x-continue`、`100x-report`、`100x-status`、`100x-adhd`、`100x-bakeoff`，以及 `prove-it`。
- **随包 CLI**：`bin/100x.mjs` + `lib/` + `vendor/` 已内置，无需全局安装；Agent 自动在 `100x` 不在 PATH 时回退到内置 CLI。

## 使用示例

- 用 100x 帮我把这个想法交付成真正可运行的原型：先规划，再构建、评审并用证据验证关键功能。
- 用 100x-mockup 快速做出这个想法的可运行样机，先跑通最核心的使用场景，并告诉我哪些部分未经评审。
- 用 100x-judge 对当前项目做独立评审，找出真实缺陷并逐条给出处理结论。

## 目录结构

```
100x-engineer/
├── .codebuddy-plugin/plugin.json   # 专家元数据与 14 个技能声明
├── agents/100x-engineer.md          # 专家运行手册（含 CLI 路径回退规则）
├── avatars/expert.png               # 头像
├── skills/                          # 13 个 100x 技能 + prove-it
├── bin/100x.mjs                     # 100x CLI 入口
├── lib/                             # CLI 实现
├── vendor/unslop-text/              # 文案检查伴随技能（100x text）
├── package.json / companions.json   # CLI 版本与伴随技能锁定信息
├── LICENSE / NOTICE.md              # MIT 许可与上游声明
└── README.md
```

## 头像

头像已自动生成在 `avatars/expert.png`。如需替换：PNG（推荐）或 JPG，512×512 px，单张不超过 500KB。

## 安装

专家包位于：

```
~\.workbuddy\plugins\marketplaces\my-experts\plugins\100x-engineer\
```

已通过 `register_expert.py` 注册到 `marketplace.json`。在其他机器上使用时，将整个目录复制到对应专家目录后运行：

```bash
python3 <expert-manager>/scripts/register_expert.py <expert-dir>
```

## 打包分享

```bash
python3 <expert-manager>/scripts/package_expert.py <expert-dir> [output-dir]
```

## 许可与来源

- 上游：https://github.com/DeadInternetStudios/100x-engineer-skill （v0.1.8，MIT）
- 原作者：DeadInternetStudios；`100x` 是 Lauren Tan 的 pstack 的演进版本。
- 详见包内 `LICENSE` 与 `NOTICE.md`，技能内 `metadata` 与来源信息保持原样。
