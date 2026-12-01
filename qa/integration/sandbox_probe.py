"""Is the Chromium renderer sandbox really on? Reads, for every QtWebEngineProcess under a process, its role
(`--type=`), whether it was started with `--no-sandbox`, and its Windows integrity level.

A sandboxed Chromium renderer on Windows runs with a restricted token at Untrusted (or Low) integrity; with
the sandbox off it runs at the parent's level (Medium). Read-only: no process is changed.

    python qa/integration/sandbox_probe.py PID      (prints JSON)
"""

from __future__ import annotations

import ctypes
import json
import sys
from ctypes import wintypes
from typing import Any

LEVELS = {0x0000: "untrusted", 0x1000: "low", 0x2000: "medium", 0x2100: "medium-plus", 0x3000: "high",
          0x4000: "system"}  # fmt: skip
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TOKEN_INTEGRITY_LEVEL = 25
TOKEN_IS_APP_CONTAINER = 29


def integrity(pid: int) -> str:
    k32, adv = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("advapi32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return f"not readable (error {ctypes.get_last_error()})"
    tok = wintypes.HANDLE()
    try:
        if not adv.OpenProcessToken(h, TOKEN_QUERY, ctypes.byref(tok)):
            return f"token not readable (error {ctypes.get_last_error()})"
        size = wintypes.DWORD()
        adv.GetTokenInformation(tok, TOKEN_INTEGRITY_LEVEL, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not adv.GetTokenInformation(tok, TOKEN_INTEGRITY_LEVEL, buf, size, ctypes.byref(size)):
            return f"level not readable (error {ctypes.get_last_error()})"
        sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]  # TOKEN_MANDATORY_LABEL.Label.Sid
        adv.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
        adv.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
        count = adv.GetSidSubAuthorityCount(ctypes.c_void_p(sid))[0]
        rid = adv.GetSidSubAuthority(ctypes.c_void_p(sid), count - 1)[0]
        level = LEVELS.get(rid, hex(rid))
        app = wintypes.DWORD()
        if adv.GetTokenInformation(tok, TOKEN_IS_APP_CONTAINER, ctypes.byref(app), 4, ctypes.byref(size)) and app.value:
            level += " (app container)"
        return level
    finally:
        if tok:
            k32.CloseHandle(tok)
        k32.CloseHandle(h)


def probe(pid: int) -> dict[str, Any]:
    import psutil

    root = psutil.Process(pid)
    out: dict[str, Any] = {"root": {"name": root.name(), "integrity": integrity(pid)}, "children": []}
    for p in root.children(recursive=True):
        try:
            cmd = p.cmdline()
        except psutil.Error:
            cmd = []
        role = next((a.split("=", 1)[1] for a in cmd if a.startswith("--type=")), "browser")
        sub = next((a.split("=", 1)[1] for a in cmd if a.startswith("--utility-sub-type=")), None)
        out["children"].append({"name": p.name(), "type": role + (f" ({sub})" if sub else ""),
                                "no_sandbox_flag": "--no-sandbox" in cmd,
                                "remote_debugging_flag": any(a.startswith("--remote-debugging") for a in cmd),
                                "integrity": integrity(p.pid)})  # fmt: skip
    renderers = [c for c in out["children"] if c["type"].startswith("renderer")]
    out["renderers"] = len(renderers)
    out["renderer_sandboxed"] = bool(renderers) and all(
        not c["no_sandbox_flag"] and c["integrity"].split()[0] in ("untrusted", "low") for c in renderers
    )
    return out


if __name__ == "__main__":
    print(json.dumps(probe(int(sys.argv[1])), indent=1))
