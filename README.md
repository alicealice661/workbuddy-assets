# WorkBuddy Assets

本机 WorkBuddy 自建技能与专家/专家团包的分类归档，已进行敏感信息扫描与脱敏处理。

- `skills/`：57 个自建技能目录
- `experts/`：6 个自建专家/专家团包（含自带 `resources/cyber-skills` 等资源）
- `MANIFEST.json`：全部文件清单与脱敏标记
- `SECURITY_REPORT.md`：敏感信息扫描与替换明细

## Skills

- `ai-website-cloner-template` — display_name: 网页结构还原 模板生成器
- `android-adb-test-monitor` — version: 2.0.0
- `android-component-entry-verify` — agent_created: true
- `api-index-sync-apifoxmcp` — version: 1.0.0
- `api-script-gen-with-apifoxmcp` — version: 1.0.0
- `api-security-scan` — version: 1.0.0
- `api-testcase-generator` — version: 1.0.0
- `apitestforge` — display_name: 接口测试工场
- `apk-network-pentest-recon` — agent_created: true
- `automation-test-chain` — agent_created: true
- `browser-act-local` — version: "1.1.0"
- `c26-website-header-check` — display_name: 网站响应头与安全配置检查
- `cc-switch-codex` — version: 1.0.0
- `chinaz-site-http-status` — display_name: 网站 HTTP 状态
- `chrome-session-handoff` — display_name: Chrome 登录态接管
- `cli-command-tester` — display_name: 命令行速测 接口调试 结果核对
- `daily-report` — 把用户的零散工作描述改写成简洁、业务化、可直接发送到团队群里的日报正文。日报必须同时体现上一工作日的进展和当日任务。
- `daily-report-pro` — 职场日报/周报/月报生成助手，双模式输出：A「群内简洁版」——昨日三件事/今日三件事版式，
- `daily-reporter-skill` — 职场日报/周报/月报智能生成助手。将零碎的工作记录、会议笔记、聊天记录等碎片化信息，
- `darwin-skill` — metadata:
- `data-consistency-check` — version: 1.0.0
- `defect-report-generator` — agent_created: true
- `device-acceptance-spec-scan` — agent_created: true
- `device-api-layer-autotest-scaffold` — agent_created: true
- `device-auto-test-plan-authoring` — agent_created: true
- `device-e2e-flow-driver` — agent_created: true
- `device-manual-docx-generation` — agent_created: true
- `device-pack-ai-handoff` — agent_created: true
- `devops-gitlab-skills` — version: "1.1.0"
- `docx` — display_name: Word 文档处理
- `e2e-tester` — version: 1.0.0
- `html-web-basics` — display_name: HTML 网页入门
- `knowledge-base-manager` — version: 1.0.0
- `local-browser-automation` — display_name: "浏览器自动化"
- `network-only-device-recon` — agent_created: true
- `perf-load-test` — version: 1.0.0
- `process-diagnosis-zhetoo` — display_name: 业务流程瓶颈诊断助手
- `puzzle-captcha` — version: 1.0.0
- `python-docx-chinese-manual` — agent_created: true
- `qa-test-chain` — version: 1.0.0
- `regression-suite` — version: 1.0.0
- `remotion-ai-video-pipeline` — agent_created: true
- `requirement-auditor` — version: 1.0.0
- `requirement-testability-review` — slug: requirement-review-visual
- `seafile-anon-share-download` — agent_created: true
- `selfdrawn-ui-template-locate` — agent_created: true
- `server-resource-trend-analyzer` — 用户依次发送多个 Seafile 分享链接（内网资源/慢SQL/服务日志 三个目录结构），要求做"服务器与数据库资源情况"多日汇总，并提禅道。
- `software-testing` — display_name: 软件测试全流程助手
- `springboot-jar-config-reverse` — agent_created: true
- `staged-script-remote-diagnosis` — agent_created: true
- `testcase-generator` — version: 1.0.0
- `testcase-review` — version: 1.0.0
- `web-scraper` — description_zh: "多策略五阶段网页抓取管道（HTTP/解析/渲染/清洗/LLM提取）"
- `windows-software-setup` — display_name: Windows软件安装与配置
- `workbuddy-data-recovery` — agent_created: true
- `zentao-bug-autosubmit` — agent_created: true
- `zentao-cli` — display_name: 禅道CLI

## Experts & Expert Teams

- `100x-engineer` — > 先规划再构建，经独立评审与形式化验证，用测试、截图与报告证据交付真正可运行、可验收的原型。
- `code-review-expert` — 一个源自阿里 [OpenCodeReview](https://github.com/alibaba/open-code-review) 方法论的代码审查专家。把"确定性工程 × 智能体深度分析"的混合审查流水线内化为纯本地工作流——只用 Git 命令与文件读写工具，无需 `ocr` CLI 或任何 API Key。
- `cybersecurity-ops-team` — 整合 **818 项结构化网络安全技能**的多角色专家团，覆盖 46 个安全子领域，映射 MITRE ATT&CK、NIST CSF 2.0、MITRE ATLAS、MITRE D3FEND、NIST AI RMF、MITRE F3 六大框架。技能库源自社区开源项目 [Anthropic-Cybersecurity-S
- `design-os` — 一套引导式产品规划与 UI 设计流程，转化自 GitHub 开源项目 [buildermethods/design-os](https://github.com/buildermethods/design-os)。核心理念：**先把"做什么"想清楚并形成规格与共识，再交给编码 Agent 实现**——避免让编码 Age
- `qa-assurance` — 由七位质量专家组成的端到端质量把关团队，转化自 GitHub 开源项目 [darcyegb/ClaudeCodeAgents](https://github.com/darcyegb/ClaudeCodeAgents)（MIT License）。
- `wps-screenshot-helper` — 打开任意网页截取干净视口图，红框标注被点击按钮，按手册规范撰写功能说明与操作说明，逐操作配「触发图 + 结果图」后插入 WPS/Word 文档。

## 脱敏说明

高置信度的密钥、个人邮箱、用户主目录、内网 IP、手机号与项目绝对路径已替换为占位符，明细见 `SECURITY_REPORT.md`。
第三方资源包（如 `cybersecurity-ops-team/resources/cyber-skills`）保留各子目录原有 LICENSE，请在使用前自行核对许可条款。
