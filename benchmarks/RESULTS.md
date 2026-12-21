# muse-memory-kb benchmarks
- Generated: 2026-12-21T08:29:41+00:00
- Git commit: `3fd2fc7c9a473854dd6494e274a70228cf1db67d`
- Python: 3.14.2 (main, Dec  9 2025, 19:03:28) [Clang 21.1.4 ]
- SQLite: 3.50.4
- grep: grep (GNU grep) 3.11
- ripgrep: ripgrep 15.1.0-cursor5 (rev c3e3c2f7ec)
- OS: Linux-7.0.0-58-generic-x86_64-with-glibc2.39

## Reproduce

```bash
/home/hatch/workspace/tools/python-standalone/bin/python3 benchmarks/run_benchmark.py --scales 58
```

> Timings use a **first-run** sample (page cache may be warm from corpus generation/build), then 3 warm-up iterations, then interleaved measured iterations. Track A uses subprocess CLIs; Track B uses in-process Python APIs for SQLite and Markdown scan. grep and ripgrep are always subprocess on both tracks; ripgrep is omitted if `rg` is not installed.

## Scale 58 files
- Files: 58, sections: 4644, corpus MB: 17.99
- Build: 6384.0 ms
- DB size: 88.05 MB vs Markdown 17.99 MB (×4.89)

### Query hit counts (measured)

- q1_rare: 5 sections
- q2_mid: 93 sections
- q3_high: 1161 sections
- q4_and_high: 5 sections
- q5_jp2: 260 sections
- q6_and_jp2: 10 sections

### Query timings (median ms, IQR)

