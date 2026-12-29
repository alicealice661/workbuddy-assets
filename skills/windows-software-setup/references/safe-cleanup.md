# 删除 / 卸载 / 清理的安全规程

用户说"删掉没用的东西"**不等于**可以直接删。以下是强制流程。

---

## 固定动作顺序

```
1. 全盘扫描，列清单
2. 判断每一项的归属（谁装的、谁在用、里面有没有用户文件）
3. 备份并校验（SHA256 逐个比对，0 缺失）
4. 把清单和风险摆到用户面前，等明确确认
5. 走回收站删除，分批执行，每批后验证
6. 被拒绝就停 —— 不重试、不换等价方案
```

任何一步没做，都不要进入下一步。

---

## Step 1 · 扫描

先枚举候选对象，不要听指令字面。

```powershell
# 找所有同族安装
Get-ChildItem "$env:LOCALAPPDATA\Programs" -Directory |
  ForEach-Object {
    $f = Get-ChildItem $_.FullName -Recurse -File -Force -ErrorAction SilentlyContinue
    [pscustomobject]@{
      Name  = $_.Name
      Files = $f.Count
      MB    = [math]::Round(($f | Measure-Object Length -Sum).Sum / 1MB, 1)
      Mtime = $_.LastWriteTime.ToString("yyyy-MM-dd")
      HasExe = [bool](Get-ChildItem $_.FullName -Filter *.exe -File -Force -ErrorAction SilentlyContinue)
    }
  } | Format-Table -AutoSize
```

关键判据：
- **`HasExe` = false** → 不是可用软件，是残留目录
- **`Files` 很大但 `HasExe` = false** → 卸载残留的库文件
- **`Mtime` 比安装时间新很多** → 有人往里放过东西

---

## Step 2 · 判断归属（最容易出错的一步）

**"看着是垃圾、里面却有用户文件"是本流程存在的全部理由。**

必做检查 —— 目录内是否有晚于软件安装时间的文件：

```powershell
$dir = "<候选目录>"
Get-ChildItem $dir -Recurse -File -Force -ErrorAction SilentlyContinue |
  Where-Object { $_.LastWriteTime -gt (Get-Date "2024-01-01") } |
  Select-Object FullName, Length, LastWriteTime
```

**结果非空 → 不能整体删。**

还要看扩展名分布，判断是库还是用户内容：

```powershell
Get-ChildItem $dir -Recurse -File -Force -ErrorAction SilentlyContinue |
  Group-Object Extension | Sort-Object Count -Descending | Select-Object -First 8
```

### 真实案例（2026-09-24）

用户要求"删掉无用的 Python 解释器"。扫描 `...\Programs\Python\Python310` 发现：

- 目录存在，但**没有 `python.exe`** → 解释器早被卸载
- 剩 `Lib`(47.6 MB / 2880 文件，纯标准库) + `include`(31 个 .h) + `~cripts`(3 个 exe)
- **但目录根下躺着用户自己写的 10 个文件**（若干 `.py` 脚本 + 一个无扩展名文件）

→ 照字面"删掉无用的 Python"会把用户的课程作业一起删掉。

---

## Step 3 · 备份并校验

```powershell
$base = "<源目录>"
$dst  = "<备份目录>"
if (-not (Test-Path $dst)) { New-Item -ItemType Directory -Path $dst -Force | Out-Null }

$src = Get-ChildItem $base -File -Force
foreach ($f in $src) { Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $dst $f.Name) -Force }

# 逐个 SHA256 比对
$bad = 0
foreach ($f in $src) {
  $t = Join-Path $dst $f.Name
  $h1 = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash
  $h2 = if (Test-Path -LiteralPath $t) { (Get-FileHash -LiteralPath $t -Algorithm SHA256).Hash } else { "MISSING" }
  if ($h1 -ne $h2) { $bad++; "MISMATCH: $($f.Name)" }
}
"不一致数量 = $bad"
```

`$bad -eq 0` 才算备份成功。**不要跳过校验**，也不要相信 `Copy-Item` 没报错就等于复制成功。

另外把完整文件清单导出留档，万一要还原有据可查：

```powershell
Get-ChildItem $base -Recurse -File -Force | Select-Object -ExpandProperty FullName |
  Out-File "$env:TEMP\inventory.txt" -Encoding utf8
```

---

## Step 4 · 摆清单，等确认

给用户的清单必须包含：

- 每个受影响路径（精确到目录）
- 大小与文件数
- **风险说明**（这批文件是什么、删了会影响什么）
- 备份位置
- 哪些**不在**删除范围内（明确划出保留区）

用户明确确认前，一个字节都不动。

---

## Step 5 · 分批删除

```powershell
$stop = $false
foreach ($t in @("Lib","include","~cripts")) {
  $p = Join-Path $base $t
  if (-not (Test-Path $p)) { continue }
  try {
    Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction Stop
    if (-not (Test-Path $p)) { "OK: $t" } else { "NOT GONE: $t"; $stop = $true; break }
  } catch {
    "FAILED: $t -> $($_.Exception.Message)"
    $stop = $true; break
  }
}
```

原则：
- 每批 ≤10 项，每批后 `Test-Path` 验证
- 任一失败立即停，不要继续下一批
- 删除走回收站（`genie-trash`），异常时**不会**自动降级为硬删
- 拒绝授权后：**不重试、不换等价方案**

---

## 会被误判成垃圾、但绝对不能删的对象

| 对象 | 真相 |
|---|---|
| 卸载后残留目录 | 可能混着用户自己写的文件 |
| `WindowsApps\*.exe`（0 字节） | 系统托管的应用执行别名，不是真文件，删不掉也不该删；只能在"设置 → 应用执行别名"关 |
| MSIX / Appx 包目录里只有清单文件 | 稀疏包的正常形态，是安装器注册的组件，删了破坏 shell 集成 |
| 带桌面快捷方式指向的运行时 | 先查快捷方式真实目标，多半"看着老其实还在用"（实测遇到：桌面 Spyder 快捷方式的目标正是那个"老旧"的 Anaconda 运行时） |
| 显式声明为"历史环境、不要动"的目录 | 尊重既有约定 |

## 真正可以清的东西

| 对象 | 正确的清理方式 |
|---|---|
| `conda pkgs` 缓存 | `conda clean --all --yes` |
| pip 缓存 | `pip cache purge` |
| npm 缓存 | `npm cache clean --force` |
| winget 缓存 | `winget source reset` 等 |
| 卸载残留的纯库目录 | 确认零用户文件后走上面的流程 |

缓存类优先用各自的官方命令，不要手动 `Remove-Item` 缓存目录。
