# Developer Guide

## Setup

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e .[dev] pypdf
.venv\Scripts\python -m hrflow              # start the application
```

Python 3.11+ works for development; releases are built with 3.12. `HRFLOW_HOME=<folder>` redirects
settings, profiles and logs (the test suite does this automatically).

## Repository layout

```
src/hrflow/        application package (see ARCHITECTURE.md)
tests/             unit, integration, security, property (Hypothesis), ui (pytest-qt)
examples/          synthetic example files (regenerate: python scripts/make_examples.py)
benchmarks/        run_benchmarks.py, to_markdown.py, results/*.json
packaging/         PyInstaller spec, version info, Inno Setup script, entry point
scripts/           build_windows.ps1, make_examples.py, make_screenshots.py, make_icon.py
docs/              documentation and screenshots
```

## Quality gates

```powershell
python -m pytest                                          # 192 tests, ~1–2 min
python -m ruff check src tests scripts benchmarks packaging
python -m ruff format --check src tests scripts benchmarks
python -m mypy                                            # src/hrflow
```

GUI tests run offscreen (`QT_QPA_PLATFORM=offscreen`, set in `tests/conftest.py`).

## Adding a task

1. Write the engine in its package: a typed `...Config` dataclass and a function returning a
   `TaskResult` (findings with codes + params, output tables, stats, rules). Raise `ConfigError`
   with a message key for invalid configuration. Call `progress.update()` periodically so the task
   can be cancelled.
2. Add finding messages and short titles (English **and** Arabic) to
   `hrflow/i18n/findings_catalog.py`, and UI strings to `hrflow/i18n/catalog.py` (strings added in the v1.1 redesign live in
   `catalog_v11.py`, which overrides `catalog.py`).
   `tests/unit/test_i18n.py` fails if any key or finding code used in the code is missing, if the
   English and Arabic texts use different `{placeholders}`, or if an Arabic entry is not Arabic.
3. Register a `TaskSpec` in `hrflow/app/tasks.py` (slots, column roles, options, runner).
4. Add it to a group in `hrflow/app/tasks.py::GROUPS`, give it an icon in `TASK_ICONS` and list the
   options that should stay visible in `ESSENTIAL_OPTIONS` (the rest go under *Advanced options*).
5. Add unit tests with synthetic data and an end-to-end case in `tests/integration/test_end_to_end.py`.

Rules of thumb: keep cell values as text until an explicit parse step; never drop rows silently
(report them as `Change(kind="removed")` or keep them); use `Decimal` for money; never guess
ambiguous dates; never log cell values.

## Building the installer

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

The script runs PyInstaller (`packaging/hrflow.spec`, one-folder, windowed), smoke-tests the frozen
app with `HRFlow.exe --self-test`, compiles `packaging/hrflow.iss` with Inno Setup 6 (`ISCC.exe`)
and writes the SHA-256 checksum next to the installer in `dist/installer/`.

Only the portable Polars runtime (`polars-runtime-compat`) is bundled; `hrflow/__init__.py`
prefers the AVX2 runtime when it is installed (development) and the CPU supports it.

## Screenshots and examples

```powershell
python scripts/make_examples.py      # examples/*.xlsx|csv (synthetic, deterministic)
python scripts/make_screenshots.py   # docs/screenshots/*.png from the real UI (real Windows platform)
python scripts/make_screenshots.py docs/screenshots/scale --scale 1.5   # 150 % scaling check
```

## Releasing

1. Update `__version__` (`src/hrflow/__init__.py`), `pyproject.toml`, `packaging/version_info.txt`,
   `packaging/hrflow.iss` and `CHANGELOG.md`.
2. Run the quality gates and the build script; install and run `--self-test` on a test machine.
3. Tag `vX.Y.Z`. The CI workflow builds the installer for tags (artifact kept 7 days).
