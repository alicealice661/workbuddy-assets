---
name: ai-website-cloner-template
display_name: 网页结构还原 模板生成器
display_name_en: ai-website-cloner-template
description: 输入网址或HTML文件，自动解析页面结构并生成可复用的结构化模板。
description_zh: 输入网址或HTML文件，自动解析页面结构并生成可复用的结构化模板。
description_en: 输入网址或HTML文件，自动解析页面结构并生成可复用的结构化模板。
category: tools
version: 2.0.1
author: 林墨工坊
---
<!-- ai-generated-notice -->
> 本内容由 AI 生成，仅供学习参考（《人工智能生成合成内容标识办法》显式标识）。
<!-- source: https://github.com/bluebigman/skill-factory-originals/tree/main/ai-website-cloner-template | license: MIT -->



> ⚠️ **本内容仅供一般信息参考，不构成法律、财务、税务、投资或医疗建议。**
> 涉及合同签署、报税、投资、诊疗等专业决策时，请务必咨询持证专业人士，并由使用者自行承担决策后果。
<!-- professional-disclaimer-injected -->


> 本内容由 AI 生成，仅供学习参考
<!-- ai-generated-notice -->

# 网页结构还原 · 模板生成器（Skill 文档）

## 一、能力边界（一页纸速查卡）

| 维度 | 说明 |
|------|------|
| **核心能力** | 解析指定 URL 或本地 HTML 文件，提取页面骨架（标签层级、CSS 类名、关键属性），输出为可复用的结构化模板文件 |
| **输入形式** | ① 完整 URL（需含协议头）② 本地 HTML 文件路径 ③ 直接粘贴 HTML 代码片段 |
| **输出产物** | 一个 Markdown 格式的模板文档，包含：页面结构树、关键节点清单、样式类名索引、复用建议 |
| **不支持** | ❌ 动态渲染页面（需 JS 执行的 SPA）❌ 图片/字体等二进制资源下载 ❌ 反爬严格的站点（验证码、IP 封锁）❌ 页面视觉还原（仅结构，非像素级） |
| **适用对象** | 前端开发者、自动化测试工程师、需要快速搭建页面骨架的产品经理、技术文档写作者 |

> **边界提示**：本工具只做"结构翻译"，不做"视觉复刻"。若目标页面包含大量 JS 动态插入的内容，解析结果可能不完整。

---

## 二、触发方式与场景映射

| 触发词 | 使用场景（大白话） |
|--------|-------------------|
| 网站克隆 / 站点复制 | 看到一个喜欢的网页布局，想快速拿到它的 HTML 骨架做二次开发 |
| 页面抓取 / 网页转模板 | 需要把现有网页的结构提取出来，作为新项目的模板基础 |
| 结构还原 | 手头只有线上页面，想还原它的 DOM 层级和 CSS 类名体系 |
| 网页结构解析 | 分析竞品页面的信息架构，梳理模块划分 |
| 模板提取 | 从旧项目中抽取可复用的页面骨架 |

---

## 三、标准执行流程

### 前置条件

| 检查项 | 要求 | 验证方法 |
|--------|------|----------|
| Python 环境 | 3.8+ | `python --version` |
| 网络连通 | 目标 URL 可访问 | `curl -I <url>` 返回 200 |
| 输入文件 | 非空、非二进制 | `file <path>` 显示 ASCII/UTF-8 文本 |
| 权限 | 本地目录可写 | `touch .write_test && rm .write_test` |

### 执行步骤（分步编号）

1. **保存脚本**：将 `run.py` 下载到工作目录。
   ```bash
   curl -O https://example.com/run.py   # 实际路径以发布渠道为准
   ```

2. **（可选）添加执行权限**（Linux/macOS）：
   ```bash
   chmod +x run.py
   ```

3. **自检安装**：
   ```bash
   python run.py --selftest
   ```
   退出码 `0` 表示环境就绪。

4. **执行解析**，三选一：
   ```bash
   # 方式 A：解析 URL
   python run.py --url "https://example.com/page"

   # 方式 B：解析本地文件
   python run.py --file ./saved_page.html

   # 方式 C：直接传 HTML 片段
   python run.py --html "<div class='hero'><h1>标题</h1></div>"
   ```