| Query | Track | Method | Stage1 med (IQR) | Stage2 med (IQR) | Hits | Scan |
| --- | --- | --- | --- | --- | --- | --- |
| q1_rare | A | grep | 298.19 (9.72) | 0.00 (0.00) | 5 |  |
| q1_rare | A | md_scan_cli | 258.62 (27.97) | 254.03 (27.62) | 5 |  |
| q1_rare | A | rg | 284.28 (8.66) | 0.00 (0.00) | 5 |  |
| q1_rare | A | sqlite_cli | 92.50 (9.96) | 90.58 (5.59) | 5 | FTS5 |
| q1_rare | B | grep | 300.25 (26.28) | 0.00 (0.00) | 5 |  |
| q1_rare | B | md_scan_api | 141.91 (3.52) | 0.00 (0.00) | 5 |  |
| q1_rare | B | rg | 287.00 (10.33) | 0.00 (0.00) | 5 |  |
| q1_rare | B | sqlite_api | 2.22 (0.29) | 0.69 (0.04) | 5 | FTS5 |
| q2_mid | A | grep | 288.38 (14.97) | 0.00 (0.00) | 93 |  |
| q2_mid | A | md_scan_cli | 256.67 (24.44) | 246.74 (11.15) | 93 |  |
| q2_mid | A | rg | 286.41 (6.13) | 0.00 (0.00) | 93 |  |
| q2_mid | A | sqlite_cli | 104.26 (8.11) | 90.36 (5.47) | 93 | FTS5 |
| q2_mid | B | grep | 288.31 (8.09) | 0.00 (0.00) | 93 |  |
| q2_mid | B | md_scan_api | 140.52 (5.33) | 0.00 (0.00) | 93 |  |
| q2_mid | B | rg | 284.64 (5.41) | 0.00 (0.00) | 93 |  |
| q2_mid | B | sqlite_api | 10.56 (0.62) | 0.72 (0.04) | 93 | FTS5 |
| q3_high | A | grep | 318.89 (41.77) | 0.00 (0.00) | 1161 |  |
| q3_high | A | md_scan_cli | 253.46 (6.04) | 251.44 (11.66) | 1161 |  |
| q3_high | A | rg | 307.94 (8.50) | 0.00 (0.00) | 1161 |  |
| q3_high | A | sqlite_cli | 231.60 (6.88) | 89.63 (3.96) | 1161 | FTS5 |
| q3_high | B | grep | 312.74 (10.66) | 0.00 (0.00) | 1161 |  |
| q3_high | B | md_scan_api | 147.79 (4.52) | 0.00 (0.00) | 1161 |  |
| q3_high | B | rg | 309.58 (17.42) | 0.00 (0.00) | 1161 |  |
| q3_high | B | sqlite_api | 134.47 (4.77) | 0.86 (0.06) | 1161 | FTS5 |
| q4_and_high | A | grep | 327.69 (36.69) | 0.00 (0.00) | 5 |  |
| q4_and_high | A | md_scan_cli | 249.64 (14.08) | 249.25 (13.16) | 5 |  |
| q4_and_high | A | rg | 311.14 (16.15) | 0.00 (0.00) | 5 |  |
| q4_and_high | A | sqlite_cli | 89.39 (4.45) | 87.25 (2.25) | 5 | FTS5 |
| q4_and_high | B | grep | 325.24 (12.42) | 0.00 (0.00) | 5 |  |
| q4_and_high | B | md_scan_api | 143.31 (6.98) | 0.00 (0.00) | 5 |  |
| q4_and_high | B | rg | 305.32 (5.17) | 0.00 (0.00) | 5 |  |
| q4_and_high | B | sqlite_api | 2.64 (0.09) | 0.69 (0.05) | 5 | FTS5 |
| q5_jp2 | A | grep | 328.45 (24.16) | 0.00 (0.00) | 260 |  |
| q5_jp2 | A | md_scan_cli | 259.27 (9.29) | 255.49 (20.61) | 260 |  |
| q5_jp2 | A | rg | 309.28 (9.69) | 0.00 (0.00) | 260 |  |
| q5_jp2 | A | sqlite_cli | 156.32 (7.22) | 88.00 (3.20) | 260 | SCAN |
| q5_jp2 | B | grep | 326.62 (14.17) | 0.00 (0.00) | 260 |  |
| q5_jp2 | B | md_scan_api | 151.04 (7.03) | 0.00 (0.00) | 260 |  |
| q5_jp2 | B | rg | 309.07 (15.27) | 0.00 (0.00) | 260 |  |
| q5_jp2 | B | sqlite_api | 62.98 (1.28) | 0.81 (0.04) | 260 | SCAN |
| q6_and_jp2 | A | grep | 335.58 (21.21) | 0.00 (0.00) | 10 |  |
| q6_and_jp2 | A | md_scan_cli | 266.60 (18.81) | 260.21 (18.88) | 10 |  |
| q6_and_jp2 | A | rg | 319.20 (8.79) | 0.00 (0.00) | 10 |  |
| q6_and_jp2 | A | sqlite_cli | 144.65 (6.31) | 88.95 (3.11) | 10 | SCAN |
| q6_and_jp2 | B | grep | 333.11 (10.36) | 0.00 (0.00) | 10 |  |
| q6_and_jp2 | B | md_scan_api | 153.38 (6.84) | 0.00 (0.00) | 10 |  |
| q6_and_jp2 | B | rg | 320.88 (7.20) | 0.00 (0.00) | 10 |  |
| q6_and_jp2 | B | sqlite_api | 52.56 (1.03) | 0.81 (0.17) | 10 | SCAN |
| q7_monthly | A | grep | 135.38 (3.61) | 0.00 (0.00) |  |  |
| q7_monthly | A | md_scan_cli | 244.63 (3.83) | 0.00 (0.00) |  |  |
| q7_monthly | A | rg | 134.79 (6.13) | 0.00 (0.00) |  |  |
| q7_monthly | A | sqlite_cli | 101.09 (19.61) | 0.00 (0.00) |  |  |
| q7_monthly | B | grep | 134.27 (5.24) | 0.00 (0.00) |  |  |
| q7_monthly | B | md_scan_api | 138.98 (7.72) | 0.00 (0.00) |  |  |
| q7_monthly | B | rg | 137.89 (6.96) | 0.00 (0.00) |  |  |
| q7_monthly | B | sqlite_api | 9.15 (1.05) | 0.00 (0.00) |  |  |

## Scope

Synthetic corpus; not representative of production muse logs. First-run samples assume a warm page cache unless you cold-boot the host. Track A / B differ only in SQLite and Markdown invocation (CLI vs API); grep/rg are subprocess in both tracks.
