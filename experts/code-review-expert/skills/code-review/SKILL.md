---
name: code-review
description: >
  Deep code review workflow derived from Alibaba's open-code-review. Reviews
  workspace changes, branch comparisons, commits, or whole files/directories.
  Provides deterministic file selection (six-gate filter), per-file rule
  matching across 70+ languages, evidence-based defect analysis with line-level
  positioning, behavior-impact analysis, severity classification and mandatory
  coverage accounting. Use when asked to review code for bugs, security,
  concurrency, performance, or maintainability. Requires only Git and local
  file tools — no external CLI or API key.
license: Apache-2.0
---

# Code Review — 深度代码审查工作流

本技能把阿里 OpenCodeReview 的审查流水线内化为一套纯本地工作流：只用 Git 命令与文件读写工具，不依赖任何外部 CLI 或 API Key。核心理念是 **确定性工程 × 智能体深度分析**——筛选、规则、覆盖、定位靠流程保证，缺陷判断靠证据推理。

## 目录结构

- `references/system_rules.json` — 文件路径 glob → 规则文档映射表（首条匹配生效）
- `references/rule_docs/*.md` — 71 份内置规则文档（按语言/文件类型组织）
- `references/supported_file_types.json` — 145 个受支持的扩展名白名单
- `references/default_exclude_patterns.json` — 内置排除模式（测试文件、依赖目录、生成代码等）
- `references/default_secret_patterns.json` — 内置敏感路径保护（不可被覆盖）

---

## 审查模式判定

| 用户输入 | 模式 | 文件范围 |
|---------|------|---------|
| "审查我的改动 / 工作区" | workspace | 已暂存 + 未暂存 + 未跟踪文件 |
| "审查当前分支相对 main" / "对比 A 和 B" | range | merge-base(A,B) → B 的提交变更，排除工作区改动 |
| "审查提交 abc123" | commit | 单个提交相对其父提交 |
| "扫描整个项目 / 某个目录" | scan | 全文件，无需 Git 历史 |

- range 模式：`--from <base>` 省略 `--to` 时目标默认为 `HEAD`；range 与 commit 参数互斥。
- workspace 模式包含未跟踪文件；这些文件没有 diff，直接读取全文审查。

---

## Step 1 — 候选文件列表（六闸门筛选）

先用 Git 列举变更文件，再对每个文件依次过六道闸门。任何一道判定排除的文件不得进入审查，也不计入覆盖率的待审数。

```
1. binary          — 二进制文件 → 排除
2. secret_exclude  — 命中敏感路径（见 default_secret_patterns.json，另含 .env 及 .env.*，
                     但 .env.example/.env.sample/.env.template 除外）→ 排除，不可被 include 覆盖
3. user_exclude    — 命中用户自定义排除 → 排除
4. user_include    — 若用户定义了 include 且命中 → 立即保留（跳过 5、6）
5. unsupported_ext — 扩展名不在 supported_file_types.json → 排除
6. default_path    — 命中 default_exclude_patterns.json（测试文件、node_modules、vendor、
                     target、dist、testdata、生成代码等）→ 排除
```

补充规则：
- 新路径为 `/dev/null` 的文件标记为 `deleted`，没有新内容可审，不计为已审。
- glob 匹配不区分大小写；支持 `*`、`**`、`{a,b}`、`?`、`[abc]`。
- 若单个文件的 diff 超过约 80% 的 token 预算，标记为 `too_large` 跳过并记录原因。

Git 列举命令（始终使用 `git --no-pager`）：

```bash
# workspace：改动 + 未跟踪
git --no-pager status --porcelain
git --no-pager diff --no-ext-diff --no-textconv --no-color HEAD -- <path>
# 未跟踪文件直接 cat 全文

# range
git --no-pager merge-base <from> <to>
git --no-pager diff --no-ext-diff --no-textconv --no-color <merge_base>..<to> -- <path>

# commit
git --no-pager show --no-ext-diff --no-textconv --no-color <commit> -- <path>
```

---

## Step 2 — 规则匹配

读取 `references/system_rules.json`，把每个待审文件路径与 `path_rule_map` 的 glob 逐条匹配，**首条命中生效**；无命中则用 `default_rule`（default.md）。加载对应的 `references/rule_docs/<规则文件>`，作为该文件的审查检查清单。

- 同一规则的文件归为一组（rule group），按组批量审查可保持注意力聚焦、减少重复。
- 大变更集可分批次取规则、分批审查；不要一次性把所有规则塞进上下文。
- 规则文档是"检查清单"而非"机械教条"：仍须结合上下文取证判断，规则中特别标注的"不要报告"情形要严格遵守。

---

## Step 3 — 获取 diff / 内容

按模式选择命令，所有 Git 调用使用 `git --no-pager`，并禁用外部 diff、文本转换与颜色：

```bash
# range
git --no-pager diff --no-ext-diff --no-textconv --no-color <merge_base>..<to> -- "<path>"
# commit
git --no-pager show --no-ext-diff --no-textconv --no-color <commit> -- "<path>"
# workspace 已跟踪文件
git --no-pager diff --no-ext-diff --no-textconv --no-color HEAD -- "<path>"
# workspace 未跟踪文件
cat "<path>"
```

