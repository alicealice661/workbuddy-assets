# 网络安全攻防专家团（Cybersecurity Operations Team）

整合 **818 项结构化网络安全技能**的多角色专家团，覆盖 46 个安全子领域，映射 MITRE ATT&CK、NIST CSF 2.0、MITRE ATLAS、MITRE D3FEND、NIST AI RMF、MITRE F3 六大框架。技能库源自社区开源项目 [Anthropic-Cybersecurity-Skills](https://github.com/mukul975/Anthropic-Cybersecurity-Skills)（Apache-2.0，社区维护，与 Anthropic PBC 无隶属关系）。

## 类型

Team 型（多角色协作团队）：主理人 + 5 名领域成员

| Agent ID | 名字 | 职业头衔 | 覆盖技能数 |
|---|---|---|---:|
| `cybersecurity-ops-team-team-lead` | 安守正 | 首席安全运营官 | — |
| `soc-incident-responder` | 毕止澜 | 安全运营与应急响应专家 | 131 |
| `threat-hunt-forensics` | 顾澄源 | 威胁狩猎与数字取证专家 | 208 |
| `redteam-pentest-operator` | 练锋芒 | 红队评估与渗透测试专家 | 211 |
| `cloud-container-architect` | 岳固云 | 云容器与身份安全专家 | 229 |
| `ai-supplychain-governance` | 纪源清 | AI与供应链安全治理专家 | 39 |

## 技能库架构（按需检索，避免上下文过载）

- 818 个技能原文完整保存在 `resources/cyber-skills/<skill-name>/SKILL.md`（含各自的 `references/`、`scripts/`、`assets/`）。
- 仅注册 1 个路由技能 `skills/cybersecurity-skill-router/`，内含：
  - `references/skill-index.json`：818 条技能元数据（描述、子领域、标签、框架映射、归属成员、授权标记）
  - `references/domain-map.md`：子领域与成员路由表
  - `scripts/find_skills.py`：纯标准库检索脚本，支持中英文关键词、`--domain`、`--framework`、`--member`、`--show`
- 工作流：检索索引 → 命中 Top 1–3 → 仅读取对应技能全文 → 按 `When to Use / Prerequisites / Workflow / Verification` 执行并验证。

示例：

```bash
python skills/cybersecurity-skill-router/scripts/find_skills.py --query "内存取证 凭据窃取" --top 3
python skills/cybersecurity-skill-router/scripts/find_skills.py --framework T1003 --top 3
python skills/cybersecurity-skill-router/scripts/find_skills.py --show performing-memory-forensics-with-volatility3
```

## 使用示例

- 对这份内存转储与 Windows 事件日志做关联分析，判断是否存在凭据窃取并映射到 ATT&CK。
- 为我们的 Kubernetes 集群和 IAM 配置制定一份加固检查清单，并给出验证步骤。
- 请对一次疑似勒索软件入侵制定分阶段的遏制与恢复响应方案。

## 合规与授权关卡

该技能库包含红队、渗透测试、漏洞利用等双用途技术。专家团在执行任何标记 `[AUTH GATE]` 的攻击性工作流前，必须先确认用户具备**书面授权、明确的授权范围与交战规则（RoE）**；未确认时仅提供防御视角的检测与加固建议。所有能力仅限**授权测试、安全研究、防御与教育**用途。

## 头像

头像位于 `avatars/`（团队图 + 6 张角色图）。如需替换为自定义头像，要求：PNG（推荐）或 JPG，512×512 px，单张不超过 500KB。

## 安装与注册

将专家包目录放到专家目录下：

```
~\.workbuddy\plugins\marketplaces\my-experts\plugins\cybersecurity-ops-team\
```

然后运行注册命令使其可见：

```bash
python scripts/register_expert.py <expert-dir>
```

## 打包分享

```bash
python scripts/package_expert.py <expert-dir> <output-dir>
```
