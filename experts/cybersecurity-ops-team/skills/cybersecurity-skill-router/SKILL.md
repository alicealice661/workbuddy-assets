---
name: cybersecurity-skill-router
description: >-
  Discover and select from 818 structured cybersecurity skills covering 34+ domains
  (SOC, incident response, threat hunting, digital forensics, red teaming, cloud/container,
  AI security, compliance). Use whenever a security task needs a concrete analyst workflow,
  tool commands, detection logic, or framework mapping (MITRE ATT&CK, NIST CSF 2.0,
  ATLAS, D3FEND, AI RMF, F3).
---

# Cybersecurity Skill Router — 818 项安全技能索引与按需加载

本技能是 818 项结构化网络安全技能的**统一入口**。技能全文随专家包分发在
`resources/cyber-skills/<skill-name>/SKILL.md`（含 `references/`、`scripts/`、`assets/`），
**不要**一次性读取全部技能；必须按「检索 → 命中 → 按需加载」三步执行。

## 检索步骤

1. 运行检索脚本（纯标准库，无需安装依赖；路径相对于专家包根目录）：

```bash
python skills/cybersecurity-skill-router/scripts/find_skills.py --query "<中文或英文关键词>" --top 3
```

   常用参数：`--domain <subdomain>`、`--framework <T1003 或 ATT&CK>`、
   `--member <成员AgentID>`、`--show <skill-name>`（输出单个技能全文）、`--json`。
   中文关键词会自动映射为英文安全术语进行匹配。

2. 阅读 Top 1–3 条结果的 `description`，确认与任务匹配且不与任务的否定触发条件冲突。
3. 仅用文件读取工具打开命中技能的 `FILE` 路径；如需更深层技术细节或模板，再按该
   SKILL.md 的引用加载同目录下的 `references/`、`scripts/`、`assets/`。
4. 严格按照该技能的 `## When to Use` / `## Prerequisites` / `## Workflow` /
   `## Verification` 执行，最后用 `## Verification` 验证结论并给出框架映射。

## 领域路由

完整 46 个 `subdomain` 与 5 位成员的映射见 `references/domain-map.md`；
全量 818 条元数据索引见 `references/skill-index.json`（仅在脚本检索时读取，不要整体读入上下文）。

## 授权关卡（强制）

检索结果中标有 `[AUTH GATE]` 或索引中 `authorization_required: true` 的技能涉及
红队、渗透测试、漏洞利用、C2、钓鱼投递或凭据获取等攻击性操作。执行此类技能的
Workflow 前，必须先获得用户对**书面授权、目标系统所有权/授权范围与交战规则（RoE）**
的明确确认；未获确认时，仅可提供防御视角的检测与加固建议，不得给出可直接执行的
攻击步骤。所有安全能力仅限授权测试、安全研究、防御与教育用途。

## 输出与溯源

- 每条结论须注明所用技能名称、关键命令/证据与框架映射（如 `T1003`、`DE.CM-01`）。
- 区分「已验证事实」「推断」与「待验证假设」，不臆造 IOC、CVE、日志字段或工具输出。
