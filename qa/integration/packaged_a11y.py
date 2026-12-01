"""QA only: what a screen reader and a keyboard user get from the packaged HRFlow.exe, read through UI
Automation on an isolated workspace (no mouse, no focus change; Tab is posted to HRFlow's window only).

    python qa/integration/packaged_a11y.py HOME_DIR OUT_DIR

For each screen: the interactive controls (buttons, fields, selects, check boxes, list items), how many have
no accessible name, how each kind is announced (control type), the landmarks and tables; then a Tab walk:
up to 60 Tab presses, the control that holds keyboard focus after each (from UI Automation's HasKeyboardFocus
inside HRFlow's window). Writes OUT_DIR/a11y.json.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import packaged_app as P  # noqa: E402

SCREENS = ["Dashboard", "Inbox", "Compare files", "Employee review", "Monthly closing", "Tools", "Settings"]
INTERACTIVE = {"Button", "Edit", "Menu", "ComboBox", "CheckBox", "RadioButton", "ListItem", "Hyperlink"}

TAB_PS = r'''param([int]$ProcessId, [int]$Count, [string]$Out)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public class K {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] static extern uint MapVirtualKey(uint c, uint t);
  public static IntPtr Win(int pid) { IntPtr f = IntPtr.Zero; EnumWindows((h, l) => { int p; GetWindowThreadProcessId(h, out p);
    var s = new StringBuilder(256); GetWindowText(h, s, 256);
    if (p == pid && IsWindowVisible(h) && s.ToString().StartsWith("HRFlow")) { f = h; return false; } return true; }, IntPtr.Zero); return f; }
  public static void Tab(IntPtr h) { uint sc = MapVirtualKey(9, 0); long d = 1 | ((long)sc << 16);
    PostMessage(h, 0x0100, (IntPtr)9, (IntPtr)d); PostMessage(h, 0x0101, (IntPtr)9, (IntPtr)(d | (1L << 30) | (1L << 31))); }
}
"@
$A = [System.Windows.Automation.AutomationElement]; $TS = [System.Windows.Automation.TreeScope]
$win = $A::RootElement.FindFirst($TS::Children, (New-Object System.Windows.Automation.PropertyCondition($A::ProcessIdProperty, $ProcessId)))
$hw = [K]::Win($ProcessId)
$fc = New-Object System.Windows.Automation.PropertyCondition($A::HasKeyboardFocusProperty, $true)
$rows = New-Object System.Collections.Generic.List[string]
for ($i = 0; $i -lt $Count; $i++) {
  [K]::Tab($hw); Start-Sleep -Milliseconds 250
  $f = $null; try { $f = $win.FindFirst($TS::Descendants, $fc) } catch { }
  if ($f -ne $null) { $rows.Add("$($f.Current.ControlType.ProgrammaticName.Replace('ControlType.',''))|$($f.Current.Name)") } else { $rows.Add("(none)|") }
}
$rows | Set-Content -Encoding utf8 $Out
'''


def main() -> None:
    home, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    tab_script = out / "tab_walk.ps1"
    tab_script.write_text(TAB_PS, encoding="utf-8")
    report: dict[str, Any] = {"screens": {}}
    app = P.App(Path(sys.argv[3]) if len(sys.argv) > 3 else HERE.parents[1] / "dist" / "HRFlow" / "HRFlow.exe", home)
    try:
        app.plan([{"do": "wait", "name": "Dashboard", "timeout": 90}], out / "start.log")
        for screen in SCREENS:
            f = out / f"tree_{screen.replace(' ', '_')}.txt"
            app.plan([{"do": "invoke", "name": screen}, {"do": "sleep", "ms": 1500}, {"do": "dump", "file": str(f)}],
                     out / f"{screen}.log")  # fmt: skip
            rows = []
            for line in f.read_text(encoding="utf-8-sig").splitlines():
                parts = [x.strip() for x in line.split(" | ")]
                if len(parts) >= 2:
                    rows.append((parts[0], parts[1]))
            inter = [(t, n) for t, n in rows if t in INTERACTIVE]
            unnamed = [t for t, n in inter if not n]
            entry: dict[str, Any] = {
                "interactive": len(inter),
                "unnamed": len(unnamed),
                "unnamed_by_type": dict(Counter(unnamed)),
                "announced_as": dict(Counter(t for t, _n in inter)),
                "landmarks": [n for t, n in rows if t == "Custom" and n],
                "tables": sum(1 for t, _n in rows if t == "Table"),
            }
            walk = out / f"tab_{screen.replace(' ', '_')}.txt"
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tab_script),  # noqa: S607
                            "-ProcessId", str(app.pid), "-Count", "40", "-Out", str(walk)], timeout=300, capture_output=True)  # fmt: skip
            stops = walk.read_text(encoding="utf-8-sig").splitlines() if walk.exists() else []
            entry["tab_stops_seen"] = len([s for s in stops if not s.startswith("(none)")])
            entry["tab_first_12"] = stops[:12]
            entry["tab_unnamed_stops"] = sum(1 for s in stops if s.endswith("|") and not s.startswith("(none)"))
            report["screens"][screen] = entry
            print(screen, json.dumps({k: entry[k] for k in ("interactive", "unnamed", "announced_as", "tab_stops_seen")}),
                  flush=True)  # fmt: skip
    finally:
        report["exit_code"] = app.close()
    (out / "a11y.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
