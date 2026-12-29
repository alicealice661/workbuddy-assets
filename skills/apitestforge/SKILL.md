---
name: apitestforge
display_name: 接口测试工场
display_name_en: APITestForge
description: 当用户需要为接口设计测试用例、生成接口测试脚本、解析 OpenAPI/Swagger 文档、做边界值分析、设计异常场景、生成 pytest 用例、生成 Postman 集合、输出接口测试覆盖度说明时使用。当用户需要 API test cases、OpenAPI/Swagger parsing、boundary value analysis、pytest generation、Postman collection 时也可使用。输出用例矩阵与可直接运行的测试脚本。
description_zh: 从接口文档生成测试用例矩阵与可运行的测试脚本（零依赖 Python / Postman），全程本机处理，接口文档不外传。
description_en: Generate API test case matrices and runnable zero-dependency Python / Postman test scripts from API docs.
version: 1.0.1
author: 飞猫软件
allowed-tools: Read, Write, Glob, Bash
---

# 接口测试工场

一份接口文档（OpenAPI / Swagger JSON / Markdown / 一段示例请求）进去，
一套「测试用例矩阵 + 边界值 + 异常场景 + 可直接运行的脚本」出来。

## 何时使用

当用户提出以下类型的需求时使用本技能：

- 「这是我们的 OpenAPI JSON，帮我生成测试用例」
- 「这几个接口的边界值用例帮我补齐，min/max 都要覆盖」
- 「生成一份能直接跑的测试脚本，我本机只有 Python，没装 pytest」
- 「再给我一份 Postman collection，我同事用 Postman」
- 「哪些接口我没勾选、哪些是生成不了的？分开列给我」
- 「generate API test cases from this OpenAPI spec」

**不适用的情况**（防止误触发）：

- **性能 / 压测** —— 本技能不做并发与吞吐测试；
- **渗透测试 / 漏洞利用 / 越权与注入用例生成**；
- **对生产环境发起真实请求** —— 生成物只应在测试环境使用；
- 需要真实凭证的联调 —— 本技能不接触任何真实凭证；
- 非接口类测试（UI 自动化、单元测试覆盖率提升）。

## 执行步骤

1. **解析文档**：识别输入形态（**OpenAPI JSON**、Swagger UI 导出的 JSON、Markdown 接口说明、一段 cURL）。
   各形态（REST / GraphQL / RPC / Webhook）的识别要点与差异见 `@references/常见接口类型.md`。
   解析出：路径、方法、参数（必填 / 类型 / 范围 / 枚举）、请求体 schema、响应结构、错误码。
   > ⚠️ **v1 只支持 JSON**。YAML 解析不在 Python 标准库（需 PyYAML），**已不提供 YAML 支持**：
   > 用户提供 YAML 时，**明确提示「请先转成 JSON」**，并给出转换命令：
   > ```bash
   > python -c "import yaml,json,sys;print(json.dumps(yaml.safe_load(open(sys.argv[1])),ensure_ascii=False))" file.yaml
   > ```
   > ⚠️ 该命令**需你自己本机已装 PyYAML**；本技能**不提供 YAML 解析能力**，只把「先转成 JSON」这一步交给你。v2 再评估内置 YAML 支持。
2. **大文档先出清单让用户勾选**：先解析出接口清单，让用户挑选本次要覆盖哪些接口，再生成用例。
   **这是纯 Skill 架构下唯一成立的分批交互设计。**
3. **生成用例矩阵**（每个接口至少覆盖）：
   - 正常路径（Happy path）
   - 必填参数缺失（逐个）
   - 类型错误、格式错误、超长、超短
   - 边界值（min / min-1 / max / max+1）
   - 枚举越界
   - **功能性权限校验**（如「未带 Token 应返回 401」「无效 Token 应返回 401」）
   - 幂等与重复提交
   - 异常码与错误信息断言
   方法论见 `@references/用例设计方法论.md`，输出结构见 `@references/用例矩阵模板.md`。
   > ⚠️ **安全边界已收紧**：用例矩阵**只保留功能性权限校验**；
   > 越权 / 注入 / 重放**整体移出 v1**，安全部分只在 `@references/安全测试边界说明.md` 里做**纯文字提示**，
   > **不生成任何具体用例、不生成任何攻击脚本**。
4. **生成脚本**（默认零依赖）：
   - **零依赖 Python 脚本**（标准库 `urllib.request` + 自写断言，`python test_xxx.py` 直接跑）
   - **Postman collection JSON**（可直接导入，无需本地 Python）
   - （可选）`pytest` 版本，**仅在用户确认本机已有 pytest / requests 时输出**
