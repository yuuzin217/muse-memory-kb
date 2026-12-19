# Example AGENTS.md cross-reference rule (muse-memory-kb)

English summary with Japanese notes. Adjust paths to your environment.

## Daily logs / Markdown KB lookup

- **Source of truth** remains Markdown on disk. The SQLite file is a **derived index** only; rebuilding is allowed.
- **English**: Before searching, rebuild if needed (`muse-memory-kb build …`). Use **`search`** to list section ids, paths, line ranges, and snippets; use **`get <id>`** for one section body. Do not `grep` entire log trees or read whole files when the index suffices.
- **日本語**: 検索前に必要なら `build`。`search` で節 id・パス・行範囲・抜粋だけ得て、本文は `get` で1節だけ読む。インデックスで足りるのに全ファイル grep／丸読みしない。
- **Muse daily logs**: `--profile muse`, folder of `YYYY-MM-DD.md`, DB path of your choice (e.g. `~/workspace/memory-kb/memory.db`).
- **Other Markdown corpora**: `--profile generic` for recursive `.md`; aggregate on `docs` (`COUNT`, `json_extract(meta, …)`), not per-section duplication.
- **Skill**: see `docs/skill/SKILL.md` in the `muse-memory-kb` repo for command details and JSON output.