param([int]$ProcessId, [string]$Plan, [string]$Log)
# QA only. Runs a list of steps against one process's windows through UI Automation (the interface a screen
# reader uses): invoking controls, setting field values, answering HRFlow's native file and save dialogs.
# No mouse, no keyboard, no focus change. Steps (JSON list):
#   {"do":"invoke","name":"Run"} | {"do":"invoke","prefix":"Payroll pre-check"} (+ "type", "index")
#   {"do":"wait","name":"…" | "prefix":"…" | "contains":"…", "enabled":true, "gone":true, "timeout":60}
#   {"do":"set","name":"Flag changes of at least (%)","value":"10"}   (ValuePattern on an edit field)
#   {"do":"select","name":"Format","option":"CSV"}                     (a <select>: expand, pick an option)
#   {"do":"open","path":"C:\\…\\file.xlsx"}  {"do":"save","path":"C:\\…\\out.xlsx"}  (native dialogs)
#   {"do":"dump","file":"C:\\…\\tree.txt"}   {"do":"sleep","ms":500}
# Writes one JSON line per step to $Log; stops at the first failed step (exit 1).
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class FD {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr p, EnumProc f, IntPtr l);
  [DllImport("user32.dll")] static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr h);
  [DllImport("user32.dll")] static extern IntPtr GetParent(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, string l);
  [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  static string Cls(IntPtr h) { var s = new StringBuilder(256); GetClassName(h, s, 256); return s.ToString(); }
  public static string Txt(IntPtr h) { var s = new StringBuilder(256); GetWindowText(h, s, 256); return s.ToString(); }
  public static IntPtr Dialog(int pid) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { int p; GetWindowThreadProcessId(h, out p);
      if (p == pid && IsWindowVisible(h) && Cls(h) == "#32770") { found = h; return false; } return true; }, IntPtr.Zero);
    return found;
  }
  public static IntPtr NameBox(IntPtr dlg, int id) {  // the Edit of the file name combo box (open: 1148, save: 1001)
    IntPtr found = IntPtr.Zero;
    EnumChildWindows(dlg, (h, l) => {
      if (Cls(h) == "Edit" && GetDlgCtrlID(h) == id && Cls(GetParent(h)) == "ComboBox") { found = h; return false; }
      return true; }, IntPtr.Zero);
    return found;
  }
  public static bool SetText(IntPtr edit, string text) { SendMessage(edit, 0x000C, IntPtr.Zero, text); return true; }
  public static bool Ok(IntPtr dlg) { return PostMessage(dlg, 0x0111, (IntPtr)1, IntPtr.Zero); }  // WM_COMMAND IDOK
  public static bool Yes(IntPtr dlg) { return PostMessage(dlg, 0x0111, (IntPtr)6, IntPtr.Zero); }  // WM_COMMAND IDYES
  public static IntPtr Other(int pid, IntPtr not) {  // another visible dialog of the process (a question)
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { int p; GetWindowThreadProcessId(h, out p);
      if (p == pid && h != not && IsWindowVisible(h) && Cls(h) == "#32770") { found = h; return false; } return true; }, IntPtr.Zero);
    return found;
  }
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern uint MapVirtualKey(uint code, uint type);
  public static IntPtr MainWin(int pid) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { int p; GetWindowThreadProcessId(h, out p);
      if (p == pid && IsWindowVisible(h) && Cls(h) != "#32770" && Txt(h).StartsWith("HRFlow")) { found = h; return false; }
      return true; }, IntPtr.Zero);
    return found;
  }
  // a key press posted to one window only (WM_KEYDOWN/WM_KEYUP): no system-wide input, nothing reaches other apps
  public static void Key(IntPtr h, int vk) {
    uint scan = MapVirtualKey((uint)vk, 0);
    bool ext = vk == 0x24 || vk == 0x23 || vk == 0x26 || vk == 0x28;  // Home, End, Up, Down: extended keys
    long down = 1 | ((long)scan << 16) | (ext ? (1L << 24) : 0);
    long up = down | (1L << 30) | (1L << 31);
    PostMessage(h, 0x0100, (IntPtr)vk, (IntPtr)down);
    PostMessage(h, 0x0101, (IntPtr)vk, (IntPtr)up);
  }
  [DllImport("user32.dll")] static extern short VkKeyScan(char ch);
  // one character typed into one window: WM_CHAR posted to it (nothing else receives it)
  public static void Char(IntPtr h, char ch) {
    int vk = VkKeyScan(ch) & 0xFF;
    if (vk == 0xFF) vk = 0;
    uint scan = MapVirtualKey((uint)vk, 0);
    long down = 1 | ((long)scan << 16);
    long up = down | (1L << 30) | (1L << 31);
    PostMessage(h, 0x0102, (IntPtr)ch, (IntPtr)down);  // WM_CHAR alone: Qt takes the text from it
  }
}
"@
$A = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
$CT = [System.Windows.Automation.ControlType]
$steps = Get-Content $Plan -Raw -Encoding utf8 | ConvertFrom-Json