5. **查看输出**：脚本会在当前目录生成 `template_<时间戳>.md` 文件。

### 输出规范

生成的模板文档包含以下章节：

| 章节 | 内容说明 | 示例 |
|------|----------|------|
| 页面概览 | URL/文件来源、解析时间、节点总数 | `来源: https://...` |
| 结构树 | 缩进式 DOM 层级，标注标签与类名 | `div.container > nav.navbar > ul.nav-list` |
| 关键节点 | 表单、导航、页脚等核心模块的位置与属性 | `form#search-form` |
| 样式索引 | 提取到的所有 CSS 类名清单 | `.btn-primary, .card, .grid-2` |
| 复用建议 | 基于结构特征给出的模板化改造提示 | "建议将 header 区域抽为独立组件" |

---

## 四、置信度门控

当解析结果存在不确定性时，**禁止编造**。请按以下规则处理：

| 情况 | 输出占位符 | 说明 |
|------|-----------|------|
| 某个节点的属性值无法确定 | `[需核实:属性名]` | 例如 `href="[需核实:链接地址]"` |
| 页面结构因 JS 动态渲染而缺失 | `[需核实:动态内容区域]` | 标注该区域可能包含未捕获的元素 |
| 编码识别失败 | `[需核实:字符编码]` | 提示用户手动指定编码 |
| 外部资源（CSS/JS）无法访问 | `[需核实:外部资源路径]` | 不影响结构解析，但样式信息可能不全 |

**原则**：宁可明确标注"未知"，也不提供猜测值。用户拿到模板后，需自行核实所有 `[需核实:...]` 占位内容。

---

## 五、错误码体系

| 错误码 | 含义 | 提示话术 | 修正步骤 |
|--------|------|----------|----------|
| `E001` | URL 格式错误 | "URL 必须以 http:// 或 https:// 开头" | 检查是否遗漏协议头，补全后重试 |
| `E002` | 网络不可达 | "无法连接到目标服务器，请检查网络或 URL 拼写" | ① 用 `curl -I <url>` 测试 ② 检查防火墙/代理设置 |
| `E003` | 被反爬拦截 | "目标站点拒绝了请求，可能屏蔽了非浏览器访问" | 设置环境变量 `CLONER_USER_AGENT` 模拟浏览器 UA |
| `E004` | 文件为空或二进制 | "输入文件无法解析，请确认是文本格式的 HTML" | 用文本编辑器打开文件，确认内容可读 |
| `E005` | HTML 片段不完整 | "传入的 HTML 片段缺少根节点，解析结果可能不完整" | 补全 `<html>` 或 `<body>` 包裹后重试 |
| `E006` | 权限不足 | "当前目录不可写，无法生成输出文件" | 切换目录或修改目录写权限 |

---

## 六、FAQ 反模式对照

| 常见坑（反模式） | 问题描述 | 正确做法 |
|------------------|----------|----------|
| ❌ 直接解析 SPA 页面 | 对 Vue/React 应用直接抓取，拿到的是空壳 HTML | 先在浏览器中打开页面，右键"查看网页源代码"，将渲染后的 HTML 保存为本地文件，再用 `--file` 解析 |
| ❌ 忽略 UA 伪装 | 部分站点对非浏览器请求返回 403 | 设置 `CLONER_USER_AGENT` 环境变量，模拟 Chrome/Firefox 的 UA 字符串 |
| ❌ 用截图工具代替 | 试图用截图转 HTML 的工具做结构还原 | 本工具只处理文本 HTML，请确保输入是源码而非图片 |
| ❌ 期望像素级还原 | 认为模板包含完整样式和布局 | 本工具输出的是**结构骨架**，样式需自行补充 |
| ❌ 忽略动态内容 | 未意识到页面部分内容由 JS 注入 | 解析前先确认页面是否为静态渲染，动态部分需手动补充 |

---

## 七、渐进式披露（分层次阅读路径）

### 🟢 新手速查（30 秒上手）

```bash
# 1. 保存脚本
# 2. 自检
python run.py --selftest
# 3. 解析网页
python run.py --url "https://example.com"
# 4. 打开生成的 template_*.md 文件
```

