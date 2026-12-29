---
name: windows-software-setup
display_name: Windows软件安装与配置
display_name_en: Windows Software Setup
description: 在 Windows 上安装、配置、验证桌面软件时使用本 skill —— 覆盖 winget 安装、官方安装包静默参数、安装位置决策、IDE 插件安装、编辑器配置文件与装后验证；也覆盖"清理/卸载残留"前必须执行的删除审计流程。触发场景：帮我装个 X、下载安装 X、装到 D 盘、C 盘要满了、配置好 X 开发环境、把 X 接进 VS Code、接入 AI 助手、清理 X 的残留，以及任何涉及 winget、安装包参数、VS Code 扩展、settings.json 的任务。
description_zh: 一套可复现的 Windows 软件安装与配置流程——探测环境、选安装通道、定安装位置、安装、装 IDE 插件、写配置文件、三层验证；并内置删除/卸载前必须执行的安全审计规程，避免误删用户数据。
description_en: A reproducible workflow for installing, configuring and verifying desktop software on Windows, covering environment probing, install-channel selection, install-location decisions, installation, IDE extension setup, config file writing and three-layer verification. It also ships a mandatory pre-delete audit procedure that prevents accidentally deleting user data.
category: developer
version: 1.0.0
author: 王志旭
agent_created: true
---

# Windows 软件安装与配置

> 文中出现的"本机 / 实测环境"均指编写本 skill 时的测试机器，**不是使用者自己的电脑**。

## 调用前置：先说明，再询问，最后动手

**被本 skill 触发后，不要立刻执行任何命令。** 按下面三步开场。

### 第 1 步 · 先用一两句话说清这套流程要干什么

> 我按这套 Windows 软件安装流程来办：**探测环境 → 选通道 → 定安装位置 → 安装 → 装插件 → 写配置 → 验证**。
> 特点是装完会实际跑一遍确认能用（不靠命令输出判断成功）；涉及删除的会先把清单列给你确认。

### 第 2 步 · 只问真正影响执行的问题

不要走流程式地把所有问题都问一遍。**先自己判断哪些能定、哪些定不了，只问剩下的。**

| 要确认的事 | 什么时候问 | 什么时候不问 |
|---|---|---|
| 装哪个 / 哪个版本 | 有多个候选，或版本差异会明显影响体验 | 用户已指定；只有一个合理选择 |
| **装到哪个盘** | 通道支持自定义位置 **且**（软件体积大 或 C 盘余量紧张） | 通道位置固定（如 `winget --scope user`）→ **改为告知，不是提问**（见 Step 2） |
| 装哪些插件 | 插件存在取舍空间 | 用户已列明 |
| 现在装，还是先出方案 | 操作不可逆、或改动面较大 | 低风险小软件 |

**一次最多问 2–3 个。** 能自己查到的答案（如某盘还剩多少空间）先去查，不要拿去问用户。

### 第 3 步 · 给一个默认方案，让用户能一句话放行

> 拿不准的话我按推荐来：装最新稳定版、用户级安装、位置用默认。你回一句"就按你说的"我就开始。

### 反面示范（不要这样开场）

- ❌ 上来直接 `winget install ...`，装完才说"装好了" —— 用户没有叫停的机会
- ❌ 问"你想装到哪？"但当前通道根本不支持自定义位置 —— 这是假选择
- ❌ 一口气抛出七八个问题 —— 用户只会觉得烦

## Overview

在 Windows 上从零完成"安装 → 配置 → 验证"的通用流程（Step 0 → Step 6），配一套不可跳过的验证闭环与危险操作安全规程。任何软件都可套用：开发工具、IDE、运行时、语言包、桌面应用。

五条贯穿始终的判断标准：
- 不靠命令输出来判断成功，靠**实际能跑**。
- 装完必须**回读校验**，不是"命令没报错就算完"。
- **先判断"能不能选"，再决定"要不要问"** —— 尤其安装位置，别给用户假选择。
- 涉及删除，**先扫描列清单再动手**，绝不照字面执行。
- **先说明、再询问、最后动手** —— 不要用"已经装好了"代替"要不要装"。

## 何时使用

- "帮我装个 X" / "下载安装 X" / "帮我把电脑上的 X 装上"
- "装到 D 盘" / "别装 C 盘" / "C 盘要满了"
- "配置好 X 开发环境" / "给 X 配上插件"
- "把 X 接进 VS Code / IDE" / "接入 AI 助手"
- "清理 X 的残留" / "删掉没用的 X"
- 任何涉及 winget、安装包静默参数、`code --install-extension`、`settings.json` 的任务

## 流程（Step 0 → Step 6）

### Step 0 · 探测（不可跳过）

