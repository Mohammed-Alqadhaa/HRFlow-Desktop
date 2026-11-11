# Build HRFlow Desktop: PyInstaller bundle -> self-test -> Inno Setup installer -> SHA-256.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }

Write-Host "== PyInstaller"
Remove-Item -Recurse -Force build, dist\HRFlow -ErrorAction SilentlyContinue
& $python -m PyInstaller packaging\hrflow.spec --noconfirm --distpath dist --workpath build --log-level WARN
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "== Self-test of the frozen application"
$st = Join-Path $env:TEMP ("hrflow-selftest-" + [guid]::NewGuid())
$env:HRFLOW_HOME = Join-Path $st "home"
$p = Start-Process "dist\HRFlow\HRFlow.exe" -ArgumentList "--self-test `"$st`"" -Wait -PassThru
Remove-Item Env:\HRFLOW_HOME
$report = Get-Content (Join-Path $st "selftest.json") -Raw | ConvertFrom-Json
if ($p.ExitCode -ne 0 -or -not $report.ok) { throw "Self-test failed: see $st\selftest.json" }
Write-Host ("   {0} steps passed" -f $report.steps.Count)

Write-Host "== Inno Setup"
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 (ISCC.exe) not found" }
# one version everywhere: the installer name and its entry in Windows follow the application version
$m = Select-String -Path "src\hrflow\__init__.py" -Pattern '^__version__ = "(.+)"'
if (-not $m) { throw "application version not found" }
$version = $m.Matches[0].Groups[1].Value
$numeric = [regex]::Match($version, '^\d+\.\d+\.\d+').Value
& $iscc /Q "/DAppVersion=$version" "/DAppNumericVersion=$numeric" packaging\hrflow.iss
if ($LASTEXITCODE -ne 0) { throw "ISCC failed" }

$installer = Get-ChildItem dist\installer\*.exe | Sort-Object LastWriteTime | Select-Object -Last 1
$hash = (Get-FileHash $installer.FullName -Algorithm SHA256).Hash
"$hash  $($installer.Name)" | Set-Content -Encoding ascii "$($installer.FullName).sha256"
Write-Host "== Done: $($installer.FullName)"
Write-Host "   SHA-256 $hash"
