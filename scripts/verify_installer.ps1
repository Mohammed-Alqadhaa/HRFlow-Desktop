# Install -> first launch -> self-test -> uninstall, for the per-user HRFlow installer.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\verify_installer.ps1 [-Installer path] [-Out folder]
param(
    [string]$Installer = "",
    [string]$Out = (Join-Path $env:TEMP "hrflow-installer-check")
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Installer) { $Installer = (Get-ChildItem "$root\dist\installer\*.exe" | Sort-Object LastWriteTime | Select-Object -Last 1).FullName }
New-Item -ItemType Directory -Force $Out | Out-Null
$appDir = Join-Path $env:LOCALAPPDATA "Programs\HRFlow Desktop"
$lnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\HRFlow Desktop.lnk"
$result = [ordered]@{ installer = $Installer; sha256 = (Get-FileHash $Installer -Algorithm SHA256).Hash }

function Get-UninstallEntry {
    Get-ChildItem HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall |
        Where-Object { (Get-ItemProperty $_.PSPath).DisplayName -eq "HRFlow Desktop" }
}

# 1. install (per user, no admin)
$p = Start-Process $Installer -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER `"/LOG=$Out\install.log`"" -Wait -PassThru
$result.install_exit = $p.ExitCode
$result.installed = Test-Path "$appDir\HRFlow.exe"
$result.start_menu_shortcut = Test-Path $lnk
$result.uninstall_entry_hkcu = [bool](Get-UninstallEntry)
$result.example_files = @(Get-ChildItem "$appDir\examples" -File).Count

# 2. first launch with Python removed from PATH
$psi = New-Object System.Diagnostics.ProcessStartInfo "$appDir\HRFlow.exe"
$psi.UseShellExecute = $false
$psi.WorkingDirectory = $appDir
$psi.EnvironmentVariables["PATH"] = "C:\Windows\System32;C:\Windows"
$sw = [Diagnostics.Stopwatch]::StartNew()
$proc = [System.Diagnostics.Process]::Start($psi)
$title = ""
while ($sw.Elapsed.TotalSeconds -lt 60 -and $title -notlike "HRFlow Desktop *") { Start-Sleep -Milliseconds 250; $proc.Refresh(); $title = $proc.MainWindowTitle }
$result.window_title = $title
$result.launch_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1)
$result.responding = $proc.Responding
$result.working_set_mb = [math]::Round($proc.WorkingSet64 / 1MB)
$proc.CloseMainWindow() | Out-Null
$proc.WaitForExit(15000) | Out-Null
$result.closed_cleanly = $proc.HasExited -and $proc.ExitCode -eq 0

# 3-6. import, processing, export, settings persistence (offline self-test)
$psi2 = New-Object System.Diagnostics.ProcessStartInfo "$appDir\HRFlow.exe", "--self-test `"$Out\selftest`""
$psi2.UseShellExecute = $false
$psi2.EnvironmentVariables["PATH"] = "C:\Windows\System32;C:\Windows"
$st = [System.Diagnostics.Process]::Start($psi2)
$st.WaitForExit(300000) | Out-Null
$report = Get-Content "$Out\selftest\selftest.json" -Raw | ConvertFrom-Json
$result.selftest_exit = $st.ExitCode
$result.selftest_ok = $report.ok
$result.selftest_steps = "{0}/{1}" -f @($report.steps | Where-Object ok).Count, $report.steps.Count

# 7. uninstall
$unins = Get-ChildItem $appDir -Filter "unins*.exe" | Select-Object -First 1
$u = Start-Process $unins.FullName -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -Wait -PassThru
Start-Sleep -Seconds 3
$result.uninstall_exit = $u.ExitCode
$result.app_removed = -not (Test-Path "$appDir\HRFlow.exe")
$result.shortcut_removed = -not (Test-Path $lnk)
$result.uninstall_entry_removed = -not [bool](Get-UninstallEntry)

$result.passed = ($result.install_exit -eq 0 -and $result.installed -and $result.start_menu_shortcut -and
    $title -like "HRFlow Desktop*" -and $result.closed_cleanly -and $result.selftest_ok -and
    $result.uninstall_exit -eq 0 -and $result.app_removed -and $result.shortcut_removed -and $result.uninstall_entry_removed)
$result | ConvertTo-Json | Tee-Object -FilePath "$Out\installer_check.json"
if (-not $result.passed) { exit 1 }
