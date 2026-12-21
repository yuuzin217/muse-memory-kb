# muse-memory-kb benchmarks
- Generated: 2026-12-22T00:48:19+09:00
- Git commit: `66c49a2f60853b169cded4f45e0964acc34331f0`
- Python: 3.14.2 (main, Dec  9 2025, 19:03:28) [Clang 21.1.4 ]
- SQLite: 3.50.4
- grep: grep (GNU grep) 3.11
- ripgrep: ripgrep 14.1.0
- OS: Linux-7.0.0-58-generic-x86_64-with-glibc2.39

## Reproduce

```bash
/home/hatch/workspace/tools/python-standalone/bin/python3 benchmarks/run_benchmark.py --scales 58,580
```

> Timings use a **first-run** sample (page cache may be warm from corpus generation/build), then 3 warm-up iterations, then interleaved measured iterations. Track A uses subprocess CLIs; Track B uses in-process Python APIs for SQLite and Markdown scan. grep and ripgrep are always subprocess on both tracks; ripgrep is omitted if `rg` is not installed.

## Scale 58 files
- Files: 58, sections: 4644, corpus MB: 17.99
- Build: 8925.0 ms
- DB size: 88.05 MB vs Markdown 17.99 MB (×4.89)

### Query hit counts (measured)

- q1_rare: 5 sections
- q2_mid: 93 sections
- q3_high: 1161 sections
- q4_and_high: 5 sections
- q5_jp2: 260 sections
- q6_and_jp2: 10 sections

### Query timings (median ms, IQR)

