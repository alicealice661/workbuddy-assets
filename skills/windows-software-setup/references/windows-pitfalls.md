# Windows 执行坑与替代方案

以下坑位来自一次 Windows 11 家庭版实测（文中"本机"均指该测试机，不是你的电脑），按"现象 → 原因 → 解决"记录。

---

## 1. PowerShell 工具不回传 stdout

**现象**：命令返回只有 `Command completed with exit code 0`，看不到任何输出。

**解决**：脚本里先落盘，再用 Read 工具读文件。

```powershell
$out = "$env:TEMP\check.txt"
$lines = New-Object System.Collections.ArrayList
[void]$lines.Add("结论: " + $someValue)
$lines -join "`r`n" | Out-File $out -Encoding utf8
```

**不要**用 `Write-Output` 指望拿到结果。

补充：不要在 `try{}catch{}` 后面直接接管道写文件（`try{...}catch{...} | Out-File ...` 会导致整个脚本解析失败、什么都不执行）。用 ArrayList 收集行、最后一次输出。

---

## 2. 输出含控制字符 / 弃用警告

**现象**：重定向后的文件被判为 binary（Read 报 "Cannot display content of binary file"），或夹杂大量报错噪音。

**原因**：winget 的进度条、`code.cmd` 的 `(node:xxxx) [DEP0169] DeprecationWarning: url.parse()`。

**解决**：读之前按正则过滤噪音行。

```powershell
& code --install-extension <id> --force 2>&1 |
  Where-Object { $_ -notmatch "DEP0169|url.parse|CategoryInfo|FullyQualifiedErrorId|trace-deprecation|所在位置|^\s*\+|^\s*$" }
```

---

## 3. 日志里中文乱码 ≠ 执行失败

**现象**：`Out-File ... -Encoding utf8` 后用 Read 读，看到 `鐜嬪織鏃` 这种乱码。

**原因**：控制台代码页（GBK）与 UTF-8 的转换问题，只影响日志呈现。

**判断依据**：看**退出码**和**目标文件是否真的生成**，不要看乱码。

**缓解**：需要精确证据时，用 `ConvertTo-Json` 输出并读 JSON，或只输出 ASCII 内容（路径里的中文用户名仍会乱，但结构清晰）。

---

## 4. COM 对象被安全策略拦截

**现象**：
```
Command blocked for security: COM object instantiation can run arbitrary code (e.g. WScript.Shell)
```

**影响**：`New-Object -ComObject WScript.Shell` 无法用来读写快捷方式 `.lnk`。

**替代方案**：直接读 `.lnk` 原始字节，用正则提取路径字符串。

```powershell
function LnkStrings($p) {
  if (-not (Test-Path $p)) { return "missing" }
  $b = [System.IO.File]::ReadAllBytes($p)
  $a = [System.Text.Encoding]::ASCII.GetString($b)
  [regex]::Matches($a, "[\x20-\x7E]{4,140}") |
    ForEach-Object { $_.Value } |
    Where-Object { $_ -match "\.exe|\.ico|Program|:" }
}
```

**创建快捷方式的替代方案**：不要自己构造 `.lnk` 二进制。找一个已存在的快捷方式（如开始菜单里的）直接 `Copy-Item` 到目标位置。

```powershell
# VS Code 用户级安装只建开始菜单项，不建桌面快捷方式
Copy-Item -LiteralPath "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Visual Studio Code\Visual Studio Code.lnk" `
          -Destination "$([Environment]::GetFolderPath('Desktop'))\Visual Studio Code.lnk" -Force
