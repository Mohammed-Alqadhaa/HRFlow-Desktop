# PyInstaller build specification for HRFlow Desktop (one-folder, windowed).
# Build:  pyinstaller packaging/hrflow.spec --noconfirm --distpath dist --workpath build
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 - provided by PyInstaller
SRC = ROOT / "src"
WEBUI = SRC / "hrflow" / "webui"


def _listed(webui: Path) -> list[str]:
    """The files Astra's frontend.sha256 lists (the delivered production resources), nothing else."""
    out = []
    for line in (webui / "frontend.sha256").read_text(encoding="utf-8").splitlines():
        if line.strip():
            rel = line.split(None, 1)[1].strip().lstrip("*")
            assert rel.startswith("frontend/") and "/" not in rel[len("frontend/") :], rel
            out.append(rel[len("frontend/") :])
    return out

hidden = [
    *collect_submodules("hijridate"),
    *collect_submodules("hrflow"),
    # Only the portable Polars runtime is shipped: it runs on every x86-64 CPU (including
    # low-cost CPUs without AVX2) and benchmarks showed no meaningful speed difference.
    "_polars_runtime_compat",
    "_polars_runtime_compat._polars_runtime",
    "openpyxl",
    "PySide6.QtSvg",  # needed by the SVG image plugin (check-box tick)
    # the web screens (imported lazily by hrflow.webhost.host)
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
]
datas = [
    (str(SRC / "hrflow" / "resources"), "hrflow/resources"),
    # Astra's delivered frontend: only the files her manifest lists, and the manifest itself (the host
    # serves a file only while its bytes match; hrflow.webhost.launch checks the revision at start)
    *[(str(WEBUI / "frontend" / name), "hrflow/webui/frontend") for name in _listed(WEBUI)],
    (str(WEBUI / "frontend.sha256"), "hrflow/webui"),
    (str(SRC / "hrflow" / "webhost" / "bootstrap.js"), "hrflow/webhost"),
    *collect_data_files("arabic_reshaper"),
    *collect_data_files("hijridate"),
    *collect_data_files("reportlab"),
]

# Qt Python modules HRFlow does not use: keeps the installer small. (QtNetwork and QtPrintSupport are
# imported by the QtWebEngine bindings; the page itself has no network access: host.py blocks every
# request outside hrflow://app/.)
excluded = [
    "tkinter", "unittest", "pydoc_data", "test",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickTest",
    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtUiTools", "PySide6.QtXml", "PySide6.QtDBus", "PySide6.QtConcurrent",
    "PySide6.QtLabsStyleKit", "PySide6.QtQmlFeatures", "PySide6.QtWebEngineQuick",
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

# Drop Qt plugins, translations and resources that are never used. Qt WebEngine itself links Qt6Network,
# Qt6Qml, Qt6Quick and Qt6OpenGL, so those libraries stay; its developer tools, debug resources and every
# locale except English and Arabic are left out.
DROP = ("qml/", "qml\\", "Qt6Pdf", "Qt6VirtualKeyboard", "Qt6Quick3D", "Qt6QuickControls2", "Qt6QuickDialogs2",
        "plugins/tls", "plugins\\tls", "plugins/networkinformation", "plugins\\networkinformation",
        "plugins/generic", "plugins\\generic", "plugins/platforminputcontexts", "plugins\\platforminputcontexts",
        "Qt6Designer", "Qt6Help", "Qt6Sql", "Qt6Test", "devtools_resources", ".debug.pak", ".debug.bin")
KEEP_LOCALES = ("en-US.pak", "ar.pak")


def _unused(dest: str) -> bool:
    d = dest.replace("\\", "/")
    if "/translations/" in "/" + d or d.startswith("translations"):  # Qt's .qm files and WebEngine locales
        return not (d.split("/")[-2:-1] == ["qtwebengine_locales"] and d.split("/")[-1] in KEEP_LOCALES)
    return any(x in dest for x in DROP)


a.binaries = [b for b in a.binaries if not _unused(b[0])]
a.datas = [d for d in a.datas if not _unused(d[0])]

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
