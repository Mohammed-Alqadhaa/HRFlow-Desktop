"""PyInstaller entry point."""

import sys

import hrflow  # noqa: F401  - selects the Polars runtime before anything imports Polars
from hrflow.app.main import main

if __name__ == "__main__":
    sys.exit(main())
