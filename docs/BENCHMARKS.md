# Benchmarks

Measured on 2026-11-04 with `benchmarks/run_benchmarks.py` (synthetic employee files with 15
columns; punch logs of comparable size). Every size runs in a **fresh process** pinned to two
logical CPUs with `POLARS_MAX_THREADS=2`. Peak memory is the process peak working set
(engine only — the GUI adds about 100 MB; the installed app idles at ~190 MB).

Reproduce: `python benchmarks/run_benchmarks.py --cpu-list 12,13 --profile ecore_2cores_compat`
(with `POLARS_FORCE_PKG=compat`) and `python benchmarks/run_benchmarks.py --cpu-list 0,1 --profile pcore_2threads`.
Raw results: `benchmarks/results/*.json`; tables: `python benchmarks/to_markdown.py`.

## Test machine and what it represents

The only machine available was a desktop with an **Intel Core i5-14400F** (6 performance cores +
4 efficiency cores, 32 GB RAM, Windows 11 Pro). No 4 GB / dual-core PC was available, so two
restricted profiles were used:

* **Low-end proxy** — pinned to **two efficiency cores** (Intel "Gracemont", the same core type as
  low-cost Intel N100/N200 and recent Celeron/Pentium Silver chips) and using the **portable Polars
  runtime that the installer ships**. This is the profile to use when judging behaviour on ordinary
  office PCs. Real older CPUs (e.g. 4th–6th gen dual-core i3) may be slower still.
* **Performance core** — pinned to one performance core with its two hardware threads.

RAM was not artificially limited; peak memory figures show the 4 GB target leaves ample headroom
(100,000 rows: ~320–380 MB for the engine, ~500 MB with the GUI).

## Low-end proxy: 2 efficiency cores, portable runtime (shipped configuration)

| Step | 1,000 rows | 10,000 rows | 50,000 rows | 100,000 rows |
|---|---:|---:|---:|---:|
| Import XLSX (15 cols) | 0.08 s | 0.90 s | 3.85 s | 8.28 s |
| Import CSV (15 cols) | 0.03 s | 0.24 s | 1.11 s | 2.28 s |
| Import punch log XLSX | 0.02 s | 0.19 s | 0.96 s | 2.18 s |
| Inspect | 0.37 s | 0.68 s | 1.57 s | 2.84 s |
| Clean | 0.23 s | 0.92 s | 3.51 s | 6.77 s |
| Logical validation | 0.10 s | 0.39 s | 2.16 s | 3.58 s |
| Compare (5 % changed) | 0.04 s | 0.17 s | 0.54 s | 1.01 s |
| Attendance audit (30 days) | 0.09 s | 0.59 s | 3.16 s | 5.50 s |
| Export Excel report | 0.71 s | 4.27 s | 19.59 s | 37.96 s |
| Export CSV | 0.03 s | 0.23 s | 1.19 s | 2.27 s |
| Export PDF summary | 0.86 s | 0.89 s | 0.85 s | 0.93 s |
| **Peak memory (process)** | 87 MB | 107 MB | 250 MB | 323 MB |

| UI responsiveness (clean task in background) | 10,000 rows | 100,000 rows |
|---|---:|---:|
| Longest event-loop gap | 39 ms | 47 ms |
| 95th percentile gap | 33 ms | 32 ms |

## One performance core (2 threads)

| Step | 1,000 rows | 10,000 rows | 50,000 rows | 100,000 rows |
|---|---:|---:|---:|---:|
| Import XLSX (15 cols) | 0.03 s | 0.22 s | 1.17 s | 2.36 s |
| Import CSV (15 cols) | 0.01 s | 0.07 s | 0.37 s | 0.86 s |
| Import punch log XLSX | 0.01 s | 0.06 s | 0.33 s | 0.59 s |
| Inspect | 0.14 s | 0.21 s | 0.60 s | 0.98 s |
| Clean | 0.08 s | 0.26 s | 1.34 s | 2.36 s |
| Logical validation | 0.03 s | 0.13 s | 0.65 s | 1.17 s |
| Compare (5 % changed) | 0.01 s | 0.06 s | 0.21 s | 0.41 s |
| Attendance audit (30 days) | 0.02 s | 0.17 s | 0.82 s | 1.68 s |
| Export Excel report | 0.20 s | 1.09 s | 5.75 s | 11.03 s |
| Export CSV | 0.01 s | 0.07 s | 0.46 s | 0.85 s |
| Export PDF summary | 0.29 s | 0.30 s | 0.30 s | 0.30 s |
| **Peak memory (process)** | 87 MB | 113 MB | 246 MB | 380 MB |

| UI responsiveness (clean task in background) | 10,000 rows | 100,000 rows |
|---|---:|---:|
| Longest event-loop gap | 21 ms | 42 ms |
| 95th percentile gap | 21 ms | 32 ms |

## Findings

* **Everything except the Excel report is interactive** at 100,000 rows even on the low-end proxy
  (≤ 8.3 s per step). All work runs in a background thread with a progress bar and a Cancel button.
* **The window never froze while processing**: the longest gap between 16 ms timer ticks was 47 ms
  during a 100,000-row clean. (A pytest-qt test also enforces < 250 ms during a 30,000-row run.)
  Building the results view afterwards happens on the UI thread; for 30,000 rows it is enforced to
  stay under 1.5 s.
* **Writing a large Excel report is the slowest operation** (38 s for 100,000 rows × 16 columns
  plus findings on the low-end proxy, 11 s on a performance core) because each cell is written
  individually by xlsxwriter. It runs in the background with progress and cancellation. For very
  large outputs CSV export is ~15× faster. Per-column vectorised type detection replaced a
  per-cell regular expression, but the measured gain (9.5–11.0 s across runs on a performance
  core) is within run-to-run variance; xlsxwriter's own XML generation dominates.
* **Polars runtime choice**: the portable runtime that the installer ships performed the same as
  the AVX2-optimised runtime for this workload (100,000-row clean 2.08 s vs 2.36 s on the same
  core), because most time is spent in file parsing and Python-level checks. Shipping only the
  portable runtime makes the app run on CPUs without AVX2 and saves ~160 MB.
* **Memory** grows roughly linearly (~2.5–3 KB per 15-column row including findings and the
  cleaned copy). Rows are accumulated in 20,000-row chunks during import so Python-object memory
  stays bounded.

## Not measured

* A physical 4 GB RAM machine and a clean Windows 10 installation were not available.
* Disk speed effects (network shares, HDDs) were not measured; files were on a local NVMe SSD.
