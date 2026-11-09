"""HRFlow Desktop - offline HR spreadsheet processing."""

import os
import sys

__version__ = "1.2.0"
APP_NAME = "HRFlow Desktop"


def _cpu_has_avx2() -> bool:
    """True when the CPU supports the instruction set of Polars' optimised runtime."""
    if sys.platform == "win32":
        try:
            import ctypes

            present = ctypes.windll.kernel32.IsProcessorFeaturePresent
            # PF_SSE4_2 (38), PF_AVX (39), PF_AVX2 (40). Older Windows builds report
            # FALSE for unknown flags, which safely selects the portable runtime.
            return all(present(flag) for flag in (38, 39, 40))
        except (AttributeError, OSError):
            return False
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            flags = fh.read()
        return all(f in flags for f in (" avx2", " fma", " bmi2"))
    except OSError:
        return False


def _select_polars_runtime() -> None:
    """Prefer the AVX2 runtime on capable CPUs, otherwise the portable 'compat' runtime.

    Low-cost office PCs (e.g. Celeron/Pentium Silver) lack AVX2; loading the optimised
    runtime there would crash. Must run before Polars is imported.
    """
    if "POLARS_FORCE_PKG" in os.environ or "POLARS_PREFER_PKG" in os.environ or "polars" in sys.modules:
        return
    os.environ["POLARS_PREFER_PKG"] = "32" if _cpu_has_avx2() else "compat"


_select_polars_runtime()
