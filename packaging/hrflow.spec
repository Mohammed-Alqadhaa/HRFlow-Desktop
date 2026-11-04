# PyInstaller build specification for HRFlow Desktop (one-folder, windowed).
# Build:  pyinstaller packaging/hrflow.spec --noconfirm --distpath dist --workpath build
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 - provided by PyInstaller
SRC = ROOT / "src"

hidden = [
    *collect_submodules("hijridate"),
    *collect_submodules("hrflow"),
    # Only the portable Polars runtime is shipped: it runs on every x86-64 CPU (including
    # low-cost CPUs without AVX2) and benchmarks showed no meaningful speed difference.
    "_polars_runtime_compat",
    "_polars_runtime_compat._polars_runtime",
    "openpyxl",
    "PySide6.QtSvg",  # needed by the SVG image plugin (check-box tick)
]
datas = [
    (str(SRC / "hrflow" / "resources"), "hrflow/resources"),
    *collect_data_files("arabic_reshaper"),
    *collect_data_files("hijridate"),
    *collect_data_files("reportlab"),
]

# Qt modules HRFlow does not use: keeps the installer small and contains no networking stack.
excluded = [
    "tkinter", "unittest", "pydoc_data", "test",
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickTest",
    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtUiTools", "PySide6.QtXml", "PySide6.QtDBus", "PySide6.QtConcurrent",
    "PySide6.QtLabsStyleKit", "PySide6.QtQmlFeatures", "PySide6.QtPrintSupport",
    "_polars_runtime_32", "_polars_runtime_64",
    "pytest", "hypothesis", "mypy", "IPython", "matplotlib", "numpy", "pandas", "pyarrow",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    excludes=excluded,
    noarchive=False,
    optimize=1,
)

# Drop Qt plugins/translations that are never used (network, multimedia, qml, ...).
DROP = ("qml", "Qt6Network", "Qt6Qml", "Qt6Quick", "Qt6Pdf", "Qt6VirtualKeyboard", "opengl32sw", "Qt6OpenGL",
        "plugins/tls", "plugins\\tls", "plugins/networkinformation", "plugins\\networkinformation",
        "plugins/generic", "plugins\\generic", "plugins/platforminputcontexts", "plugins\\platforminputcontexts",
        "translations", "Qt6Designer", "Qt6Help", "Qt6Sql", "Qt6Test")
a.binaries = [b for b in a.binaries if not any(d in b[0] for d in DROP)]
a.datas = [d for d in a.datas if not any(x in d[0] for x in DROP)]

pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HRFlow",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(SRC / "hrflow" / "resources" / "hrflow.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)
coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="HRFlow",
)