5. **输出覆盖度说明**：接口数、用例数、按场景类型的分布，以及**分两栏**统计的未覆盖项 ——
   **「用户未选择」**与**「无法生成」**（两者性质完全不同，混在一起会误导）。

## 依赖自检

技能包**没有依赖声明字段**，平台**未承诺沙箱预装**任何第三方库。三个脚本**仅用 Python 标准库**：

| 脚本 | 依赖 | 为什么标准库够用 |
| --- | --- | --- |
| `parse_openapi.py` | 仅标准库（`json`） | v1 只支持 JSON，标准库 `json` 即可；xlsx 导出降级为 CSV |
| `gen_cases.py` | 仅标准库（`csv`） | 用例矩阵以 CSV 完整表达 |
| `gen_scripts.py` | 仅标准库（`json` / 字符串模板） | 生成的是**零依赖** Python 脚本与 Postman JSON，用模板字符串拼接即可 |

若后续引入第三方库，必须先探测（`python -c "import xxx"`）→ 缺失则提示安装 → 不便安装时降级。

## `Bash` 的用途（必须说清）

`Bash` **只用于在技能沙箱内跑脚本做语法自检**（`python -m py_compile`），
**无法验证用户环境的可运行性** —— 技能里跑过**不代表**用户那儿能跑。

## 环境自检与依赖清单

依赖版本要求、环境自检方法、常见报错对照、以及给用户的环境清单，**统一见 `@references/环境与依赖说明.md`**。

> ⚠️ **安全审核请查阅该文件的第 3 节**：`API_BASE_URL_ENV` / `AUTH_TOKEN_ENV` 是**用户自己环境变量的名字**，
> **不是**平台连接器的凭证占位符 —— 本技能包内**不含 `token-schema.json`**，且刻意避开 `${VAR}` 写法。

## 输出要求

- 输出必须是**可直接复制使用**的表格 / 清单，不要写成散文。
- **生成物（用例矩阵、测试脚本、Postman collection）归用户所有**，可自由用于商业项目、放入公司仓库、
  修改与二次分发，**无需署名、无附加限制**。
- **生成物含内网信息提示**：生成的 Postman collection / 脚本可能含**内网地址、接口路径、参数示例**
  → 在输出末尾提示「**生成物含企业接口信息，请勿外发**」；
  若检出内网地址（`10.*` / `172.16-31.*` / `192.168.*` / `*.local`），**显式标注**。
- 信息缺失时**标注「待确认」，不要编造**。

## 数据边界

- **读**：只读用户显式提供的接口文档（文件路径或粘贴内容）；不扫描其所在目录的其他文件。
- **写**：产物写到用户指定目录下的 `apitestforge_output/`（用例矩阵 `.csv`、测试脚本 `.py`、
  `postman_collection.json`、覆盖度说明 `.md`）；进度文件为 `progress.md`。
- **不做**：不上传接口文档与生成物、不删除 / 修改原文件、不把接口路径与参数写入日志、
  **不对任何地址发起真实请求**（技能沙箱内的 Bash 只做语法自检）、**不接触任何真实凭证**。

## 单轮处理量

- 单轮处理**接口数上限 50 个**；超出时提示分批，进度写入 `progress.md`，下次对话续跑。
- 技能**没有**「单次操作 30 秒内返回」的平台要求（那是连接器 MCP Server 的要求）。

## 边界与免责

- 本技能只做**功能测试用例设计与脚本生成**。
- **不生成越权 / 注入 / 重放用例，不生成攻击脚本**；安全部分只做文字提示。
- **不接触、不生成任何真实凭证**：脚本一律用**环境变量**读取（`API_BASE_URL_ENV` / `AUTH_TOKEN_ENV`）。
- **生成物只应在测试环境使用**，请勿对生产环境发起真实请求。

## 使用示例

1. 「这是我们的 OpenAPI JSON，帮我生成测试用例」
2. 「这几个接口的边界值用例帮我补齐，min/max 都要覆盖」
3. 「生成一份能直接跑的测试脚本，我本机只有 Python，没装 pytest」
4. 「再给我一份 Postman collection，我同事用 Postman」
5. 「哪些接口我没勾选、哪些是生成不了的？分开列给我」

---

## 开发者联系方式

- 邮箱：**support@flycatsoft.cn**
- 反馈时请提供：技能版本（`version`）、输入文件类型、完整报错信息。
- ⚠️ **请勿附上任何真实业务文件或个人信息**（真实接口文档 / Postman collection / 内网地址 / 真实凭证等）。
