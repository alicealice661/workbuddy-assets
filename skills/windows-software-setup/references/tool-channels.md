# 安装通道与命令模板

## 通道决策树

```
目标软件需要安装吗？
├─ 已在 winget 收录（先 winget search 确认）
│   └─> 通道 A：winget          ★ 首选，能免管理员就免
├─ winget 没收录，但有官方安装包
│   └─> 通道 B：官方安装包静默安装
├─ 只想用、不想装（或 postinstall 解压在本机失败）
│   └─> 通道 C：便携版 / 绿色版
├─ 是语言生态里的库或 CLI
│   └─> 通道 D：npm / pip / cargo
└─ 以上都不行
    └─> 通道 E：交给用户手动点 GUI 安装
```

---

## 通道 A · winget

```powershell
# 1. 搜索，确认包 ID（不要凭记忆写 ID）
winget search <关键字>

# 2. 看详情：确认版本、支持的 scope、安装类型
winget show --id <Id>

# 3. 安装 —— 用户级、静默、免交互
winget install --id <Id> --scope user `
  --accept-package-agreements --accept-source-agreements `
  --disable-interactivity --silent

# 4. 回读验证（不要靠安装命令的输出判断成败）
winget list --id <Id>
```

要点：

- `--scope user` 装到用户目录，**免管理员**，失败面最小。包不支持时退回默认（可能触发 UAC）。
- `--disable-interactivity` 关掉进度条，否则输出里全是控制字符。
- winget 输出常含 `[DEP0169] url.parse` 弃用警告，那是噪音，不代表失败。
- 卸载：`winget uninstall --id <Id>`（同样优先加 `--scope user`）。

### 常用 winget ID

| 软件 | ID |
|---|---|
| Visual Studio Code | `Microsoft.VisualStudioCode` |
| Python 3.12 | `Python.Python.3.12` |
| Python 3.13 | `Python.Python.3.13` |
| Git | `Git.Git` |
| Node.js LTS | `OpenJS.NodeJS.LTS` |
| 7-Zip | `7zip.7zip` |
| Windows Terminal | `Microsoft.WindowsTerminal` |
| PowerToys | `Microsoft.PowerToys` |
| VLC | `VideoLAN.VLC` |
| Everything | `voidtools.Everything` |

找不到 ID 时用 `winget search`，不要猜。

---

## 通道 B · 官方安装包静默安装

按安装器类型选参数：

| 安装器类型 | 静默参数 |
|---|---|
| Inno Setup（VS Code 等） | `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-` |
| NSIS | `/S` |
| MSI | `msiexec /i "<pkg>.msi" /qn /norestart` |
| InstallShield | `/s /v"/qn"` |

下载：

```powershell
# 优先 curl.exe（Windows 10+ 自带），比 Invoke-WebRequest 稳、有进度
curl.exe -L -o "$env:TEMP\pkg.exe" "https://example.com/pkg.exe"

# 校验大小/哈希，避免拿到错误页
Get-Item "$env:TEMP\pkg.exe" | Select-Object Name, Length
Get-FileHash "$env:TEMP\pkg.exe" -Algorithm SHA256
```

---

## 通道 C · 便携版 / 绿色版

解压即用，不写注册表。适合：

- 不想动系统的场景
- **npm 包 postinstall 解压在本机失败的兜底**（见 `windows-pitfalls.md`）

```powershell
# 手动下载 + 解压（绕过出问题的 postinstall）
# 用 Python 的 urllib + zipfile 比系统 tar 可靠
```

装完需要手动把目录加进 PATH（用户级）：

```powershell
$u = [Environment]::GetEnvironmentVariable("Path","User")
if ($u -notlike "*<新目录>*") {
    [Environment]::SetEnvironmentVariable("Path", "$u;<新目录>", "User")
}
```

---

## 通道 D · 语言包管理器

```powershell
# npm —— 本机必须加 --ignore-scripts（postinstall 解压会失败）
npm install -g <pkg> --ignore-scripts

# pip —— 用户级或 venv，不要污染全局
pip install --user <pkg>
# 或
<python.exe> -m venv <dir>

# cargo
cargo install <crate>
```

