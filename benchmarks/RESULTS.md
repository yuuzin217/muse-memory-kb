# muse-memory-kb benchmarks
- Generated: 2026-12-22T11:02:31+09:00
- Git commit: `84deecf37b2ebd0d2be9b51b25b098cec11fe4ef`
- Python: 3.14.2 (main, Dec  9 2025, 19:03:28) [Clang 21.1.4 ]
- SQLite: 3.50.4
- grep: grep (GNU grep) 3.11
- ripgrep: ripgrep 14.1.0
- OS: Linux-7.0.0-58-generic-x86_64-with-glibc2.39

## Reproduce

```bash
/home/hatch/workspace/tools/python-standalone/bin/python3 benchmarks/run_benchmark.py --scales 58,580
```

> Timings use a **first-run** sample (page cache may be warm from corpus generation/build), then 3 warm-up iterations, then interleaved measured iterations. Track A uses subprocess CLIs; Track B uses in-process Python APIs for SQLite and Markdown scan. grep/ripgrep Stage 1 is always subprocess; Track A Stage 2 uses `md_scan --section-body`, Track B uses in-process section extraction. ripgrep is omitted if `rg` is not installed.

## Scale 58 files
- Files: 58, sections: 4644, corpus MB: 17.99
- Build: 8107.8 ms
- DB size: 88.06 MB vs Markdown 17.99 MB (×4.89)

### Query hit counts (measured)

- q1_rare: 5 sections
- q2_mid: 93 sections
- q3_high: 1161 sections
- q4_and_high: 5 sections
- q5_jp2: 56 sections
- q6_and_jp2: 10 sections

### Query timings (median ms, IQR)

| Query | Track | Method | Stage1 med (IQR) | Stage2 med (IQR) | Hits | Scan | Break-even vs SQLite (same track) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| q1_rare | A | grep | 37.27 (2.11) | 116.13 (14.27) | 5 |  | N/A |
| q1_rare | A | md_scan_cli | 313.25 (44.04) | 110.70 (16.72) | 5 |  | 41 |
| q1_rare | A | rg | 27.36 (1.94) | 109.94 (13.96) | 5 |  | N/A |
| q1_rare | A | sqlite_cli | 115.01 (16.14) | 111.15 (13.51) | 5 | FTS5 |  |
| q1_rare | B | grep | 36.28 (1.88) | 2.24 (0.09) | 5 |  | 239 |
| q1_rare | B | md_scan_api | 165.97 (10.32) | 0.00 (0.00) | 5 |  | 50 |
| q1_rare | B | rg | 26.76 (2.55) | 2.22 (0.20) | 5 |  | 332 |
| q1_rare | B | sqlite_api | 2.30 (0.12) | 0.89 (0.09) | 5 | FTS5 |  |
| q2_mid | A | grep | 130.52 (7.93) | 110.50 (17.02) | 93 |  | 4072 |
| q2_mid | A | md_scan_cli | 315.45 (26.53) | 105.98 (35.63) | 93 |  | 44 |
| q2_mid | A | rg | 128.27 (6.96) | 108.94 (17.60) | 93 |  | N/A |
| q2_mid | A | sqlite_cli | 128.53 (18.78) | 110.49 (9.31) | 93 | FTS5 |  |
| q2_mid | B | grep | 129.65 (16.61) | 2.43 (0.20) | 93 |  | 71 |
| q2_mid | B | md_scan_api | 164.39 (22.09) | 0.00 (0.00) | 93 |  | 55 |
| q2_mid | B | rg | 128.01 (19.98) | 2.40 (0.11) | 93 |  | 72 |
| q2_mid | B | sqlite_api | 14.82 (2.05) | 0.94 (0.07) | 93 | FTS5 |  |
| q3_high | A | grep | 193.27 (5.32) | 106.50 (13.39) | 1161 |  | N/A |
| q3_high | A | md_scan_cli | 305.86 (12.04) | 106.66 (7.53) | 1161 |  | N/A |
| q3_high | A | rg | 186.82 (9.38) | 107.35 (18.71) | 1161 |  | N/A |
| q3_high | A | sqlite_cli | 325.47 (20.55) | 109.38 (5.51) | 1161 | FTS5 |  |
| q3_high | B | grep | 193.58 (7.06) | 2.77 (0.25) | 1161 |  | N/A |
| q3_high | B | md_scan_api | 171.46 (6.06) | 0.00 (0.00) | 1161 |  | N/A |
| q3_high | B | rg | 188.61 (10.30) | 2.73 (0.36) | 1161 |  | N/A |
| q3_high | B | sqlite_api | 196.15 (20.58) | 1.07 (0.15) | 1161 | FTS5 |  |
| q4_and_high | A | grep | 356.37 (13.68) | 113.34 (42.05) | 5 |  | 34 |
| q4_and_high | A | md_scan_cli | 311.85 (21.31) | 108.24 (14.96) | 5 |  | 42 |
| q4_and_high | A | rg | 343.46 (27.09) | 112.88 (19.25) | 5 |  | 36 |
| q4_and_high | A | sqlite_cli | 114.31 (13.80) | 109.66 (8.98) | 5 | FTS5 |  |
| q4_and_high | B | grep | 361.45 (37.96) | 2.13 (0.14) | 5 |  | 23 |
| q4_and_high | B | md_scan_api | 160.05 (18.08) | 0.00 (0.00) | 5 |  | 52 |
| q4_and_high | B | rg | 344.45 (26.25) | 2.15 (0.13) | 5 |  | 24 |
| q4_and_high | B | sqlite_api | 3.24 (0.48) | 0.91 (0.11) | 5 | FTS5 |  |
| q5_jp2 | A | grep | 129.42 (21.40) | 109.83 (27.03) | 56 |  | N/A |
| q5_jp2 | A | md_scan_cli | 302.38 (11.25) | 107.74 (4.28) | 56 |  | 69 |
| q5_jp2 | A | rg | 122.16 (8.22) | 107.81 (3.39) | 56 |  | N/A |
| q5_jp2 | A | sqlite_cli | 184.74 (10.18) | 110.59 (4.52) | 56 | SCAN |  |
| q5_jp2 | B | grep | 129.58 (8.94) | 2.58 (0.27) | 56 |  | 144 |
| q5_jp2 | B | md_scan_api | 168.33 (18.51) | 0.00 (0.00) | 56 |  | 85 |
| q5_jp2 | B | rg | 117.75 (7.65) | 2.48 (0.16) | 56 |  | 181 |
| q5_jp2 | B | sqlite_api | 72.91 (1.90) | 1.01 (0.09) | 56 | SCAN |  |
| q6_and_jp2 | A | grep | 164.39 (7.92) | 105.95 (6.56) | 10 |  | N/A |
| q6_and_jp2 | A | md_scan_cli | 302.10 (25.88) | 104.90 (4.86) | 10 |  | 67 |
| q6_and_jp2 | A | rg | 159.50 (6.24) | 103.75 (3.25) | 10 |  | N/A |
| q6_and_jp2 | A | sqlite_cli | 180.33 (7.43) | 106.24 (3.75) | 10 | SCAN |  |
| q6_and_jp2 | B | grep | 166.51 (12.81) | 2.52 (0.22) | 10 |  | 85 |
| q6_and_jp2 | B | md_scan_api | 167.14 (9.41) | 0.00 (0.00) | 10 |  | 84 |
| q6_and_jp2 | B | rg | 159.48 (9.25) | 2.65 (0.28) | 10 |  | 91 |
| q6_and_jp2 | B | sqlite_api | 70.08 (4.52) | 0.95 (0.04) | 10 | SCAN |  |
| q7_monthly | A | md_scan_cli | 287.96 (11.26) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | sqlite_cli | 130.46 (12.96) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | md_scan_api | 156.32 (6.93) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | sqlite_api | 17.73 (3.77) | 0.00 (0.00) |  |  |  |