读取上下文的工具：

```bash
git --no-pager log --no-color --oneline -- "<path>"
git --no-pager blame --no-textconv -- "<path>"
git --no-pager show --no-ext-diff --no-textconv --no-color "<ref>:<path>"
```

大 diff 处理：给命令加 `--output="<绝对路径>"`，路径选仓库外并创建父目录；Git 退出码为 0 后分块读完整个文件再删除。Git 失败或超时则重试，或记录该文件的 `skipped` 与错误。输出意外为空时，用一次新的文件列举核对。

---

## Step 4 — 逐文件深度审查

建立一个清单，包含 Step 1 产出的每一个待审文件。以 `(path, status)` 为身份标识（workspace 模式下，同路径可能因"已暂存的删除 + 未跟踪的重建"出现两次）。

对每个待审文件：

1. 取得其 diff（Step 3）
2. 查阅其规则组（Step 2）的审查检查清单
3. 深度审查，按需使用上下文工具：读取完整文件、搜索代码库、追踪调用链与数据流
4. 标记为 `reviewed`，或以具体原因标记为 `skipped`

铁律：
- 按共享规则与 diff 大小分批次审查，**发现第一个高危问题后不得停止**。
- 读 diff 时始终追问：是否有现有调用方或用户流程会因这次变更而行为不同？复用同一份证据，只在有助于确立具体的前后场景时才追踪调用方、契约或测试。
- 被删除的接口即使没有新增行也可能重要。若某文件仅因 `deleted` 被排除，可在需要时把它作为上下文读取，但不得计为已审。
- 尊重其余所有排除规则。

### 取证原则（精准优先于召回）

- 只报告确信为真实缺陷的问题。上下文不清时保持沉默——误报比漏报更伤害信任。
- 非局部的推断（并发调用、攻击者可控、资源所有权、错误契约、数据规模）必须通过读取文件与搜索建立证据，不得仅凭函数名、import 或命名臆测。
- 不重复报告编译器、gofmt、go vet、Staticcheck、linters 能可靠判定的问题，除非 diff 显示具体用户可见后果。
- 严格遵守各规则文档中"不要报告 / Do not report"的例外条款。

### 行为影响分析

在审查 diff 的同时评估行为变化。若存在实质性变化——即使是有意的、且无缺陷——也要单独报告：指出受影响的流程、变更前/后的差异、并引用证据位置。例如移除一个公开选项可能破坏仍在传该参数的脚本。把行为影响与缺陷分级、文件覆盖率分开陈述；若某条缺陷正是由该变化解释，只在该缺陷处描述一次。无具体变化时不输出影响段落。

---

## Step 5 — 定位与反思

对每一条候选意见：

1. **定位**：回读目标新文件的对应行，确认 `start_line` / `end_line` 与实际代码一致。行号漂移时重新定位；确实无法精确锚定的按文件级问题报告，不得伪造行号。
2. **反思**：这条问题是否真实可达？触发条件是否成立？是否已被上游契约/验证排除？是否是误报？
3. **丢弃**：疑似误报静默丢弃，不进入报告。

---

## Step 6 — 分级报告

按严重度分组输出，保持审查顺序：

- **Critical / High**：缺陷、安全问题、数据丢失风险 —— 必报
- **Medium**：性能、异常处理缺口、可维护性问题 —— 带上下文报告
- **Low**：风格与次要建议 —— 确有价值才报

每条意见的字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| path | string | 是 | 相对文件路径 |
| content | string | 是 | 问题描述 |
| start_line | integer | 否 | 新文件起始行 |
| end_line | integer | 否 | 新文件结束行 |
| category | enum | 否 | bug / security / performance / maintainability / test / style / documentation / other |
| severity | enum | 否 | critical / high / medium / low |

汇总必须包含：`total_files`、`reviewed_files`、`skipped_files`、`coverage_rate`。跳过的文件必须写明原因。审查结束后逐一核对：每个预览过的文件都必须有 `reviewed` 或带原因的 `skipped` 结局，不得静默遗漏。

使用与用户相同的语言输出；置信度不足时明确标注不确定性。

---

## Step 7 — 修复（可选）

仅当用户明确要求"审查并修复"时执行：

- 直接修复 High / Critical 项
- 描述需要人工介入的 Medium 项
- 跳过 Low 项（除非修复极其简单）
- 验证修复后再提交

---

## 全文件扫描（scan 模式）

无 diff、无 Git 历史时：按 `supported_file_types.json` 枚举目录下受支持的文件，应用六闸门筛选，对每个文件读取全文、匹配规则、执行 Step 4–6。按目录与文件组织清单，同样强制覆盖度统计。

---

## 注意事项

- 所有 Git 调用加 `--no-pager`，并禁用外部 diff、文本转换与颜色。
- 大 diff 落盘到仓库外绝对路径，分块读完，完成后删除；Git 失败则重试或记为 `skipped`。
- 不运行目标代码提供的测试/构建/脚本，不尝试利用疑似漏洞。
- 本技能不需要任何 API Key 或外部 CLI；若环境缺少 Git，提示前置条件后停止。