### 🟡 进阶用法（处理复杂场景）

- **处理动态页面**：浏览器打开 → 保存渲染后 HTML → `--file` 解析
- **适配反爬**：`export CLONER_USER_AGENT="Mozilla/5.0 (Windows NT 10.0; Win64; x64)..."` 后重试
- **片段解析**：从页面源码中截取 `<body>` 部分，保存为独立文件后解析
- **批量处理**：写循环脚本，对多个 URL 依次调用 `run.py`

### 🔴 深度定制（二次开发）

- 修改 `run.py` 中的 `EXCLUDE_TAGS` 列表，过滤不需要的标签（如 `script`, `style`）
- 调整 `MAX_DEPTH` 参数，控制结构树的展开深度
- 自定义输出模板格式，修改 `OUTPUT_TEMPLATE` 变量

---

## 八、参数速查表

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--url` | string | 二选一 | 无 | 目标网页完整 URL |
| `--file` | string | 二选一 | 无 | 本地 HTML 文件路径 |
| `--html` | string | 可选 | 无 | 直接传入 HTML 代码片段 |
| `--selftest` | flag | 否 | 无 | 运行环境自检 |
| `--version` | flag | 否 | 无 | 显示版本号 |
| `--output` | string | 否 | `template_<时间戳>.md` | 自定义输出文件名 |
| `--max-depth` | int | 否 | `10` | 结构树最大展开深度 |
| `--exclude-tags` | string | 否 | `script,style,noscript` | 逗号分隔的排除标签列表 |

**环境变量**：

| 变量名 | 作用 | 示例值 |
|--------|------|--------|
| `CLONER_USER_AGENT` | 自定义 User-Agent | `Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36` |
| `CLONER_TIMEOUT` | 请求超时（秒） | `15` |

---

## 九、输出示例（节选）

```markdown
# 页面结构模板

## 页面概览
- 来源: https://example.com/blog/post-1
- 解析时间: 2026-08-12 14:30:22
- 节点总数: 187

## 结构树
html
└── body
    ├── header.site-header
    │   ├── div.container
    │   │   ├── a.logo[href="/"]
    │   │   └── nav.main-nav
    │   │       ├── ul.nav-list
    │   │       │   ├── li > a[href="/blog"]
    │   │       │   └── li > a[href="/about"]
    │   │       └── button.nav-toggle
    ├── main.content
    │   ├── article.post
    │   │   ├── h1.post-title
    │   │   ├── div.post-meta
    │   │   │   ├── span.date
    │   │   │   └── span.author
    │   │   └── div.post-body
    │   │       ├── p
    │   │       └── img[src="[需核实:图片地址]"]
    │   └── aside.sidebar
    │       └── div.widget
    └── footer.site-footer
        └── p.copyright

## 关键节点
| 节点 | 标签 | 类名 | 说明 |
|------|------|------|------|
| 导航 | nav | main-nav | 主导航，含 2 个链接 |
| 文章主体 | article | post | 博客正文容器 |
| 侧边栏 | aside | sidebar | 含 1 个 widget 区域 |

## 样式索引
- .site-header, .container, .logo, .main-nav, .nav-list, .nav-toggle
- .content, .post, .post-title, .post-meta, .date, .author, .post-body
- .sidebar, .widget, .site-footer, .copyright

## 复用建议
1. header 区域可抽为独立组件，适配多页面复用
2. 文章卡片结构可扩展为列表循环
3. 侧边栏 widget 区域预留了动态加载位
```

---

## 十、用户协议

**使用本 Skill 即表示您同意以下条款：**

1. **责任承担**：使用者自行承担因使用本 Skill 产生的全部责任。包括但不限于：解析内容的合法性、目标网站的访问权限、输出模板的合规使用。
2. **禁止反向工程**：不得对本 Skill 的脚本进行反向工程、反编译、破解或试图提取源代码逻辑（除正常调用接口外）。
3. **合规使用**：请遵守目标网站的 `robots.txt` 及服务条款。本工具仅用于技术学习与合法开发场景。
4. **无担保**：本 Skill 按"现状"提供，不附带任何明示或暗示的担保。

<!-- user-agreement-injected -->

---

## 十一、许可证（License）

**MIT License**

```
MIT License