---

## 通道 E · 手动 GUI 安装

最后手段。把下载链接和要点给用户，让他自己点。**不要替他启动 GUI 安装程序。**

---

## IDE 扩展安装（独立于上面的通道）

```powershell
# VS Code
code --install-extension <publisher.name> --force
code --list-extensions --show-versions      # 回读确认

# 先查扩展是否存在 / 拿准确 ID
# 从官方文档拿，不要猜；VS Code 扩展 ID 形如 Tencent-Cloud.coding-copilot
```

**同类工具只留一个**。装第二个功能重叠的扩展前先查它和其他扩展是否抢同一个 code action：

| 功能 | 常见候选 | 冲突点 |
|---|---|---|
| Python 格式化 | Ruff / Black / autopep8 | `editor.defaultFormatter` |
| 导入整理 | Ruff / isort | `source.organizeImports` |
| 语法检查 | Ruff / flake8 / pylint | 重复报错 |

结论：装了 Ruff 就不必再装 Black + isort（Ruff 覆盖两者，且自带二进制无需 pip 安装）。多装会导致保存时弹选择框。

JetBrains 系：走插件市场搜索，或用 "Install Plugin from Disk" 装下载好的包。

---

## 安装位置（各通道能力对照）

**核心事实：`winget --location` 只在包明确支持时才生效，不支持时会静默忽略 —— 不报错，你以为装到 D 盘了，其实还在 C 盘。**

所以 `--location` 之后**必须复核真实位置**：

```powershell
winget show --id <Id>          # 关注 Installer Type、是否声明支持自定义位置
winget list --id <Id>          # 装完看注册信息
Test-Path "<你以为的路径>"      # 以实际文件为准
```

### 各通道指定位置的方法

| 通道 | 能否指定 | 方式 / 备注 |
|---|---|---|
| `winget --scope user` | ❌ 不能 | 固定 `%LOCALAPPDATA%\Programs\<软件>`，与 `--location` 互斥 |
| `winget --scope machine --location <dir>` | ⚠️ 视包而定 | MSI / portable 类常支持；Inno、NSIS 打包的多数**不支持且静默忽略** |
| Inno Setup（VS Code 官方包等） | ✅ | `/DIR="D:\Apps\Foo"`，配合 `/VERYSILENT` |
| NSIS | ✅ | `/D=D:\Apps\Foo` —— **必须是最后一个参数**，且**路径不能带引号**（含空格基本无解） |
| MSI | ✅ | `INSTALLDIR="D:\Apps\Foo"` 或 `TARGETDIR=`，属性名按包而异 |
| 便携版 | ✅ | 解压目录即安装目录；记得把该目录加进 PATH |
| conda 环境 | ✅ | `conda create -p D:\envs\foo python=3.12`（`-p` 全路径，`-n` 才是默认 envs 下） |
| Python venv | ✅ | `python -m venv D:\venvs\foo` |
| npm 全局 | ✅ | `npm config set prefix "D:\node"` —— 改全局配置，影响以后所有 `-g` |
| pip | ⚠️ | 一般不改位置，直接用 venv；非要改用 `--target` |

### 系统级默认位置

不想逐个软件改，而是改往后所有安装的默认盘：

「设置 → 系统 → 存储 → 高级存储设置 → 新内容的保存位置」

- 影响新安装的 Store 应用与部分新内容
- **不影响** winget 用户级安装（仍进 `%LOCALAPPDATA%`）
- 属于系统级改动，**先问用户再做**

### 该不该装到非系统盘

**倾向留在系统盘**：IDE、开发工具链、会被自动更新的软件 —— 装到非系统盘常引发路径解析、权限、自动更新失败。

**可以放其他盘**：体积大的独立软件、数据与缓存、可移植工具、conda/venv 环境、模型与数据集。

给建议但不替用户决定。用户坚持装 D 盘就照做，同时把上述风险讲明。