## Scale 580 files
- Files: 580, sections: 47317, corpus MB: 179.92
- Build: 144939.7 ms
- DB size: 828.22 MB vs Markdown 179.92 MB (×4.60)

### Query hit counts (measured)

- q1_rare: 47 sections
- q2_mid: 946 sections
- q3_high: 11829 sections
- q4_and_high: 5 sections
- q5_jp2: 483 sections
- q6_and_jp2: 10 sections

### Query timings (median ms, IQR)

| Query | Track | Method | Stage1 med (IQR) | Stage2 med (IQR) | Hits | Scan | Break-even vs SQLite (same track) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| q1_rare | A | grep | 227.44 (4.67) | 107.50 (4.53) | 47 |  | 1426 |
| q1_rare | A | md_scan_cli | 2058.75 (71.78) | 107.40 (5.02) | 47 |  | 75 |
| q1_rare | A | rg | 173.21 (20.79) | 109.09 (12.30) | 47 |  | 3055 |
| q1_rare | A | sqlite_cli | 125.76 (10.96) | 112.38 (7.30) | 47 | FTS5 |  |
| q1_rare | B | grep | 228.55 (10.12) | 3.88 (0.25) | 47 |  | 661 |
| q1_rare | B | md_scan_api | 1573.82 (33.76) | 0.00 (0.00) | 47 |  | 93 |
| q1_rare | B | rg | 171.98 (16.24) | 3.81 (0.22) | 47 |  | 890 |
| q1_rare | B | sqlite_api | 9.11 (0.94) | 0.98 (0.16) | 47 | FTS5 |  |
| q2_mid | A | grep | 1373.61 (53.80) | 113.58 (12.61) | 946 |  | 134 |
| q2_mid | A | md_scan_cli | 2279.17 (143.92) | 112.08 (13.37) | 946 |  | 73 |
| q2_mid | A | rg | 1273.97 (56.49) | 112.46 (17.11) | 946 |  | 147 |
| q2_mid | A | sqlite_cli | 283.91 (15.79) | 114.16 (13.12) | 946 | FTS5 |  |
| q2_mid | B | grep | 1378.73 (90.10) | 2.77 (0.25) | 946 |  | 119 |
| q2_mid | B | md_scan_api | 1638.73 (111.63) | 0.00 (0.00) | 946 |  | 98 |
| q2_mid | B | rg | 1273.74 (55.99) | 2.76 (0.14) | 946 |  | 130 |
| q2_mid | B | sqlite_api | 157.07 (11.87) | 1.11 (0.12) | 946 | FTS5 |  |
| q3_high | A | grep | 2039.19 (67.13) | 114.65 (16.05) | 11829 |  | N/A |
| q3_high | A | md_scan_cli | 2200.76 (198.40) | 114.34 (18.90) | 11829 |  | N/A |
| q3_high | A | rg | 1929.06 (97.36) | 113.18 (9.01) | 11829 |  | N/A |
| q3_high | A | sqlite_cli | 2450.39 (94.88) | 110.07 (7.24) | 11829 | FTS5 |  |
| q3_high | B | grep | 2005.47 (68.29) | 3.77 (0.32) | 11829 |  | N/A |
| q3_high | B | md_scan_api | 1873.22 (224.74) | 0.00 (0.00) | 11829 |  | N/A |
| q3_high | B | rg | 1928.72 (61.22) | 3.86 (0.20) | 11829 |  | N/A |
| q3_high | B | sqlite_api | 2146.30 (73.81) | 1.76 (0.09) | 11829 | FTS5 |  |
| q4_and_high | A | grep | 3532.73 (116.05) | 111.63 (7.41) | 5 |  | 43 |
| q4_and_high | A | md_scan_cli | 2299.76 (219.88) | 116.00 (20.47) | 5 |  | 68 |
| q4_and_high | A | rg | 3329.74 (63.64) | 111.19 (21.94) | 5 |  | 46 |
| q4_and_high | A | sqlite_cli | 142.23 (67.09) | 111.15 (11.07) | 5 | FTS5 |  |
| q4_and_high | B | grep | 3523.95 (62.26) | 3.66 (0.38) | 5 |  | 42 |
| q4_and_high | B | md_scan_api | 1758.77 (172.98) | 0.00 (0.00) | 5 |  | 83 |
| q4_and_high | B | rg | 3363.07 (240.02) | 3.73 (0.26) | 5 |  | 44 |
| q4_and_high | B | sqlite_api | 6.90 (0.36) | 0.94 (0.04) | 5 | FTS5 |  |
| q5_jp2 | A | grep | 1095.37 (49.03) | 112.34 (10.30) | 483 |  | 557 |
| q5_jp2 | A | md_scan_cli | 2311.47 (137.33) | 110.63 (46.49) | 483 |  | 99 |
| q5_jp2 | A | rg | 984.79 (47.61) | 109.88 (12.43) | 483 |  | 967 |
| q5_jp2 | A | sqlite_cli | 834.81 (83.67) | 108.31 (6.93) | 483 | SCAN |  |
| q5_jp2 | B | grep | 1085.60 (95.63) | 2.72 (0.23) | 483 |  | 412 |
| q5_jp2 | B | md_scan_api | 1663.01 (130.97) | 0.00 (0.00) | 483 |  | 156 |
| q5_jp2 | B | rg | 955.80 (32.54) | 2.69 (0.13) | 483 |  | 651 |
| q5_jp2 | B | sqlite_api | 733.01 (57.89) | 1.04 (0.08) | 483 | SCAN |  |
| q6_and_jp2 | A | grep | 1202.02 (45.07) | 110.22 (9.91) | 10 |  | 382 |
| q6_and_jp2 | A | md_scan_cli | 2322.61 (210.29) | 110.52 (13.78) | 10 |  | 97 |
| q6_and_jp2 | A | rg | 1046.39 (25.54) | 115.99 (17.85) | 10 |  | 646 |
| q6_and_jp2 | A | sqlite_cli | 821.85 (71.93) | 111.43 (11.01) | 10 | SCAN |  |
| q6_and_jp2 | B | grep | 1214.03 (29.09) | 2.63 (0.12) | 10 |  | 278 |
| q6_and_jp2 | B | md_scan_api | 1637.18 (52.69) | 0.00 (0.00) | 10 |  | 154 |
| q6_and_jp2 | B | rg | 1043.91 (21.74) | 2.67 (0.12) | 10 |  | 411 |
| q6_and_jp2 | B | sqlite_api | 691.22 (20.97) | 0.98 (0.08) | 10 | SCAN |  |
| q7_monthly | A | md_scan_cli | 2054.14 (80.28) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | sqlite_cli | 283.78 (8.93) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | md_scan_api | 1505.96 (29.53) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | sqlite_api | 168.03 (6.16) | 0.00 (0.00) |  |  |  |

## Scope

Synthetic corpus; not representative of production muse logs. First-run samples assume a warm page cache unless you cold-boot the host. Track A / B differ only in SQLite and Markdown invocation (CLI vs API); grep/rg Stage 1 is subprocess on both tracks (Track A Stage 2 via `md_scan --section-body`, Track B in-process). `md_scan_api` Stage 2 median near zero reuses bodies loaded in Stage 1. Break-even is stage-1 queries to repay build cost vs the same-track SQLite baseline (Track A: sqlite_cli, Track B: sqlite_api); N/A means SQLite is not faster per query.
