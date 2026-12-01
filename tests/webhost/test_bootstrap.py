"""The injected adapter (bootstrap.js) under its races, run with Node and a fake QWebChannel."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_adapter_waiters_memory_and_errors() -> None:
    script = Path(__file__).with_name("bootstrap_test.cjs")
    run = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=60)  # type: ignore[list-item]
    assert run.returncode == 0, run.stderr
    results = json.loads(run.stdout.strip().splitlines()[-1])
    assert results == dict.fromkeys(
        [
            "adapter",
            "two_waiters",
            "late_reply",
            "read_started",
            "errors",
            "late_cancel",
            "bounded",
            "listeners",
        ],
        "ok",
    )
