<#
.SYNOPSIS
    Read-only environment probe for Windows software installation.

.DESCRIPTION
    Collects OS / winget / disk / persisted PATH facts plus, for each keyword given,
    whether the software may already be installed. Run this BEFORE installing anything:
    "already installed" is not the same as "already usable" (0-byte store aliases and
    hollow leftover directories both look installed but do nothing).

    Read-only. The only file it creates is the report.

.PARAMETER Names
    Software keywords to look for, e.g. -Names "Visual Studio Code","Python"

.PARAMETER OutFile
    Report path. Defaults to %TEMP%\win_software_probe.txt

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File probe_env.ps1 -Names "Visual Studio Code","Python"

.NOTES
    ASCII-only source on purpose: Windows PowerShell 5.1 decodes BOM-less .ps1 files
    using the system ANSI code page, so non-ASCII characters in scripts are unsafe.
#>
param(
    [string[]]$Names = @(),
    [string]$OutFile = (Join-Path $env:TEMP "win_software_probe.txt")
)

$lines = New-Object System.Collections.ArrayList
function Add-Line([string]$s) { [void]$lines.Add([string]$s) }

function Get-DirSize([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return "N/A" }
    try {
        $sum = (Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue |
                Measure-Object -Property Length -Sum).Sum
        if ($null -eq $sum) { $sum = 0 }
        return ("{0:N1} MB" -f ($sum / 1MB))
    } catch { return "err" }
}

Add-Line "===== Windows software install probe ====="
Add-Line ("time      : " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))

$os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
if ($os) { Add-Line ("os        : " + $os.Caption + " / " + $os.Version + " / " + $os.OSArchitecture) }
Add-Line ("user      : " + $env:USERNAME)
try {
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
} catch { $isAdmin = $false }
Add-Line ("is_admin  : " + $isAdmin + "   (user-scope installs avoid needing this)")

Add-Line ""
Add-Line "--- winget ---"
$wg = Get-Command winget -ErrorAction SilentlyContinue
if ($wg) {
    Add-Line ("path      : " + $wg.Source)
    Add-Line ("version   : " + ((& winget --version 2>&1 | Out-String).Trim()))
} else {
    Add-Line "NOT FOUND -> fall back to official installer, portable build, or language package manager"
}

Add-Line ""
Add-Line "--- disk ---"
foreach ($d in (Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue)) {
    if ($null -ne $d.Free -and $null -ne $d.Used) {
        Add-Line ("{0}: free {1:N1} GB / total {2:N1} GB" -f $d.Name, ($d.Free / 1GB), (($d.Free + $d.Used) / 1GB))
    }
}

Add-Line ""
Add-Line "--- default install locations ---"
Add-Line ("LOCALAPPDATA\Programs : " + (Join-Path $env:LOCALAPPDATA "Programs") + "   size=" + (Get-DirSize (Join-Path $env:LOCALAPPDATA "Programs")))
Add-Line "  winget --scope user ALWAYS installs here and CANNOT be redirected."
Add-Line ("ProgramFiles          : " + $env:ProgramFiles)
Add-Line "  machine-scope installs land here unless the package honours --location."
Add-Line "  Use the free space per drive above to advise on install location."

Add-Line ""
Add-Line "--- persisted PATH (registry, not this process) ---"
Add-Line ("USER      : " + [Environment]::GetEnvironmentVariable("Path", "User"))
Add-Line ("MACHINE   : " + [Environment]::GetEnvironmentVariable("Path", "Machine"))

if ($Names.Count -eq 0) {
    Add-Line ""
    Add-Line "(no -Names given; pass software keywords to check for existing installs)"
}

foreach ($n in $Names) {
    Add-Line ""
    Add-Line ("===== target: " + $n + " =====")

    if ($wg) {
        Add-Line "-- winget list --name --"
        $wl = (& winget list --name $n 2>&1 | Out-String).Trim()
        if ([string]::IsNullOrWhiteSpace($wl)) { Add-Line "  (no winget match)" } else { Add-Line $wl }
    }

    Add-Line "-- directory scan --"
    $roots = @(
        (Join-Path $env:LOCALAPPDATA "Programs"),
        $env:ProgramFiles,
        ${env:ProgramFiles(x86)},
        $env:APPDATA,
        $env:LOCALAPPDATA
    )
    $hits = 0
    foreach ($r in $roots) {
        if ([string]::IsNullOrWhiteSpace($r)) { continue }
        if (-not (Test-Path -LiteralPath $r)) { continue }
        Get-ChildItem -LiteralPath $r -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like ("*" + $n + "*") } |
            ForEach-Object {
                $hits++
                Add-Line ("  " + $_.FullName + "   size=" + (Get-DirSize $_.FullName) + "   mtime=" + $_.LastWriteTime.ToString("yyyy-MM-dd"))
            }
    }
    if ($hits -eq 0) { Add-Line "  (no matching directory found)" }

    Add-Line "-- executable on this process PATH? --"
    $cmd = Get-Command $n -ErrorAction SilentlyContinue
    if ($cmd) { Add-Line ("  " + $cmd.Source) } else { Add-Line "  not resolvable in current session (PATH may be a stale snapshot)" }
}

Add-Line ""
Add-Line "===== reminder ====="
Add-Line "A directory existing does NOT mean the software works:"
Add-Line "  - 0-byte stubs in ...\\Microsoft\\WindowsApps are App Execution Aliases, not real binaries"
Add-Line "  - leftover folders may have no executable at all (uninstall kept user files behind)"
Add-Line "Always confirm with: <abs path>\\<exe> --version"
Add-Line "===== end ====="

$lines -join "`r`n" | Out-File -LiteralPath $OutFile -Encoding utf8
Write-Output ("report written to: " + $OutFile)
