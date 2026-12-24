# muse-memory-kb benchmarks

Synthetic corpus and timing harness for comparing SQLite (`muse_memory_kb`) against naive Markdown scan, `grep`, and `ripgrep`.

## Quick start

From the repo root, using Python 3.11+ with `sqlite3` (FTS5):

```bash
python3 benchmarks/gen_corpus.py --out benchmarks/corpus/scale-58 --files 58
python3 muse_memory_kb.py build benchmarks/corpus/scale-58 /tmp/bench.db --profile muse
python3 benchmarks/md_scan.py benchmarks/corpus/scale-58 "Redis"
python3 benchmarks/run_benchmark.py --scales 58
```

`run_benchmark.py` regenerates the corpus per scale, builds the DB, measures timings, then runs a **correctness gate** (all backends with aggregate support must agree on hit sets, stage-2 bodies, and monthly aggregates). On success it writes:

- `benchmarks/RESULTS.md` — summary tables
- `benchmarks/results/raw-<timestamp>.json` — full numbers (gitignored)

Corpus and result artifacts under `benchmarks/corpus/` and `benchmarks/results/` are gitignored.

## Tracks

| Track | SQLite | Markdown scan | grep / rg |
| ----- | ------ | ------------- | --------- |
| **A** | `muse_memory_kb.py` CLI (`search` / `get` / `sql`) | `md_scan.py` subprocess | subprocess |
| **B** | `muse_memory_kb.search` / `get` in-process | `md_scan` import | subprocess Stage 1; in-process Stage 2 |

grep/ripgrep Stage 1 is always subprocess. Track A Stage 2 uses `md_scan --section-body`; Track B uses in-process `extract_section`. grep/rg are omitted from **q7** monthly aggregate. If `rg` is not on `PATH`, ripgrep rows are omitted.

## Work definition (two stages)

1. **Stage 1** — List candidate sections. Hits are sections keyed by `(path, start_line, end_line)`; all tools must return the same set.
2. **Stage 2** — Fetch the full body of the first hit in **key sort order** (not relevance rank). Each method uses its own Stage 1 result (CLI/API keys or subprocess match lines); subprocess search tools read **one file** via `md_scan --section-body`, while the in-process Markdown scan API reuses bodies already loaded during Stage 1 (Stage 2 timing is effectively extraction only).

Aggregate query **q7** counts sections per `YYYY-MM` from filenames; no stage 2.

## Queries

Defined in `manifest.json` when the corpus is generated (seed-controlled DF):

1. Rare single term (~0.1% of sections)
2. Medium DF (~2%)
3. High DF (~25%)
4. Two high-DF terms AND (exactly 5 co-occurring sections)
5. Two-character Japanese (LIKE / scan fallback)
6. Two-char + long token AND (10 sections; LIKE path for SQLite)
7. Monthly section counts

## Reading RESULTS.md

- **first-run** row in JSON: one sample after corpus build (page cache often warm; not a cold-boot metric).
- **median (IQR)**: 15 iterations at 58/580 files, 5 at 5,800; iterations are **interleaved** across backends per query.
- **Scan**: SQLite `EXPLAIN QUERY PLAN` → `FTS5` vs table `SCAN` (LIKE).
- **Breakeven**: `ceil(build_ms / (method_median − same_track_sqlite_median))` per search query (Track A vs `sqlite_cli`, Track B vs `sqlite_api`); `N/A` if SQLite is not faster. Omitted on SQLite rows.
- **Output size** (raw JSON only; not shown in RESULTS.md): UTF-8 bytes, characters, and estimated tokens (`non_ascii_chars + ascii_chars / 4`). **Stage 1** uses each method’s raw output (CLI stdout, in-process JSON, or grep/rg line text). **Stage 2** uses the extracted section body for the first hit (same text across methods by specification; not Stage 1 payloads).

## Scales

```bash
python3 benchmarks/run_benchmark.py --scales 58,580,5800
```

Large scales are slow; use `--gate-only` to validate correctness without timing (does not rewrite `RESULTS.md` or raw JSON).

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

`tests/test_benchmarks.py` checks deterministic generation, the token estimator, monthly aggregate parity, and the small-corpus correctness gate.