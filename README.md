# md-kb

Lightweight personal tooling for indexing Markdown into SQLite (FTS5 trigram).

Keep **Markdown as the source of truth**; the database is a **derived search index**. Use a lightweight **search → get** flow so agents read snippets first and pull full section bodies only when needed.

- Single-module, **zero dependencies** (Python standard library only)
- **FTS5 trigram** tokenizer for Japanese substring search (short tokens fall back to `LIKE`)
- **`daily`** profile for daily logs (`YYYY-MM-DD.md`, `##` sections)
- **`generic`** profile for arbitrary `.md` trees with optional YAML frontmatter

Bundled docs: [`docs/skill/SKILL.md`](docs/skill/SKILL.md) (agent skill) and [`docs/agents-rule.md`](docs/agents-rule.md) (sample cross-reference rule for `AGENTS.md`).

日本語: [`README.ja.md`](README.ja.md)

## Requirements

- Python **3.11+**
- SQLite with **FTS5** and the **trigram** tokenizer (checked at startup)
- Verified on **Linux** and **macOS**; **Windows** is untested

`build` only supports **full rebuild** (no incremental updates yet).

## Install or run

```bash
# pip (from git)
pip install "git+https://github.com/yuuzin217/md-kb"

# or run the module directly
python3 md_kb.py --help
```

Console script name: **`md-kb`**.

Upgrading from `muse-memory-kb`: run `pip uninstall muse-memory-kb` first so the old console script does not remain alongside `md-kb`.

## Quick start

### Daily logs

```bash
md-kb build ./examples/daily /tmp/daily.db --profile daily
md-kb stats /tmp/daily.db
md-kb search /tmp/daily.db "トリグラム" --limit 5
md-kb get /tmp/daily.db 5
md-kb search /tmp/daily.db "サンプル" --sort date   # rank (default) or date
```

### Generic Markdown folder

```bash
md-kb build ./examples/generic /tmp/generic.db --profile generic
md-kb sql /tmp/generic.db "SELECT path, title FROM docs"
md-kb search /tmp/generic.db "Overview frontmatter"   # AND of phrases (default)
md-kb search /tmp/generic.db "Overview OR workflow" --raw
```

Search terms that **start with `-`** must come **after `--`** so they are not parsed as flags:

```bash
md-kb search /tmp/daily.db -- -TODO fixme
```

### JSON output

All subcommands accept `--json` (success → stdout only; errors → stderr as `{"error": "..."}`).

```bash
md-kb stats /tmp/daily.db --json
md-kb search /tmp/daily.db "demo" --json
```

## Library API

```python
import md_kb as kb

kb.build("examples/daily", "daily.db", profile="daily")
kb.search("daily.db", "サンプル", limit=10, raw=False, sort="rank")
kb.get("daily.db", section_id=5)
kb.stats("daily.db")
```

`sql` is CLI-only (no library function).

## Schema

Two tables: `docs` (`id`, `path`, `title`, `date`, `meta` as JSON text) and `sections` (`id`, `doc_id`, `title`, `start_line`, `end_line`, `body`), plus an FTS5 trigram index over section title and body. Query them with the `sql` subcommand.

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

## Benchmarks

A reproducible benchmark comparing Markdown full scans (naive Python scan, `grep`, `ripgrep`) against this SQLite index lives in [`benchmarks/`](benchmarks/README.md). All methods must return the same section-level hits — a correctness gate enforces it — and break-even query counts account for the index build cost.

Measured results are in [`benchmarks/RESULTS.md`](benchmarks/RESULTS.md). On the reference VM with a synthetic corpus of 580 files (47,317 sections), a rare-term search takes about 9 ms via the SQLite API versus about 1.5 s for the naive scan; the index costs a one-time build of about 2.4 minutes and is about 4.6× the Markdown size.

## License

MIT — see [LICENSE](LICENSE).