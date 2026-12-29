# 实战案例：VS Code + Python 开发环境 + 接入 CodeBuddy

本文来自一次真实执行记录（Windows 11 家庭版 64 位，2026-09）。个人与机器信息已脱敏，作为完整流程（Step 0 → Step 6）的样板。

---

## Step 0 · 探测（发现了关键问题）

```powershell
# OS
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, OSArchitecture
# → Windows 11 家庭版 中文版 / 10.0.26200 / 64 位

# winget
winget --version      # → v1.29.380  可用

# 目标软件是否已存在（多路径试探）
foreach ($p in @(
  "$env:LOCALAPPDATA\Programs\Microsoft VS Code\Code.exe",
  "$env:ProgramFiles\Microsoft VS Code\Code.exe")) { "$p -> $(Test-Path $p)" }
# → 全部 False，未安装
```

**探测出的关键问题**：该环境**没有可用的现代 Python**。

| 探测到的东西 | 真相 |
|---|---|
| PATH 里的 `...\WindowsApps\python.exe` | 0 字节应用执行别名，执行**无任何输出** |
| `...\Programs\Python\Python310` | **没有 `python.exe`**，是卸载残留目录 |
| `D:\anaconda\python.exe` | 唯一真能跑的，但是 **Python 3.7.0（2018 年，已 EOL）** |
| `py` 启动器 | 不存在 |

**结论**：如果直接按"装 VS Code + 配 Python 插件"办，最后会得到一个**没有解释器可用**的 VS Code。所以必须先装 Python —— 这一步是探测阶段发现的，不是执行阶段才踩到的。

> 提炼成通用规则：**"目录存在"≠"软件可用"**。判断已安装必须执行 `--version` 看有没有真输出。

探测同时拿到了后续要用的事实：该机器有 D 盘（Anaconda 装在 `D:\anaconda`）、系统盘余量约 115 GB、桌面被重定向到了 D 盘。

---

## Step 1–3 · 选通道 + 定位置 + 安装

### 选通道

两个包 winget 都有，直接走通道 A：

```powershell
# VS Code（用户级，免管理员）
winget install --id Microsoft.VisualStudioCode --scope user `
  --accept-package-agreements --accept-source-agreements `
  --disable-interactivity --silent
# → 1.138.0，路径 C:\Users\<u>\AppData\Local\Programs\Microsoft VS Code

# Python 3.12（先和用户确认版本选择，因为该环境只有 Anaconda 3.7）
winget install --id Python.Python.3.12 --scope user `
  --accept-package-agreements --accept-source-agreements `
  --disable-interactivity --silent
# → 3.12.10，pip 25.0.1
#    C:\Users\<u>\AppData\Local\Programs\Python\Python312\python.exe
```

用户 PATH 被自动追加了 `Python312\`、`Python312\Scripts\`、`Python\Launcher\` 和 VS Code `bin`。

### 安装位置的实际处理

两个包都走 `--scope user`（`D:\anaconda` 是用户的历史环境，不能动；用户级安装又免管理员、失败面最小）。

**关键：用户级安装的位置固定在 `%LOCALAPPDATA%\Programs\`，`--location` 会被静默忽略。**

所以这里**不能**问"你想装到哪" —— 那是给用户假选择。正确做法是直接告知：

> "这两个都走用户级安装，位置固定在 `C:\Users\<u>\AppData\Local\Programs\` 下，改不了。
> 要装到 D 盘得改用机器级安装（需要管理员），或者下载官方安装包加 `/DIR=`。就这样装？"

判断依据来自 Step 0 的探测：`D:` 确实存在，但 C 盘还有约 115 GB 余量，**空间并不吃紧**。所以既没有理由主动劝用户挪到 D 盘，挪过去反而会给 IDE 和工具链带来路径解析、权限、自动更新的麻烦。

> 通用规则：**先判断"能不能选"，再决定"要不要问"**。能选且值得选才问；不能选就直说固定位置。

---

## Step 4 · 安装扩展

先规划再装。Python 开发所需 + 主动做的一次取舍：

```powershell
$code = "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd"
@("ms-python.python","ms-python.vscode-pylance","ms-python.debugpy",
  "charliermarsh.ruff","njpwerner.autodocstring","kevinrose.vsc-python-indent") |
  ForEach-Object { & $code --install-extension $_ --force }
