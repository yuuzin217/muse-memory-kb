# muse-memory-kb benchmarks
- Generated: 2026-12-21T10:43:02+00:00
- Git commit: `5fd20f83785cd43646adb82d51f35fb8472771a0`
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
- Build: 5616.9 ms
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
| q1_rare | A | grep | 159.70 (6.00) | 2.26 (0.14) | 5 |  |
| q1_rare | A | md_scan_cli | 252.42 (9.81) | 87.54 (5.44) | 5 |  |
| q1_rare | A | rg | 151.00 (16.67) | 2.25 (0.19) | 5 |  |
| q1_rare | A | sqlite_cli | 92.02 (5.66) | 86.90 (4.10) | 5 | FTS5 |
| q1_rare | B | grep | 161.04 (11.74) | 2.25 (0.24) | 5 |  |
| q1_rare | B | md_scan_api | 150.91 (10.91) | 0.00 (0.00) | 5 |  |
| q1_rare | B | rg | 149.76 (12.26) | 2.22 (0.09) | 5 |  |
| q1_rare | B | sqlite_api | 2.05 (0.12) | 0.68 (0.06) | 5 | FTS5 |
| q2_mid | A | grep | 152.20 (3.75) | 2.45 (0.21) | 93 |  |
| q2_mid | A | md_scan_cli | 256.16 (24.39) | 85.82 (7.05) | 93 |  |
| q2_mid | A | rg | 153.08 (5.89) | 2.41 (0.05) | 93 |  |
| q2_mid | A | sqlite_cli | 98.31 (5.26) | 86.78 (6.49) | 93 | FTS5 |
| q2_mid | B | grep | 153.67 (7.67) | 2.45 (0.14) | 93 |  |
| q2_mid | B | md_scan_api | 148.20 (4.53) | 0.00 (0.00) | 93 |  |
| q2_mid | B | rg | 151.90 (4.67) | 2.40 (0.08) | 93 |  |
| q2_mid | B | sqlite_api | 10.63 (0.63) | 0.74 (0.05) | 93 | FTS5 |
| q3_high | A | grep | 177.47 (9.92) | 2.82 (0.23) | 1161 |  |
| q3_high | A | md_scan_cli | 257.64 (20.66) | 84.18 (8.69) | 1161 |  |
| q3_high | A | rg | 168.11 (7.61) | 2.81 (0.37) | 1161 |  |
| q3_high | A | sqlite_cli | 233.64 (10.16) | 87.77 (4.32) | 1161 | FTS5 |
| q3_high | B | grep | 174.53 (10.89) | 2.75 (0.28) | 1161 |  |
| q3_high | B | md_scan_api | 157.52 (15.45) | 0.00 (0.00) | 1161 |  |
| q3_high | B | rg | 169.55 (5.59) | 2.70 (0.40) | 1161 |  |
| q3_high | B | sqlite_api | 134.52 (5.48) | 0.88 (0.05) | 1161 | FTS5 |
| q4_and_high | A | grep | 189.23 (9.45) | 2.75 (0.22) | 5 |  |
| q4_and_high | A | md_scan_cli | 248.82 (9.38) | 84.99 (3.85) | 5 |  |
| q4_and_high | A | rg | 174.06 (10.10) | 2.74 (0.15) | 5 |  |
| q4_and_high | A | sqlite_cli | 89.52 (3.55) | 86.95 (2.86) | 5 | FTS5 |
| q4_and_high | B | grep | 190.43 (11.17) | 2.77 (0.33) | 5 |  |
| q4_and_high | B | md_scan_api | 150.11 (8.67) | 0.00 (0.00) | 5 |  |
| q4_and_high | B | rg | 173.66 (6.38) | 2.68 (0.31) | 5 |  |
| q4_and_high | B | sqlite_api | 2.68 (0.14) | 0.70 (0.05) | 5 | FTS5 |
| q5_jp2 | A | grep | 173.19 (13.80) | 2.63 (0.17) | 260 |  |
| q5_jp2 | A | md_scan_cli | 264.73 (31.30) | 88.46 (3.21) | 260 |  |
| q5_jp2 | A | rg | 160.41 (5.47) | 2.68 (0.27) | 260 |  |
| q5_jp2 | A | sqlite_cli | 158.55 (6.34) | 89.54 (6.80) | 260 | SCAN |
| q5_jp2 | B | grep | 175.38 (42.61) | 2.60 (0.18) | 260 |  |
| q5_jp2 | B | md_scan_api | 153.31 (5.86) | 0.00 (0.00) | 260 |  |
| q5_jp2 | B | rg | 158.16 (7.16) | 2.59 (0.13) | 260 |  |
| q5_jp2 | B | sqlite_api | 61.61 (2.69) | 0.82 (0.04) | 260 | SCAN |
| q6_and_jp2 | A | grep | 176.48 (5.03) | 2.48 (0.16) | 10 |  |
| q6_and_jp2 | A | md_scan_cli | 257.38 (7.57) | 84.13 (4.34) | 10 |  |
| q6_and_jp2 | A | rg | 164.91 (5.04) | 2.47 (0.13) | 10 |  |
| q6_and_jp2 | A | sqlite_cli | 139.07 (4.77) | 85.81 (2.48) | 10 | SCAN |
| q6_and_jp2 | B | grep | 177.99 (9.12) | 2.46 (0.10) | 10 |  |
| q6_and_jp2 | B | md_scan_api | 151.93 (3.35) | 0.00 (0.00) | 10 |  |
| q6_and_jp2 | B | rg | 165.10 (5.88) | 2.46 (0.19) | 10 |  |
| q6_and_jp2 | B | sqlite_api | 52.36 (2.05) | 0.80 (0.06) | 10 | SCAN |
| q7_monthly | A | grep | 132.97 (2.90) | 0.00 (0.00) |  |  |
| q7_monthly | A | md_scan_cli | 239.97 (6.46) | 0.00 (0.00) |  |  |
| q7_monthly | A | rg | 132.10 (2.90) | 0.00 (0.00) |  |  |
| q7_monthly | A | sqlite_cli | 98.39 (6.20) | 0.00 (0.00) |  |  |
| q7_monthly | B | grep | 132.41 (4.37) | 0.00 (0.00) |  |  |
| q7_monthly | B | md_scan_api | 133.53 (1.41) | 0.00 (0.00) |  |  |
| q7_monthly | B | rg | 133.94 (3.34) | 0.00 (0.00) |  |  |
| q7_monthly | B | sqlite_api | 8.61 (0.37) | 0.00 (0.00) |  |  |

## Scope

Synthetic corpus; not representative of production muse logs. First-run samples assume a warm page cache unless you cold-boot the host. Track A / B differ only in SQLite and Markdown invocation (CLI vs API); grep/rg are subprocess in both tracks.