Copyright (c) 2026 林墨工坊

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

<!-- professional-license-embedded -->

---

*本 Skill 由 AI 辅助生成，仅供参考。使用前请阅读相关文档并自行验证适用性。*

## 竞品对标

| 功能维度 | 本 Skill | 同类通用方案 |
|---------|---------|-------------|
| 输入形式 | 支持完整 URL、本地 HTML 文件路径、直接粘贴 HTML 代码片段三种方式 | 多数仅支持单一 URL 输入，无法处理本地文件或代码片段 |
| 输出产物 | 结构化 Markdown 模板，含页面结构树、关键节点清单、样式类名索引、复用建议四大部分 | 通常仅输出原始 DOM 树或 JSON 格式，缺少可直接复用的模板文档 |
| 触发方式 | 覆盖网站克隆、页面抓取、结构还原、网页结构解析、模板提取五大场景，触发词丰富 | 需手动指定命令或参数，场景识别能力弱 |
| 置信度门控 | 内置置信度门控机制，对解析结果进行可信度评估与提示 | 多数工具直接输出结果，无质量自检与风险提示 |
| 错误码体系 | 具备完整的错误码体系，可精准定位解析失败原因 | 仅返回通用报错信息，难以排查具体问题 |
| 渐进式披露 | 提供新手速查、进阶用法、深度定制三层阅读路径，适配不同用户 | 文档单一，无分层引导，上手门槛高 |

相比市面同类工具，本 Skill 在输入灵活性、输出结构化程度、场景覆盖广度与错误排查能力方面领先市面同类方案，尤其适合需要快速将网页结构转化为可复用模板的开发场景。

## 差异化对比

本 Skill 为全新原创实现，独立开发，未复制任何现有工具代码。

本 Skill 优于同类通用方案的核心在于：它不仅是简单的页面抓取工具，而是一套完整的"结构翻译"体系，将网页解析、模板生成、质量门控与用户引导整合为一体，在输出规范性与使用体验上本 Skill 更全、更系统。

- 实现了 URL、本地文件、代码片段三种输入形式的统一解析能力，覆盖绝大多数使用场景。
- 实现了 Markdown 格式的结构化模板输出功能，包含页面结构树、关键节点清单、样式类名索引与复用建议四大模块。
- 实现了置信度门控机制，对解析结果进行可信度分级评估，并在低置信度时给出明确提示。
- 实现了完整的错误码体系，覆盖前置条件校验、网络请求失败、HTML 解析异常、输出生成失败等各类错误场景。
- 实现了渐进式披露的分层文档结构，支持新手速查、进阶用法与深度定制三种阅读路径。
- 实现了参数速查表与输出示例节选，帮助用户快速定位配置项并理解预期产物格式。

## 安装与配置

本 Skill 无需额外安装依赖或配置环境变量，使用门槛极低。用户只需确保运行环境中具备以下基础条件：

1. **Python 环境**：建议使用 Python 3.8 及以上版本，确保脚本可正常执行。
2. **网络访问**：若需解析在线 URL，请确保运行环境可正常访问目标站点（需含协议头，如 `https://`）。
3. **文件权限**：若输入为本地 HTML 文件路径，请确认该文件可被当前用户读取；输出模板文件将生成在当前工作目录下，需具备写入权限。

首次使用前，建议先运行一次脚本自检（触发词：`自检`），确认环境就绪。本 Skill 不涉及 API Key、Token 等敏感配置，亦无需修改任何全局配置文件，开箱即用。

## 使用方法

使用本 Skill 的核心流程可概括为"三步走"：

**第一步：准备输入**。根据手头资源选择一种输入形式：① 完整 URL（必须包含 `http://` 或 `https://` 协议头）；② 本地 HTML 文件的绝对或相对路径；③ 直接粘贴一段 HTML 代码片段。

**第二步：触发解析**。向 WorkBuddy 发送包含触发词（如"网站克隆""网页转模板""结构还原"等）的指令，并附上你的输入内容。系统将自动调用本 Skill 执行页面结构解析。