```

**取舍过程**（可复用的判断）：最初按惯例装了 `ms-python.black-formatter` 和 `ms-python.isort`，随后发现：

- Ruff **已经覆盖**格式化 + 静态检查 + 导入整理三件事
- Ruff 扩展**自带二进制**，不需要 pip 安装；Black 扩展需要环境里有 `black`
- 三者并存会抢 `editor.codeActionsOnSave` 的**同一个 code action** → 保存时弹选择框

→ 卸载 `ms-python.isort` 和 `ms-python.black-formatter`，只留 Ruff。

> 通用规则：**同类工具只留一个**，并把取舍理由告诉用户。已经装了功能重叠的扩展，要主动清理而不是留着。

已自动带入的依赖：`ms-python.vscode-python-envs`（Python 扩展的依赖）。
另外 VS Code 首次启动时按系统区域自动装了 `ms-ceintl.vscode-language-pack-zh-hans`（中文界面）。

---

## Step 5 · 写配置

路径：`%APPDATA%\Code\User\settings.json`（不存在则新建；存在则**合并**）

```json
{
  "python.defaultInterpreterPath": "C:\\Users\\<u>\\AppData\\Local\\Programs\\Python\\Python312\\python.exe",
  "python.languageServer": "Pylance",
  "python.terminal.activateEnvironment": true,
  "python.analysis.typeCheckingMode": "basic",
  "python.analysis.autoImportCompletions": true,
  "python.analysis.inlayHints.functionReturnTypes": true,
  "ruff.lineLength": 88,
  "ruff.organizeImports": true,
  "ruff.fixAll": true,
  "[python]": {
    "editor.defaultFormatter": "charliermarsh.ruff",
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
      "source.organizeImports.ruff": "explicit",
      "source.fixAll.ruff": "explicit"
    },
    "editor.rulers": [88],
    "editor.tabSize": 4,
    "editor.detectIndentation": false
  },
  "files.autoSave": "afterDelay",
  "files.trimTrailingWhitespace": true,
  "files.insertFinalNewline": true,
  "files.encoding": "utf8"
}
```

要点：
- 用 `.ruff` 后缀的**具体** code action ID（`source.fixAll.ruff`）而不是泛化的 `source.fixAll`，避免多扩展歧义
- JSONC 允许注释，但校验时必须先剥注释

---

## Step 6 · 验证

```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"

# 1. 文件层 + 版本层
Test-Path $py                       # → True
& $py --version                     # → Python 3.12.10
& $py -m pip --version              # → pip 25.0.1

# 2. 功能层：真的跑一个脚本
& $py .\hello.py                    # → 正常输出

# 3. 配置语法回读校验（剥注释后 parse）
#    结果 → JSON OK, keys = 31；interpreter / formatter 取值正确

# 4. 扩展回读
& $code --list-extensions --show-versions
```

PATH 检查要用**持久值**，因为当前会话是旧快照：

```powershell
[Environment]::GetEnvironmentVariable("Path","User") -like "*Python312*"   # → True
```

---

## 追加：桌面快捷方式

**现象**：用户说"桌面没看到 VS Code 快捷方式"。

**原因**：VS Code **用户级安装只建开始菜单项，不建桌面快捷方式**。

**解决**：找到开始菜单的 `.lnk` 复制到桌面（不要用 COM，见 `windows-pitfalls.md`）。

```powershell
Copy-Item -LiteralPath "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Visual Studio Code\Visual Studio Code.lnk" `
  -Destination "$([Environment]::GetFolderPath('Desktop'))\Visual Studio Code.lnk" -Force
```

注意：**该机器桌面被重定向到了 D 盘**，不要往 `%USERPROFILE%\Desktop` 找。

---

## 追加：接入 CodeBuddy（AI 助手插件）

1. **官方文档拿准确 ID**：WorkBuddy 官网文档（`workbuddy.cn/docs`）**没有** VS Code 集成章节；真在腾讯云文档 `cloud.tencent.cn/document/product/1831/137453`。官方"一键安装"链接形如 `vscode:extension/Tencent-Cloud.coding-copilot`。
2. 核对最低版本：**VS Code ≥ 1.82**（实测 1.138.0 ✓）。
3. 安装：

```powershell
& $code --install-extension Tencent-Cloud.coding-copilot --force
# → v4.12.38765564
```

4. **核验扩展真实可用**（读扩展目录的 `package.json`）：

```powershell
$p = "C:\Users\<u>\.vscode\extensions\tencent-cloud.coding-copilot-4.12.38765564\package.json"
$j = Get-Content $p -Raw -Encoding utf8 | ConvertFrom-Json
$j.name                                  # coding-copilot
Test-Path (Join-Path (Split-Path $p) $j.main)   # main 入口存在 → True
$j.engines.vscode                        # ^1.70.2（兼容）
$j.activationEvents                      # * → 启动即激活
$j.contributes.viewsContainers           # 活动栏 CodeBuddy 图标
$j.contributes.commands.Count            # 36 个命令
```

关键默认值都在期望状态：自动补全 / Next Edit / inline chat / 联网搜索 / LSP 均为 True，`autoRun=False`（不自动执行命令），`commitMessageLanguage=zh_CN`。

5. **登录交给用户**。官方走微信扫码 / 手机号，无法代做；也不要因此替他启动 GUI。

---

## 本案例提炼出的通用检查清单

- [ ] 探测过：OS / winget / **目标软件是否真的可用**（不只是目录存在）/ 各盘余量 / PATH
- [ ] 通道选择有理由（winget 优先，用户级优先）
- [ ] **安装位置已判定**：能指定就问用户，不能指定就明确告知固定位置 —— 不要给假选择
- [ ] 安装命令用了静默 + 免交互参数，退出码有记录
- [ ] 需要改位置时，用 `Test-Path` 复核真实落点（`--location` 可能被静默忽略）
- [ ] 扩展做过去重，向用户说明了取舍
- [ ] 配置文件是**合并**写入，且回读校验过语法
- [ ] 三层验证都做了：文件 / 版本 / 功能
- [ ] PATH 用持久值确认，并提醒用户开新终端
- [ ] 需要人工登录/扫码的步骤已明确交接，没有代做