function Windows-Of() {
  $c = New-Object System.Windows.Automation.PropertyCondition($A::ProcessIdProperty, $ProcessId)
  return $A::RootElement.FindAll($TS::Children, $c)
}
function Main-Window() {
  foreach ($w in (Windows-Of)) { if ($w.Current.ClassName -ne "#32770") { return $w } }
  return $null
}
function Matches($el, $s) {
  $n = $el.Current.Name
  if ($s.name -and $n -ne $s.name) { return $false }
  if ($s.prefix -and -not $n.StartsWith($s.prefix)) { return $false }
  if ($s.contains -and -not $n.Contains($s.contains)) { return $false }
  return $true
}
function Find-All($s) {
  $w = Main-Window
  if ($w -eq $null) { return @() }
  $type = if ($s.type) { $s.type } else { "Button" }
  $cond = if ($type -eq "Any") { [System.Windows.Automation.Condition]::TrueCondition } else {
    New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, $CT::$type) }
  $out = @()
  try {  # the page may re-render while it is read: a transient UI Automation error means "not yet"
    foreach ($el in $w.FindAll($TS::Descendants, $cond)) { try { if (Matches $el $s) { $out += $el } } catch { } }
  } catch { return @() }
  return $out
}
function Find-One($s, [int]$timeout = 30) {
  $end = (Get-Date).AddSeconds($timeout)
  $idx = if ($s.index) { [int]$s.index } else { 0 }
  do {
    $all = @(Find-All $s)
    if ($all.Count -gt $idx) { return $all[$idx] }
    Start-Sleep -Milliseconds 200
  } while ((Get-Date) -lt $end)
  throw "not found: $($s | ConvertTo-Json -Compress)"
}
function Dialog([int]$timeout = 30) {
  $end = (Get-Date).AddSeconds($timeout)
  do {
    foreach ($w in (Windows-Of)) { if ($w.Current.ClassName -eq "#32770") { return $w } }
    foreach ($w in (Windows-Of)) {  # a dialog owned by the main window can also appear as its child
      $c = New-Object System.Windows.Automation.PropertyCondition($A::ClassNameProperty, "#32770")
      $d = $w.FindFirst($TS::Children, $c)
      if ($d -ne $null) { return $d }
    }
    Start-Sleep -Milliseconds 200
  } while ((Get-Date) -lt $end)
  throw "no file dialog appeared"
}
function Answer-Dialog($path, $editIds) {
  # Windows' file dialogs keep their file name box and Open/Save button as ordinary child windows; they are
  # answered with WM_SETTEXT and the dialog's OK command (no mouse, keyboard or focus).
  $end = (Get-Date).AddSeconds(30)
  $dlg = [IntPtr]::Zero
  while ($dlg -eq [IntPtr]::Zero -and (Get-Date) -lt $end) {
    $dlg = [FD]::Dialog($ProcessId)
    if ($dlg -eq [IntPtr]::Zero) { Start-Sleep -Milliseconds 200 }
  }
  if ($dlg -eq [IntPtr]::Zero) { throw "no file dialog appeared" }
  $title = [FD]::Txt($dlg)
  $edit = [IntPtr]::Zero
  $end = (Get-Date).AddSeconds(15)
  while ($edit -eq [IntPtr]::Zero -and (Get-Date) -lt $end) {
    foreach ($id in $editIds) { $edit = [FD]::NameBox($dlg, [int]$id); if ($edit -ne [IntPtr]::Zero) { break } }
    if ($edit -eq [IntPtr]::Zero) { Start-Sleep -Milliseconds 200 }
  }
  if ($edit -eq [IntPtr]::Zero) { throw "file name box not found in '$title'" }
  [void][FD]::SetText($edit, $path)
  Start-Sleep -Milliseconds 150
  [void][FD]::Ok($dlg)
  $end = (Get-Date).AddSeconds(15)
  while ((Get-Date) -lt $end) {
    if (-not [FD]::IsWindow($dlg) -or -not [FD]::IsWindowVisible($dlg)) { return $title }
    $ask = [FD]::Other($ProcessId, $dlg)  # Windows asks before replacing an existing file
    if ($ask -ne [IntPtr]::Zero) {
      if (-not $s.replace) { throw "Windows asked '$([FD]::Txt($ask))' and the step does not allow replacing" }
      [void][FD]::Yes($ask); $title += " (replace confirmed)"; Start-Sleep -Milliseconds 300
    }
    Start-Sleep -Milliseconds 200
  }
  throw "the dialog '$title' did not close"
}

