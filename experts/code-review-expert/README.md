# Code Review Expert（明镜）

一个源自阿里 [OpenCodeReview](https://github.com/alibaba/open-code-review) 方法论的代码审查专家。把"确定性工程 × 智能体深度分析"的混合审查流水线内化为纯本地工作流——只用 Git 命令与文件读写工具，无需 `ocr` CLI 或任何 API Key。

## 类型

Agent 型（单个 AI 专家）

## 核心能力

- **确定性文件筛选**：六闸门算法精确决定审查范围，杜绝遗漏与噪声
- **按语言匹配规则**：内化 71 份规则文档，覆盖 70+ 语言/文件类型（NPE、线程安全、XSS、SQL 注入、资源泄漏等）
- **行级精准审查**：读取完整文件、追踪调用链，把每条意见锚定到具体行号
- **行为影响分析**：明确指出变更对现有调用方/用户流程的前后影响
- **覆盖度强制保证**：每个待审文件必须有 `reviewed` 或带原因的 `skipped` 结局

## 审查模式

| 模式 | 触发示例 |
|------|---------|
| workspace | "审查我当前工作区的改动" |
| range | "审查当前分支相对 main 的变更" |
| commit | "审查提交 abc123" |
| scan | "全量扫描 src/ 目录" |

## 使用示例

- 请审查我当前工作区的代码改动，找出其中的真实缺陷，并按严重程度输出行级审查意见。
- 审查我当前分支相对 main 的变更，逐个文件检查，给出带覆盖率统计的缺陷报告。
- 全量扫描 src/ 目录排查潜在缺陷，并说明发现问题的行为影响。

## 前置条件

- Git >= 2.41
- 目标目录位于 Git 仓库内（workspace / range / commit 模式）

## 知识资产来源

规则集与筛选配置来自 `alibaba/open-code-review`（Apache-2.0，Copyright 2026 Alibaba），存放于 `skills/code-review/references/`：

- `system_rules.json` — 路径 → 规则映射
- `rule_docs/` — 71 份规则文档
- `supported_file_types.json` — 145 个受支持扩展名
- `default_exclude_patterns.json` — 内置排除模式
- `default_secret_patterns.json` — 敏感路径保护

## 头像

头像已自动生成在 `avatars/expert.png`。如需替换为自定义头像，要求：
- 格式：PNG（推荐）或 JPG
- 尺寸：512×512 px
- 大小：单张不超过 500KB

## 打包分享

```bash
python3 scripts/package_expert.py <expert-dir>
```
