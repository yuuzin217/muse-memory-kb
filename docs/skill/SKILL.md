# muse-memory-kb

Index Markdown folders into a SQLite FTS5 (trigram) knowledge base for agent workflows: **search** for light snippets, then **get** one section body.

## Tool

`muse-memory-kb` (or `python3 muse_memory_kb.py` from a checkout). Stdlib only; requires Python 3.11+ and SQLite FTS5 with trigram.

## Workflow

1. Pick profile: **`muse`** for `YYYY-MM-DD.md` in one folder; **`generic`** for recursive `.md` with optional frontmatter (`meta` on `docs`, one row per file).
2. **`build`** — full rebuild only; source folder is read-only. Output DB is atomically replaced.
3. **`stats`** — file/section counts, date range (muse), frontmatter keys (generic).
4. Answer questions: **`search`** → pick `id` → **`get`**. Use **`sql`** for aggregates on `docs` (`json_extract(meta, '$.key')`).
5. After Markdown changes, run **`build`** again.

## Commands

```bash
muse-memory-kb build <src> <db> --profile muse|generic [--json]
muse-memory-kb stats <db> [--json]
muse-memory-kb search <db> <terms...> [--limit N] [--sort rank|date] [--raw] [--json]
muse-memory-kb get <db> <section_id> [--json]
muse-memory-kb sql <db> "<SELECT ...>" [--json]
```

- Default search: whitespace-split terms, each as a phrase, **AND** combined. Use **`--raw`** for FTS5 syntax (e.g. `OR`).
- Terms starting with **`-`** must appear after **`--`** (e.g. `search <db> -- -tag`).
- Not found: search returns `[]`; get returns error exit 1 on CLI / `None` in library.

## Notes

- Section breaks: lines starting with `## ` outside fenced code blocks. Preamble before the first `## ` is stored with an empty section title (shown as `(preamble)`).
- Line numbers in results are **original file** lines (frontmatter included).
- Schema version: `PRAGMA user_version = 1`; mismatch → rebuild.