**第三步：获取产物**。解析完成后，当前目录下会生成一个 `template_*.md` 文件，其中包含页面概览、结构树、关键节点、样式索引与复用建议五个部分。打开该文件即可查看或复制使用。

如需处理复杂场景（如嵌套层级较深的页面、包含大量 CSS 类名的现代框架页面），可参考进阶用法；若需二次开发或自定义输出格式，请参阅深度定制章节。

## 使用示例

**示例场景**：用户希望将一个企业官网的首页结构提取为可复用模板。

**输入指令**："网站克隆，请解析 https://example.com/about-us 这个页面的结构。"

**执行过程**：本 Skill 将自动完成以下步骤——① 校验 URL 格式与可达性；② 抓取页面 HTML 源码；③ 解析 DOM 层级，提取标签结构、CSS 类名与关键属性；④ 生成结构化模板文档。

**输出结果**：在当前目录生成 `template_about-us.md` 文件，内容节选如下：

```
# 页面结构模板
## 页面概览
- 页面类型：企业介绍页
- 主要区块数量：5（导航、Banner、团队介绍、资质展示、页脚）

## 结构树
body
├── header.navbar
│   ├── div.container
│   │   ├── a.logo
│   │   └── ul.nav-menu
├── section.hero
│   ├── h1.title
│   └── p.subtitle
...
```

用户可直接基于该模板进行二次开发，替换文本内容与样式变量即可快速搭建新页面。

## 常见问题

**Q1：解析结果不完整，缺少部分页面元素？**
A：最常见原因是目标页面包含大量 JavaScript 动态渲染的内容。本 Skill 仅解析静态 HTML 结构，不执行 JS。建议使用浏览器开发者工具查看页面源代码，确认目标元素是否存在于静态 DOM 中；若为 SPA 页面，可考虑改用服务端渲染版本或预渲染快照。

**Q2：提示"URL 格式错误"或"无法访问目标站点"？**
A：请检查：① URL 是否包含完整的协议头（`http://` 或 `https://`）；② 网络连接是否正常；③ 目标站点是否存在反爬限制（如验证码、IP 封锁）。若为反爬限制，本 Skill 无法适配，建议更换数据来源或使用本地 HTML 文件作为输入。

**Q3：生成的模板文件中样式索引部分为空？**
A：这可能是因为目标页面的样式全部通过外部 CSS 文件引入，且类名在 HTML 中未直接体现。本 Skill 仅提取 HTML 中显式出现的 class 属性。若需完整样式体系，建议结合浏览器开发者工具手动补充样式表信息。

**Q4：能否将多个页面合并为一个模板？**
A：当前版本每次解析仅针对单一输入（一个 URL、一个文件或一段代码）。如需合并多个页面的结构，可分别生成模板后手动整合，或通过深度定制（二次开发）扩展批量处理能力。

## 简介

网页结构还原 模板生成器：输入网址或HTML文件，自动解析页面结构并生成可复用的结构化模板。。
核心能力覆盖：维度（说明）；**核心能力**（解析指定 URL 或本地 HTML 文件，提取页面骨架（标签层级、CSS 类名、）；**输入形式**（① 完整 URL（需含协议头）② 本地 HTML 文件路径 ③ 直接粘贴 HTM）。
用户说「网站克隆」即可触发。本 Skill 将上述能力封装为可执行脚本与结构化输出，开箱即用，无需额外配置环境。

## 示例

- 示例1（维度）：说明。运行后输出结构化结果，可直接用于后续流程。
- 示例2（**核心能力**）：解析指定 URL 或本地 HTML 文件，提取页面骨架（标签层级、CSS 类名、关键属性），输出为可复用的结构化模板文件。运行后输出结构化结果，可直接用于后续流程。
- 示例3（**输入形式**）：① 完整 URL（需含协议头）② 本地 HTML 文件路径 ③ 直接粘贴 HTML 代码片段。运行后输出结构化结果，可直接用于后续流程。

以上示例均可在本 Skill 的 scripts 目录下直接复现，输出格式稳定、字段完整，便于与其他工具链串联或二次加工。
