# muse-memory-kb

**非公式の個人ツール**です。Meta や Muse 公式製品との関係はありません。公式ロゴは使わないでください。

**正本は Markdown**、DB は **派生インデックス**です。**search（抜粋）→ get（本文）** の二段階で、エージェントのトークン消費を抑えます。

- 単一モジュール・**依存ゼロ**（Python 標準ライブラリのみ）
- **FTS5 trigram** による日本語の部分一致（2文字以下は `LIKE`）
- **`muse`**: 日次ログ（`YYYY-MM-DD.md`、`##` 節）
- **`generic`**: 任意の `.md` ツリー（簡易 YAML frontmatter 対応）

同梱: [`docs/skill/SKILL.md`](docs/skill/SKILL.md)（スキル）、[`docs/agents-rule.md`](docs/agents-rule.md)（`AGENTS.md` 用ルール例）

English: [`README.md`](README.md)

## 要件

- Python **3.11+**
- SQLite **FTS5 + trigram**（起動時に検査）
- **Linux / macOS** で検証済み。**Windows** は未検証

`build` は **全件再構築のみ**（差分 build は未対応）。

## インストール・実行

```bash
# pip（git から）
pip install "git+https://github.com/yuuzin217/muse-memory-kb"

# またはモジュールを直接実行
python3 muse_memory_kb.py --help
```

コマンド名: **`muse-memory-kb`**

## 使い方（概要）

### muse プロファイル

```bash
muse-memory-kb build ./examples/muse /tmp/muse.db --profile muse
muse-memory-kb stats /tmp/muse.db
muse-memory-kb search /tmp/muse.db "トリグラム" --limit 5
muse-memory-kb get /tmp/muse.db 5
muse-memory-kb search /tmp/muse.db "サンプル" --sort date   # rank（デフォルト）か date
```

### generic プロファイル

```bash
muse-memory-kb build ./examples/generic /tmp/generic.db --profile generic
muse-memory-kb sql /tmp/generic.db "SELECT path, title FROM docs"
muse-memory-kb search /tmp/generic.db "Overview frontmatter"   # フレーズの AND（デフォルト）
muse-memory-kb search /tmp/generic.db "Overview OR workflow" --raw
```

`-` で始まる検索語は **フラグと誤認しないよう `--` の後**に置きます:

```bash
muse-memory-kb search /tmp/muse.db -- -TODO fixme
```

### JSON

全サブコマンドで `--json`（成功時は stdout のみ、エラーは stderr に `{"error": "..."}`）。

```bash
muse-memory-kb stats /tmp/muse.db --json
muse-memory-kb search /tmp/muse.db "demo" --json
```

## ライブラリ API

`build` / `search` / `get` / `stats` を import して利用できます（`sql` は CLI のみ）。

```python
import muse_memory_kb as kb

kb.build("examples/muse", "muse.db", profile="muse")
kb.search("muse.db", "サンプル", limit=10, raw=False, sort="rank")
kb.get("muse.db", section_id=5)
kb.stats("muse.db")
```

## スキーマ

テーブルは2つ：`docs`（`id`, `path`, `title`, `date`, `meta` は JSON テキスト）と `sections`（`id`, `doc_id`, `title`, `start_line`, `end_line`, `body`）。節のタイトルと本文には FTS5 trigram の索引が付きます。参照は `sql` サブコマンドで。

## テスト

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

## ベンチマーク

Markdown の全走査（素朴な Python 走査、`grep`、`ripgrep`）とこの SQLite インデックスを比べる再現可能なベンチマークが [`benchmarks/`](benchmarks/README.md) にあります。全方式が同じ節単位のヒットを返すことを正しさゲートで保証し、インデックスの構築コストを含めた損益分岐クエリ数も出しています。

実測結果は [`benchmarks/RESULTS.md`](benchmarks/RESULTS.md) です。基準 VM の合成コーパス 580 ファイル（47,317 節）では、稀な語の検索が SQLite API で約 9 ms、素朴な走査で約 1.5 秒でした。インデックス側のコストは初回の構築が約 2.4 分、サイズは Markdown の約 4.6 倍です。

## ライセンス

MIT — [LICENSE](LICENSE)