先跑 `scripts/probe_env.ps1` 一次拿到全局画像，再决定怎么装：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/probe_env.ps1 -Names "Visual Studio Code","Python"
```

必须确认的事实：

| 项 | 为什么重要 |
|---|---|
| OS 版本 / 架构 | 决定安装包位数与最低版本要求 |
| winget 是否可用 + 版本 | 决定走哪条安装通道 |
| **目标软件是否已存在** | 装之前不知道已装，会装出两份、PATH 打架 |
| **各盘剩余空间** | 决定安装位置（Step 2）能不能谈 |
| PATH 持久值 | 判断装完后命令能否被找到 |

**真实教训**：目标软件"看起来已装"不等于可用。零字节的商店占位符（`...\WindowsApps\python.exe`）、空壳目录（只有 `Lib`/`include` 没有 `python.exe`）都会骗过直觉判断。必须实际执行 `--version` 看有没有输出。

### Step 1 · 选安装通道

优先级：**winget → 官方安装包静默安装 → 便携版 → 语言包管理器 → 手动 GUI**。

各通道的命令模板与常用 winget ID 见 `references/tool-channels.md`。

通道和安装位置是**耦合**的 —— 选定通道往往就决定了位置能不能改。所以 Step 1 和 Step 2 连着做，不要跳。

### Step 2 · 定安装位置

**先判断"能不能选"，再决定"要不要问"。顺序反了就是给用户假选择。**

| 通道 | 能否指定位置 |
|---|---|
| `winget --scope user` | ❌ 不能，固定 `%LOCALAPPDATA%\Programs\` |
| `winget --scope machine` + `--location` | ⚠️ 仅当包声明支持，否则**静默忽略**（最坑的一点） |
| 官方安装包 Inno / NSIS / MSI | ✅ 各自有静默参数 |
| 便携版 / conda / venv | ✅ 位置就是你解压或创建的地方 |

完整参数表见 `references/tool-channels.md` 的「安装位置」一节。

**必须问用户的情况**：

- 软件体积大（>500 MB）
- 用户 C 盘余量紧张（看 Step 0 的磁盘输出）
- 用户此前把软件装在非系统盘（比如桌面被重定向到 D 盘、或已有软件装在 D 盘 —— 这类用户通常在意）
- 需要多版本并存

**可以不问的情况**：小而标准的工具；用户级安装且位置本就固定；用户已明确说过"你定"。

**不能选的时候要直说，不要含糊过去**：

> "这个走用户级安装，位置固定在 `C:\Users\<用户>\AppData\Local\Programs\<软件>`，改不了。要装到 D 盘得改用机器级安装（要管理员），或者手动跑官方安装包加 `/DIR=`。你选哪个？"

**不要主动劝人装到非系统盘。** 很多开发工具链装到非系统盘会引入路径解析、权限、自动更新问题。给建议，让用户决定；用户坚持就照做，同时把风险讲明。

**顺带**：想让以后所有软件默认装到别的盘，改「设置 → 系统 → 存储 → 高级存储设置 → 新内容的保存位置」。这是系统级改动，先问再做。

**复核**：`--location` 之后必须确认真的生效。

```powershell
Test-Path "<你以为的路径>"     # 以实际文件为准，不要相信 --location 没报错
```

### Step 3 · 安装

winget 用户级安装模板（免管理员、静默、免交互）：

```powershell
winget install --id <Id> --scope user --accept-package-agreements --accept-source-agreements --disable-interactivity --silent
```

不支持 `--scope user` 的包退回默认（可能要 UAC 提权）。**记录退出码**，并把输出重定向到文件后再读（见 `references/windows-pitfalls.md`）。

### Step 4 · 装扩展 / 插件（IDE 类软件）

```powershell
code --install-extension <publisher.name> --force
code --list-extensions --show-versions   # 回读确认
```

**同类工具只留一个**。装第二个功能重叠的扩展之前先停一下：三者争抢同一个 code action（如 `editor.codeActionsOnSave`）会导致保存时弹选择框。宁可少装，并且主动向用户解释取舍理由。

### Step 5 · 落配置文件

- 文件存在就 **Read 后合并**，不要整体覆盖 —— 用户可能已有配置。
- VS Code 的 `settings.json` 是 JSONC，允许注释。
- 改完必须回读校验：剥掉 `//` 注释后做一次 JSON parse，确认语法通过。

VS Code 用户配置路径：`%APPDATA%\Code\User\settings.json`

### Step 6 · 验证闭环

三个层次，逐层确认：

1. **文件层** — `Test-Path` 目标可执行文件
2. **版本层** — `--version` 拿到真实版本号
3. **功能层** — 跑一个最小可运行示例，看输出正常

再补两条环境收尾：

- **PATH 是进程级快照**。安装后当前会话看不到新 PATH，别据此判断失败。读持久值：
  ```powershell
  [Environment]::GetEnvironmentVariable("Path","User")
  ```