| Query | Track | Method | Stage1 med (IQR) | Stage2 med (IQR) | Hits | Scan | Break-even vs SQLite API |
| --- | --- | --- | --- | --- | --- | --- | --- |
| q1_rare | A | grep | 253.36 (94.72) | 2.66 (0.93) | 5 |  | 36 |
| q1_rare | A | md_scan_cli | 472.60 (65.84) | 148.96 (43.58) | 5 |  | 19 |
| q1_rare | A | rg | 233.16 (79.54) | 2.50 (1.25) | 5 |  | 39 |
| q1_rare | A | sqlite_cli | 176.83 (20.10) | 142.56 (39.76) | 5 | FTS5 |  |
| q1_rare | B | grep | 239.35 (72.30) | 2.69 (1.45) | 5 |  | 38 |
| q1_rare | B | md_scan_api | 223.61 (48.18) | 0.00 (0.00) | 5 |  | 41 |
| q1_rare | B | rg | 233.53 (63.77) | 2.50 (0.24) | 5 |  | 39 |
| q1_rare | B | sqlite_api | 2.62 (0.22) | 0.90 (0.13) | 5 | FTS5 |  |
| q2_mid | A | grep | 241.13 (41.59) | 2.80 (0.48) | 93 |  | 40 |
| q2_mid | A | md_scan_cli | 428.95 (99.94) | 134.96 (34.24) | 93 |  | 22 |
| q2_mid | A | rg | 243.81 (50.60) | 2.83 (0.36) | 93 |  | 40 |
| q2_mid | A | sqlite_cli | 184.53 (33.85) | 146.97 (37.45) | 93 | FTS5 |  |
| q2_mid | B | grep | 264.32 (40.83) | 2.77 (0.32) | 93 |  | 37 |
| q2_mid | B | md_scan_api | 238.00 (40.51) | 0.00 (0.00) | 93 |  | 41 |
| q2_mid | B | rg | 249.91 (65.94) | 2.71 (0.46) | 93 |  | 39 |
| q2_mid | B | sqlite_api | 17.30 (26.76) | 0.94 (0.13) | 93 | FTS5 |  |
| q3_high | A | grep | 211.36 (12.37) | 3.40 (0.20) | 1161 |  | 494 |
| q3_high | A | md_scan_cli | 310.86 (14.58) | 106.72 (4.10) | 1161 |  | 76 |
| q3_high | A | rg | 198.29 (7.62) | 3.23 (0.13) | 1161 |  | 1783 |
| q3_high | A | sqlite_cli | 321.96 (14.67) | 110.51 (5.93) | 1161 | FTS5 |  |
| q3_high | B | grep | 207.02 (15.15) | 3.31 (0.29) | 1161 |  | 650 |
| q3_high | B | md_scan_api | 181.11 (7.34) | 0.00 (0.00) | 1161 |  | N/A |
| q3_high | B | rg | 200.44 (13.87) | 3.34 (0.26) | 1161 |  | 1247 |
| q3_high | B | sqlite_api | 193.28 (6.38) | 1.06 (0.04) | 1161 | FTS5 |  |
| q4_and_high | A | grep | 208.54 (13.34) | 2.80 (0.12) | 5 |  | 44 |
| q4_and_high | A | md_scan_cli | 306.99 (10.80) | 106.97 (5.63) | 5 |  | 30 |
| q4_and_high | A | rg | 193.19 (17.44) | 2.83 (0.17) | 5 |  | 48 |
| q4_and_high | A | sqlite_cli | 115.74 (8.31) | 109.75 (8.86) | 5 | FTS5 |  |
| q4_and_high | B | grep | 209.63 (6.73) | 2.78 (0.14) | 5 |  | 44 |
| q4_and_high | B | md_scan_api | 154.94 (4.08) | 0.00 (0.00) | 5 |  | 59 |
| q4_and_high | B | rg | 195.39 (21.71) | 2.84 (0.20) | 5 |  | 47 |
| q4_and_high | B | sqlite_api | 3.35 (0.31) | 0.89 (0.14) | 5 | FTS5 |  |
| q5_jp2 | A | grep | 192.86 (21.26) | 2.80 (0.24) | 260 |  | 86 |
| q5_jp2 | A | md_scan_cli | 316.38 (13.80) | 108.50 (4.44) | 260 |  | 40 |
| q5_jp2 | A | rg | 177.50 (6.36) | 2.77 (0.19) | 260 |  | 100 |
| q5_jp2 | A | sqlite_cli | 209.70 (12.72) | 112.19 (9.42) | 260 | SCAN |  |
| q5_jp2 | B | grep | 197.47 (6.86) | 2.82 (0.24) | 260 |  | 82 |
| q5_jp2 | B | md_scan_api | 163.81 (10.47) | 0.00 (0.00) | 260 |  | 118 |
| q5_jp2 | B | rg | 179.37 (8.36) | 2.81 (0.18) | 260 |  | 98 |
| q5_jp2 | B | sqlite_api | 87.90 (7.28) | 1.00 (0.04) | 260 | SCAN |  |
| q6_and_jp2 | A | grep | 206.66 (10.64) | 2.68 (0.20) | 10 |  | 67 |
| q6_and_jp2 | A | md_scan_cli | 316.24 (15.32) | 107.50 (18.40) | 10 |  | 37 |
| q6_and_jp2 | A | rg | 191.87 (11.63) | 2.70 (0.27) | 10 |  | 75 |
| q6_and_jp2 | A | sqlite_cli | 188.89 (16.71) | 110.99 (7.36) | 10 | SCAN |  |
| q6_and_jp2 | B | grep | 208.42 (10.77) | 2.66 (0.36) | 10 |  | 66 |
| q6_and_jp2 | B | md_scan_api | 165.24 (11.86) | 0.00 (0.00) | 10 |  | 97 |
| q6_and_jp2 | B | rg | 193.05 (8.40) | 2.75 (0.29) | 10 |  | 75 |
| q6_and_jp2 | B | sqlite_api | 72.50 (4.16) | 0.95 (0.04) | 10 | SCAN |  |
| q7_monthly | A | grep | 145.34 (6.94) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | md_scan_cli | 308.83 (25.85) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | rg | 153.22 (13.95) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | sqlite_cli | 133.24 (14.25) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | grep | 152.26 (14.10) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | md_scan_api | 150.85 (18.24) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | rg | 149.26 (14.38) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | sqlite_api | 17.32 (1.67) | 0.00 (0.00) |  |  |  |