```

---

## 5. PATH 是进程级快照

**现象**：装完软件后 `where.exe <cmd>` 找不到，以为装失败了。

**原因**：当前 shell 的环境变量是启动那一刻的快照，安装器改的是注册表。

**解决**：读持久值判断，或直接用绝对路径。

```powershell
[Environment]::GetEnvironmentVariable("Path","User")     # 持久值
[Environment]::GetEnvironmentVariable("Path","Machine")
```

用绝对路径调用可执行文件时，`.exe` 路径最可靠。

---

## 6. 0 字节的 App Execution Alias 会骗人

**现象**：`Get-Command python` 能找到 `...\Microsoft\WindowsApps\python.exe`，但执行后**没有任何输出**。

**原因**：那是应用执行别名（App Execution Alias），0 字节的占位符。对应的商店应用没装时，它就是个哑弹。

**识别**：

```powershell
$stub = "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe"
(Get-Item $stub).Length      # 0
(Get-Item $stub).LinkTarget  # 空
```

**处理**：**不要删它**（系统托管）。真实软件装好后 PATH 顺序会让真身优先；要彻底关掉只能在"设置 → 应用 → 高级应用设置 → 应用执行别名"里关。

---

## 7. 空壳目录 / 残留目录看起来像"已安装"

**现象**：`...\Programs\Python\Python310` 存在，但里面**没有 `python.exe`**，只剩 `Lib` / `include` 和用户自己的文件。

**教训**：判断"是否已安装"必须看**可执行文件是否存在**，不是看目录是否存在。

---

## 8. npm postinstall 解压在本机失败

**现象**：`npm install -g <pkg>` 的 postinstall 子进程找不到系统解压命令；MSYS 版 `tar` 会把 `C:\...` 当成远程主机名，报 `Cannot connect to C: resolve failed`。

**解决**：

```powershell
npm install -g <pkg> --ignore-scripts
# 再用 Python 的 urllib + zipfile 手动下载并解压二进制
```

另外：Python 子进程 spawn 无扩展名命令时**只认 `.exe`**，而 npm 全局 bin 目录通常只有 `.cmd`/sh 垫片 → 把真实 `.exe` 复制到该 bin 目录。

---

## 9. Bash 工具在本机不可用

**现象**：

```
shell-runtime-bash-env.sh: line 3: dirname: command not found
shell-runtime-bash-env.sh: line 3: cd: null directory
```

**解决**：**统一用 PowerShell 工具**，不要用 Bash。

---

## 10. 安全删除与批量阈值

**现象**：删除被拦下，提示

```
[safe-delete][SAFE_DELETE_FAIL_CLOSED] {"reason":"trash-failed","detail":"genie-trash failed; refusing fallback delete"}
```

或命令整体被拒：

```
SANDBOX EXECUTION REJECTED BY USER - the sandbox blocked this command and the user explicitly denied the permission request.
```

**要点**：

- 删除走**回收站**机制，不是硬删。
- 批量删除会触发授权弹窗（相关阈值：`safeDeleteBulkThreshold` 默认 500）。
- **被拒绝后：不要重试，不要换等价方案**（换工具、换命令、绕路径都不行）。停下来问用户。
- 分批删（每批 ≤10 项），每批后验证，失败立即停。

### 10.1 `trash` 报错但文件其实已经删掉了

**现象**：`Remove-Item` 返回

```
[safe-delete][SAFE_DELETE_FAIL_CLOSED] {"reason":"trash-failed",
 "detail":"Error during a `trash` operation: Unknown { description: \"Some operations were aborted\" }"}
```

**但 `Test-Path` 显示目标已经不存在了。**

**原因**：底层 `trash` 操作完成了移动，却在返回状态时出错。

**处理**：报错后**先用 `Test-Path` 复核**，再决定是否重试。

```powershell
try { Remove-Item -LiteralPath $p -Force -ErrorAction Stop }
catch { "异常: $($_.Exception.Message)" }
"实际是否还在: " + (Test-Path -LiteralPath $p)      # 以这一行为准
```

**不要**看到报错就盲目重试 —— 目标可能已经删了，重试只会产生更多噪音。

同理，`Remove-Item` 在本机**不会**在 trash 失败时降级为硬删（fail-closed），这是保护设计，不要试图绕过。


---

## 11. 不要启动 GUI 程序

不要用 `Start-Process` / `cmd /c start` / `.NET Process.Start()` / GUI 可执行文件启动桌面上限程序，**除非用户明确要求**。

安装类任务里需要打开 IDE 时，把操作步骤告诉用户，让他自己点。

---

## 12. 判断"软件是否装成功"的可靠方法

按优先级：

1. `Test-Path <目标 exe>` —— 文件真的在
2. `<exe> --version` —— 拿到真实版本号
3. `winget list --id <Id>` —— 注册信息确认
4. 跑一个最小示例 —— 功能层面确认

**永远不要**只看安装命令的 stdout 就宣布成功。
