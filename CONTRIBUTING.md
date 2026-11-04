# Contributing

Thank you for helping improve HRFlow Desktop.

## Ground rules

* **Never commit real HR data.** Use the synthetic generator (`hrflow.demo.synthetic`,
  `scripts/make_examples.py`). `.gitignore` blocks spreadsheets outside `examples/` and test fixtures.
* Keep the product **offline and deterministic**: no network calls, telemetry, AI services or
  non-reproducible heuristics.
* Never change user data silently: record every change, never drop rows, never guess ambiguous
  dates, use `Decimal` for money, never log cell values.
* Every user-visible string goes through `hrflow.i18n` with both English and Arabic text.

## Workflow

1. Create a branch from `main`.
2. Follow the [developer guide](docs/DEVELOPER_GUIDE.md); add tests with synthetic data.
3. Run the quality gates locally:
   ```powershell
   python -m pytest
   python -m ruff check src tests scripts benchmarks packaging
   python -m ruff format src tests scripts benchmarks
   python -m mypy
   ```
4. Update `CHANGELOG.md` and the relevant documentation.
5. Open a pull request describing the HR problem solved and how it was verified.

## Reporting bugs

Describe the steps, the expected and actual result, and attach a **synthetic** file that reproduces
the problem. Logs in `%LOCALAPPDATA%\HRFlow\logs` contain no employee data and can be attached.
