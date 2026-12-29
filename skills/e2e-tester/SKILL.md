---
name: e2e-tester
version: 1.0.0
display_name: 端到端自动化测试
display_name_zh: 端到端自动化测试
display_name_en: E2E Testing
description: 基于 Playwright 的 Web/H5 端到端自动化测试技能。用于为任意 Web 或 H5 项目编写端到端测试用例、执行测试并生成测试报告（Markdown + 单文件 HTML 双格式）。当用户要求"做 e2e 测试"、"自动化测试"、"写测试用例并执行"、"回归测试"、"给这个网页/H5 做测试"时使用。
description_zh: 基于 Playwright 的 Web/H5 端到端自动化测试技能：编写测试用例、执行测试、生成 Markdown 与 HTML 双格式测试报告。适用于网页与 H5 项目的功能验证与回归测试。
description_en: Playwright-based end-to-end testing skill for Web and H5 projects. Writes e2e test cases, executes them, and generates test reports in both Markdown and single-file HTML formats. Use for functional verification and regression testing of web or mobile-web applications.
agent_created: true
---

# e2e-tester — Playwright 端到端测试

为任意 Web / H5 项目执行完整的 e2e 测试流程：环境自检 → 项目分析 → 编写用例 → 执行测试 → 双格式报告。

## 环境约束（本机已验证）

- Node 托管版本：`/Users/neo/.workbuddy/binaries/node/versions/22.22.2-3/bin/node`
- `@playwright/test` 安装于 `/Users/neo/.workbuddy/binaries/node/workspace/node_modules`
- Chromium 二进制位于 `~/Library/Caches/ms-playwright`（若缺失，用 `PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright` 走国内镜像下载；安装结尾可能出现 dirlock 删除报错，属沙箱限制，下载已完成即可忽略）
- **强制 headless**：沙箱会杀掉 GUI 浏览器进程（Chrome 有头模式实测 Target crashed），任何配置都不得将 `headless` 设为 false
- 运行测试时设置 `NODE_PATH=/Users/neo/.workbuddy/binaries/node/workspace/node_modules` 以解析依赖

## 五阶段工作流

### 阶段 1：环境自检

先运行环境检查脚本，不通过则按提示修复：

```bash
bash ~/.workbuddy/skills/e2e-tester/scripts/check_env.sh
```

脚本检查：node 可用、`@playwright/test` 已装、Chromium 二进制存在。Chromium 缺失时脚本给出安装命令，执行前告知用户需下载约 100MB。

### 阶段 2：分析被测项目

1. 确认被测对象形态：
   - **本地项目**（有源码目录）：读 `package.json`、路由配置、README，确认启动命令与端口；若未启动，先启动 dev server 并确认可访问
   - **在线 URL**：直接访问，无需启动
2. 识别关键信息：技术栈、页面路由清单、登录方式（表单登录/无登录态）、核心用户路径（登录、下单、提交表单等）
3. **登录态**：若被测站需要登录，向用户询问测试账号；凭据只写入 `.env`（加入 .gitignore），绝不硬编码进用例。首次登录成功后用 `storageState` 缓存会话复用
4. 产出**测试计划**（列出要覆盖的页面与用例点），先给用户确认再写用例

### 阶段 3：编写测试用例

初始化目标项目测试目录后（见下方 init 命令），按 `references/test-writing-guide.md` 的规范编写用例。要点：

- 目录结构：`tests/e2e/pages/`（Page Object）+ `tests/e2e/*.spec.ts`
- 选择器优先级：`getByTestId` > `getByRole` > `getByText`，禁止依赖易变的 CSS 类名/绝对 XPath
- 每个用例独立、无顺序依赖；断言用 `expect(locator).toHaveXxx()` 自动等待
- H5 项目：按 `references/h5-testing.md` 配置移动端 devices、处理 touch 交互

初始化命令（向目标项目注入 config 与目录）：

```bash
bash ~/.workbuddy/skills/e2e-tester/scripts/init_project.sh /path/to/target-project
```

### 阶段 4：执行测试

```bash
cd /path/to/target-project && NODE_PATH=/Users/neo/.workbuddy/binaries/node/workspace/node_modules npx playwright test --reporter=json > test-results/test-results.json; echo "exit=$?"
```

- 失败自动截图 + trace（config 已内置），重试 1 次
- 可用 `--grep` 跑单条、`--project=mobile` 只跑 H5
- 执行完解析 JSON 中的统计与失败信息（不要把原始 JSON 直接丢给用户）

### 阶段 5：生成双格式报告

```bash
python3 ~/.workbuddy/skills/e2e-tester/scripts/render_report.py \
  /path/to/target-project/test-results/test-results.json \
  --project-name "项目名" --outdir /path/to/target-project/test-results
```

产出 `test-report.md` 和 `test-report.html`（失败截图 base64 内嵌），两者都要用 present_files 展示给用户。报告中除统计外，必须包含失败原因归类与修复建议。

## 脚本与资源索引

| 文件 | 用途 |
|---|---|
| `scripts/check_env.sh` | 环境自检（node / @playwright/test / chromium） |
| `scripts/init_project.sh` | 向目标项目注入 playwright.config.ts 与 tests/e2e 目录 |
| `scripts/render_report.py` | JSON 结果 → Markdown + 单文件 HTML 双报告 |
| `assets/playwright.config.template.ts` | 双 project（desktop+mobile）config 模板 |
| `references/test-writing-guide.md` | 用例编写规范（POM、选择器、断言、登录态） |
| `references/h5-testing.md` | H5 专项（devices、touch、微信内置浏览器差异） |
| `references/report-structure.md` | 报告结构定义 |

## 注意事项

- 被测站是外网域名时，沙箱可能拦截网络——若请求失败，提示用户检查网络权限
- 用例生成前先给用户看测试计划；执行前告知预计耗时
- 报告中的截图路径必须是绝对路径，HTML 报告内嵌 base64