## Scale 580 files
- Files: 580, sections: 47317, corpus MB: 179.92
- Build: 123317.7 ms
- DB size: 828.12 MB vs Markdown 179.92 MB (×4.60)

### Query hit counts (measured)

- q1_rare: 47 sections
- q2_mid: 946 sections
- q3_high: 11829 sections
- q4_and_high: 5 sections
- q5_jp2: 2394 sections
- q6_and_jp2: 10 sections

### Query timings (median ms, IQR)

| Query | Track | Method | Stage1 med (IQR) | Stage2 med (IQR) | Hits | Scan | Break-even vs SQLite API |
| --- | --- | --- | --- | --- | --- | --- | --- |
| q1_rare | A | grep | 1611.63 (42.04) | 4.15 (0.53) | 47 |  | 77 |
| q1_rare | A | md_scan_cli | 2401.63 (73.99) | 108.82 (7.93) | 47 |  | 52 |
| q1_rare | A | rg | 1551.06 (98.26) | 4.14 (0.29) | 47 |  | 80 |
| q1_rare | A | sqlite_cli | 140.02 (20.32) | 112.79 (6.68) | 47 | FTS5 |  |
| q1_rare | B | grep | 1594.74 (52.87) | 4.12 (0.22) | 47 |  | 78 |
| q1_rare | B | md_scan_api | 1610.91 (153.84) | 0.00 (0.00) | 47 |  | 77 |
| q1_rare | B | rg | 1541.10 (57.59) | 4.11 (0.73) | 47 |  | 81 |
| q1_rare | B | sqlite_api | 8.84 (0.79) | 1.01 (0.51) | 47 | FTS5 |  |
| q2_mid | A | grep | 1726.25 (122.80) | 3.14 (0.12) | 946 |  | 79 |
| q2_mid | A | md_scan_cli | 2377.89 (156.24) | 110.22 (6.71) | 946 |  | 56 |
| q2_mid | A | rg | 1611.37 (139.98) | 3.07 (0.29) | 946 |  | 85 |
| q2_mid | A | sqlite_cli | 288.37 (27.14) | 110.57 (19.78) | 946 | FTS5 |  |
| q2_mid | B | grep | 1732.70 (83.82) | 3.16 (0.20) | 946 |  | 79 |
| q2_mid | B | md_scan_api | 1589.36 (159.23) | 0.00 (0.00) | 946 |  | 86 |
| q2_mid | B | rg | 1657.94 (66.61) | 3.16 (0.13) | 946 |  | 82 |
| q2_mid | B | sqlite_api | 152.41 (13.56) | 1.06 (0.08) | 946 | FTS5 |  |
| q3_high | A | grep | 1943.63 (69.56) | 4.48 (0.68) | 11829 |  | N/A |
| q3_high | A | md_scan_cli | 2393.60 (106.62) | 105.35 (11.85) | 11829 |  | 652 |
| q3_high | A | rg | 1802.61 (79.40) | 4.43 (0.31) | 11829 |  | N/A |
| q3_high | A | sqlite_cli | 2337.10 (221.26) | 111.78 (18.35) | 11829 | FTS5 |  |
| q3_high | B | grep | 1931.24 (73.19) | 4.47 (0.41) | 11829 |  | N/A |
| q3_high | B | md_scan_api | 1678.92 (74.20) | 0.01 (0.00) | 11829 |  | N/A |
| q3_high | B | rg | 1853.99 (88.79) | 4.26 (0.14) | 11829 |  | N/A |
| q3_high | B | sqlite_api | 2204.42 (145.72) | 1.58 (0.13) | 11829 | FTS5 |  |
| q4_and_high | A | grep | 2029.31 (52.76) | 2.96 (0.12) | 5 |  | 61 |
| q4_and_high | A | md_scan_cli | 2357.68 (90.09) | 107.12 (8.44) | 5 |  | 53 |
| q4_and_high | A | rg | 1865.49 (128.67) | 3.10 (0.37) | 5 |  | 67 |
| q4_and_high | A | sqlite_cli | 119.20 (20.35) | 108.63 (5.86) | 5 | FTS5 |  |
| q4_and_high | B | grep | 2020.89 (47.13) | 3.06 (0.39) | 5 |  | 62 |
| q4_and_high | B | md_scan_api | 1582.20 (56.26) | 0.00 (0.00) | 5 |  | 79 |
| q4_and_high | B | rg | 1866.13 (137.08) | 3.06 (0.16) | 5 |  | 67 |
| q4_and_high | B | sqlite_api | 7.12 (0.55) | 0.91 (0.08) | 5 | FTS5 |  |
| q5_jp2 | A | grep | 1973.13 (66.12) | 3.65 (0.41) | 2394 |  | 118 |
| q5_jp2 | A | md_scan_cli | 2410.74 (159.30) | 105.21 (6.00) | 2394 |  | 83 |
| q5_jp2 | A | rg | 1725.77 (56.44) | 3.64 (0.30) | 2394 |  | 154 |
| q5_jp2 | A | sqlite_cli | 1059.52 (90.51) | 109.43 (10.18) | 2394 | SCAN |  |
| q5_jp2 | B | grep | 2032.00 (57.39) | 3.63 (0.26) | 2394 |  | 112 |
| q5_jp2 | B | md_scan_api | 1606.63 (139.54) | 0.00 (0.00) | 2394 |  | 181 |
| q5_jp2 | B | rg | 1778.75 (93.91) | 3.64 (0.33) | 2394 |  | 145 |
| q5_jp2 | B | sqlite_api | 922.47 (29.08) | 1.24 (0.17) | 2394 | SCAN |  |
| q6_and_jp2 | A | grep | 2013.69 (109.24) | 2.73 (0.10) | 10 |  | 95 |
| q6_and_jp2 | A | md_scan_cli | 2409.95 (194.29) | 115.44 (18.63) | 10 |  | 73 |
| q6_and_jp2 | A | rg | 1767.23 (74.83) | 2.77 (0.17) | 10 |  | 117 |
| q6_and_jp2 | A | sqlite_cli | 843.40 (33.47) | 112.25 (12.60) | 10 | SCAN |  |
| q6_and_jp2 | B | grep | 2009.22 (128.70) | 2.89 (0.44) | 10 |  | 96 |
| q6_and_jp2 | B | md_scan_api | 1593.08 (134.32) | 0.00 (0.00) | 10 |  | 141 |
| q6_and_jp2 | B | rg | 1746.12 (47.11) | 2.85 (0.16) | 10 |  | 120 |
| q6_and_jp2 | B | sqlite_api | 712.30 (33.89) | 0.97 (0.03) | 10 | SCAN |  |
| q7_monthly | A | grep | 1471.61 (62.34) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | md_scan_cli | 2343.39 (65.57) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | rg | 1476.83 (60.34) | 0.00 (0.00) |  |  |  |
| q7_monthly | A | sqlite_cli | 310.22 (32.51) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | grep | 1483.97 (64.14) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | md_scan_api | 1530.44 (104.20) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | rg | 1456.63 (38.27) | 0.00 (0.00) |  |  |  |
| q7_monthly | B | sqlite_api | 165.39 (19.56) | 0.00 (0.00) |  |  |  |

## Scope

Synthetic corpus; not representative of production muse logs. First-run samples assume a warm page cache unless you cold-boot the host. Track A / B differ only in SQLite and Markdown invocation (CLI vs API); grep/rg are subprocess in both tracks. Break-even is the number of stage-1 queries at which the one-time build cost is repaid against that method, computed from the SQLite API median; N/A means SQLite is not faster per query.

- Scale 5,800 is planned but not included yet: at the fidelity used here the corpus is about 1.8 GB and the index about 8 GB, and a full run takes several hours in the reference environment. It will be added as a follow-up.