- 让用户**新开一个终端**，或在脚本里直接用绝对路径调用 exe。

## 危险操作安全规程（删除 / 卸载 / 清理）

用户说"删掉没用的东西"**不等于**可以直接删。固定动作顺序：

1. **全盘扫描**并列出清单 —— 每一项的真实性质、大小、所属
2. **判断归属** —— 尤其注意"看起来是垃圾、里面却有用户文件"的目录
3. **备份并校验** —— 复制后用 SHA256 逐个比对，确认 0 缺失
4. **给出清单，等明确确认** —— 列清受影响路径与风险
5. **走回收站删除**，分批执行，每批后验证
6. **被拒绝就停** —— 不重试、不换等价方案

判断"某目录是否可删"的硬性检查：

```powershell
# 目录内是否存在用户后建的文件（晚于软件安装时间）
Get-ChildItem $dir -Recurse -File -Force |
  Where-Object { $_.LastWriteTime -gt (Get-Date "2024-01-01") }
```

结果非空 → **不能整体删**，必须逐个确认。

会被误判成"垃圾"但**绝对不能删**的对象：

| 对象 | 真相 |
|---|---|
| 卸载后残留目录 | 可能混着用户自己写的文件（实测遇到过：卸载后的 `Python310` 目录里躺着用户自己写的 10 个脚本） |
| 0 字节的 `WindowsApps\*.exe` | 系统托管的应用执行别名，不是真文件，只能在"设置 → 应用执行别名"里关 |
| MSIX / Appx 包目录只有清单文件 | 稀疏包属正常形态，安装器注册的组件，删了会破坏 shell 集成 |
| `Anaconda` / 带桌面快捷方式指向的运行时 | 先查快捷方式真实目标，多半"看着老其实还在用" |
| `conda pkgs` / npm cache / pip cache | 这才是真缓存，可清，但要走各自官方命令（`conda clean`） |

完整规程与真实案例见 `references/safe-cleanup.md`。

## 把软件"接入"某个 IDE

以接入 AI 助手类插件为例的标准动作：

1. **查官方文档拿准确扩展 ID** —— 不要猜、不要信二手博客。腾讯系官方文档在 `cloud.tencent.cn/document`。
2. 核对**最低 IDE 版本要求**是否满足。
3. `code --install-extension <id> --force` 安装。
4. **核验扩展真实可用**：读扩展目录下的 `package.json`，确认 `main` 入口文件存在、`engines.vscode` 兼容、`activationEvents`、活动栏视图容器、命令清单、关键默认值。
5. 需要登录的插件（扫码/SSO）**交给用户本人完成**，不要代做，也不要因此启动 GUI 程序。

## Windows 执行硬性坑（摘要）

详细命令与替代方案见 `references/windows-pitfalls.md`。

- PowerShell 工具常**不回传 stdout** → 一律 `Out-File $env:TEMP\xxx.txt -Encoding utf8` 后用 Read 读
- winget / `code.cmd` 输出含控制字符与 `DEP0169 url.parse` 警告 → 重定向后文件可能被判为 binary，需按正则过滤
- `winget --location` **不支持时静默忽略**，必须用 `Test-Path` 复核真实位置
- 日志里中文乱码 = 控制台代码页问题，**不代表执行失败**
- `New-Object -ComObject WScript.Shell` 与 `Add-Type` 都可能被安全策略拦截 → 读 `.lnk` 改用字节 + 正则；需要 .NET 能力时改用 Python
- 删除走安全删除（回收站）；**批量删除会弹授权，被拒后不要重试**
- `.ps1` 脚本**只用 ASCII** —— PowerShell 5.1 对无 BOM 的 .ps1 按 GBK 解码，中文注释会破坏语法
- 不要用 `Start-Process` / `cmd /c start` 启动 GUI 程序，除非用户明确要求
- Bash 工具在部分环境不可用（shim 报 `dirname: command not found`）→ 统一用 PowerShell

## 实战案例

`references/case-vscode-python.md` —— 一次完整实测记录：装 VS Code → 探测出"无可用现代 Python" → 装 Python 3.12 → 装 7 个 Python 扩展（含一次同类工具取舍）→ 写 settings.json → 接入 AI 助手插件。含确切命令、真实输出、安装位置的实际处理方式、踩过的坑。（个人与机器信息已脱敏）

## Resources

- `scripts/probe_env.ps1` —— 通用环境探测脚本（只读，可传多个软件关键字；含各盘余量与默认安装位置）
- `references/tool-channels.md` —— 安装通道选择、命令模板、常用 winget ID、**安装位置能力对照**
- `references/windows-pitfalls.md` —— Windows 执行坑与替代方案
- `references/safe-cleanup.md` —— 删除/清理的完整安全规程
- `references/case-vscode-python.md` —— 完整实战案例
