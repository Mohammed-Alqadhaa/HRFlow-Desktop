# Open HRFlow exports in the real Microsoft Excel and capture the Excel window.
# PrintWindow asks Excel to draw its own window into the bitmap, so nothing else on the
# screen (other applications, notifications) can ever end up in the image.
# Evidence that the exported workbooks open and read correctly in Excel (synthetic data only).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File qa\horizon\excel_screenshots.ps1 [-Set rc4|gates]
param([string]$Set = "rc4")
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$out = Join-Path $root "docs\qa\evidence"
$gui = Join-Path $root "docs\qa\outputs\gui"

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
}
"@
[Win]::SetProcessDPIAware() | Out-Null

$shots = @(
  @{ file = "attendance_en.xlsx"; sheet = 4; name = "excel_export_opened_daily_attendance" },
  @{ file = "attendance_en.xlsx"; sheet = 3; name = "excel_export_opened_all_findings" },
  @{ file = "payroll_en.xlsx"; sheet = 4; name = "excel_export_opened_payroll_comparison" },
  @{ file = "payroll_en.xlsx"; sheet = 1; name = "excel_export_opened_summary" },
  @{ file = "attendance_ar.xlsx"; sheet = 3; name = "excel_export_opened_arabic_rtl" },
  @{ file = "cleaned_register_en.xlsx"; sheet = 5; name = "excel_export_opened_cleaned_data" }
)

if ($Set -eq "gates") {
  # rc.5 release gates: payroll report exported through the application window, amounts verified
  # value by value by validate_exports.py
  $shots = @(
    @{ file = "gate_payroll_en.xlsx"; sheet = 5; name = "excel_gate_payroll_column_totals" },
    @{ file = "gate_payroll_en.xlsx"; sheet = 4; name = "excel_gate_payroll_period_comparison" },
    @{ file = "gate_payroll_en.xlsx"; sheet = 3; name = "excel_gate_payroll_all_findings" },
    @{ file = "gate_payroll_ar.xlsx"; sheet = 4; name = "excel_gate_payroll_period_comparison_arabic" }
  )
}

$xl = New-Object -ComObject Excel.Application
$xl.Visible = $true
$xl.DisplayAlerts = $false
try {
  foreach ($s in $shots) {
    $path = Join-Path $gui $s.file
    $wb = $xl.Workbooks.Open($path, 0, $true)   # read-only: the export is not modified
    $ws = $wb.Worksheets.Item($s.sheet)
    $ws.Activate()
    $xl.ActiveWindow.ScrollRow = 1
    $xl.WindowState = -4137                       # maximised
    $h = [IntPtr]$xl.Hwnd
    [Win]::ShowWindow($h, 3) | Out-Null
    [Win]::SetForegroundWindow($h) | Out-Null
    Start-Sleep -Milliseconds 1500
    $r = New-Object Win+RECT
    [Win]::GetWindowRect($h, [ref]$r) | Out-Null
    $w = $r.Right - $r.Left; $hgt = $r.Bottom - $r.Top
    $bmp = New-Object System.Drawing.Bitmap $w, $hgt
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    [Win]::PrintWindow($h, $hdc, 2) | Out-Null   # PW_RENDERFULLCONTENT
    $g.ReleaseHdc($hdc)
    $png = Join-Path $out ($s.name + ".png")
    $bmp.Save($png, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Output "saved $png ($w x $hgt)"
    $wb.Close($false)
  }
} finally {
  $xl.Quit()
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($xl) | Out-Null
}