function Invoke-El($el) {
  $p = $null
  if ($el.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$p)) { $p.Invoke(); return }
  if ($el.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$p)) { $p.Toggle(); return }
  if ($el.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$p)) { $p.Select(); return }
  throw "no invoke pattern on '$($el.Current.Name)'"
}

$n = 0
foreach ($s in $steps) {
  $n++
  $t0 = Get-Date
  $detail = ""
  try {
    switch ($s.do) {
      "invoke" { $el = Find-One $s ($(if ($s.timeout) { $s.timeout } elseif ($s.optional) { 3 } else { 30 })); Invoke-El $el; $detail = $el.Current.Name }
      "wait" {
        $timeout = if ($s.timeout) { [int]$s.timeout } else { 60 }
        $end = (Get-Date).AddSeconds($timeout)
        $done = $false
        do {
          $all = @(Find-All $s)
          if ($s.gone) { $done = $all.Count -eq 0 }
          elseif ($all.Count -gt 0) {
            $done = if ($s.enabled -ne $null) { [bool]$all[0].Current.IsEnabled -eq [bool]$s.enabled } else { $true }
            if ($done) { $detail = $all[0].Current.Name }
          }
          if (-not $done) { Start-Sleep -Milliseconds 250 }
        } while (-not $done -and (Get-Date) -lt $end)
        if (-not $done) { throw "timed out waiting for $($s | ConvertTo-Json -Compress)" }
      }
      "set" {
        # Page fields take no value through UI Automation: the field is focused through UI Automation, cleared
        # and typed with key messages posted to HRFlow's own window, then read back.
        $q = $s.PSObject.Copy(); if (-not $q.type) { $q | Add-Member type "Edit" }
        $el = Find-One $q 30
        $hw = [FD]::MainWin($ProcessId)
        $vp = $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
        $v = $null
        for ($try = 0; $try -lt 3 -and $v -ne [string]$s.value; $try++) {
          $el.SetFocus()
          $end = (Get-Date).AddSeconds(3)
          while (-not $el.Current.HasKeyboardFocus -and (Get-Date) -lt $end) { Start-Sleep -Milliseconds 100 }
          Start-Sleep -Milliseconds 200
          [FD]::Key($hw, 0x23)  # End
          for ($i = 0; $i -lt (([string]$vp.Current.Value).Length + 2); $i++) { [FD]::Key($hw, 0x08) }  # Backspace
          Start-Sleep -Milliseconds 300
          foreach ($ch in ([string]$s.value).ToCharArray()) { [FD]::Char($hw, $ch); Start-Sleep -Milliseconds 40 }
          Start-Sleep -Milliseconds 500
          $v = $vp.Current.Value
        }
        if ($v -ne [string]$s.value) { throw "field '$($el.Current.Name)' reads '$v' after typing '$($s.value)'" }
        $detail = "$($el.Current.Name) = $($s.value)"
      }
      "select" {
        # A page <select> takes no value through UI Automation (its list is not exposed): it is focused through
        # UI Automation and stepped with Home/Down posted to HRFlow's own window, reading the value back.
        $q = $s.PSObject.Copy(); if (-not $q.type) { $q | Add-Member type "Menu" }
        $el = Find-One $q 30
        $vp = $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
        if ($vp.Current.Value -eq [string]$s.option -or ($s.optionPrefix -and $vp.Current.Value.StartsWith([string]$s.option))) { $detail = "already '$($s.option)'" }
        else {
          $hw = [FD]::MainWin($ProcessId)
          $fg0 = [FD]::GetForegroundWindow()
          $el.SetFocus()
          Start-Sleep -Milliseconds 300
          $stole = ([FD]::GetForegroundWindow() -eq $hw) -and ($fg0 -ne $hw)
          [FD]::Key($hw, 0x24); Start-Sleep -Milliseconds 250
          $seen = @(); $got = $false
          for ($i = 0; $i -lt 40; $i++) {
            $v = $vp.Current.Value
            if ($v -eq [string]$s.option -or ($s.optionPrefix -and $v.StartsWith([string]$s.option))) { $got = $true; break }
            if ($seen -contains $v) { break }
            $seen += $v
            [FD]::Key($hw, 0x28); Start-Sleep -Milliseconds 250
          }
          if (-not $got) { throw "option '$($s.option)' not reached (values seen: $($seen -join ' | '))" }
          $detail = "'$($s.option)' chosen" + $(if ($stole) { " (HRFlow became the foreground window)" } else { "" })
        }
      }
      "open" { $detail = Answer-Dialog $s.path @("1148", "1001") }
      "save" { $detail = Answer-Dialog $s.path @("1001", "1148") }
      "dump" {
        $lines = New-Object System.Collections.Generic.List[string]
        $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
        function Walk($el, $depth) {
          if ($lines.Count -ge 3000) { return }
          $c = $el.Current
          $lines.Add(("{0}{1} | {2} | enabled={3}" -f ("  " * $depth), $c.ControlType.ProgrammaticName.Replace("ControlType.", ""), $c.Name, $c.IsEnabled))
          $ch = $walker.GetFirstChild($el)
          while ($ch -ne $null) { Walk $ch ($depth + 1); $ch = $walker.GetNextSibling($ch) }
        }
        foreach ($w in (Windows-Of)) { Walk $w 0 }
        $lines | Set-Content -Encoding utf8 $s.file
        $detail = "$($lines.Count) elements"
      }
      "value" {  # read a control's value (a field or a select) and compare it with "expect"
        $q = $s.PSObject.Copy(); if (-not $q.type) { $q | Add-Member type "Menu" }
        $el = Find-One $q 30
        $v = $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
        if ($s.expect -ne $null -and $v -ne [string]$s.expect) { throw "value of '$($el.Current.Name)' is '$v', expected '$($s.expect)'" }
        $detail = $v
      }
      "sleep" { Start-Sleep -Milliseconds ([int]$s.ms) }
      default { throw "unknown step '$($s.do)'" }
    }
    $rec = @{ step = $n; do = $s.do; ok = $true; ms = [int]((Get-Date) - $t0).TotalMilliseconds; detail = $detail }
    Add-Content -Encoding utf8 $Log ($rec | ConvertTo-Json -Compress)
  } catch {
    if ($s.optional) {  # a control that only some screens have
      $rec = @{ step = $n; do = $s.do; ok = $true; skipped = $true; ms = [int]((Get-Date) - $t0).TotalMilliseconds; detail = "$_" }
      Add-Content -Encoding utf8 $Log ($rec | ConvertTo-Json -Compress)
      continue
    }
    $rec = @{ step = $n; do = $s.do; ok = $false; ms = [int]((Get-Date) - $t0).TotalMilliseconds; error = "$_" }
    Add-Content -Encoding utf8 $Log ($rec | ConvertTo-Json -Compress)
    exit 1
  }
}
exit 0
