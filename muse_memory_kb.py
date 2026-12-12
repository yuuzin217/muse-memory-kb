#!/usr/bin/env python3
"""muse-memory-kb: Index Markdown into SQLite (Muse daily logs or generic folders).

Unofficial personal tooling for Muse-style daily logs. Source of truth stays Markdown;
the database is a derived search index (search → get two-step workflow).
"""

from __future__ import annotations

__version__ = "0.1.0"

import argparse
import json
import os
import re
import sys
import tempfile
from urllib.parse import quote
from typing import Any

try:
    import sqlite3
except ImportError:
    sqlite3 = None  # type: ignore

SCHEMA_VERSION = 1
SNIPPET_TOKENS = 40
DATE_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$")
SKIP_DIR_NAMES = frozenset({"node_modules"})


class MuseMemoryKBError(Exception):
    """Operational error (schema mismatch, missing FTS, invalid input, etc.)."""


def _require_sqlite3() -> None:
    if sqlite3 is None:
        sys.stderr.write(
            "This tool requires Python's sqlite3 module (SQLite with FTS5).\n"
            "Install a full Python build or use a standalone CPython that includes sqlite3.\n"
        )
        sys.exit(1)


def _check_fts_trigram() -> None:
    _require_sqlite3()
    con = sqlite3.connect(":memory:")
    try:
        con.execute(
            "CREATE VIRTUAL TABLE _fts_probe USING fts5("
            "t, tokenize='trigram')"
        )
        con.execute("INSERT INTO _fts_probe(rowid, t) VALUES (1, 'test')")
        con.execute("SELECT rowid FROM _fts_probe WHERE _fts_probe MATCH 'test'")
    except sqlite3.Error as e:
        raise MuseMemoryKBError(
            "SQLite FTS5 with trigram tokenizer is required but not available: "
            + str(e)
        ) from e
    finally:
        con.close()


def _db_uri_readonly(dbpath: str) -> str:
    path = os.path.abspath(dbpath)
    if not os.path.isfile(path):
        raise MuseMemoryKBError(f"Database not found: {dbpath}")
    return "file:" + quote(path, safe="/:") + "?mode=ro"


def connect_readonly(dbpath: str) -> sqlite3.Connection:
    _require_sqlite3()
    _check_fts_trigram()
    con = sqlite3.connect(_db_uri_readonly(dbpath), uri=True)
    con.row_factory = sqlite3.Row
    _ensure_schema_version(con)
    return con


def _ensure_schema_version(con: sqlite3.Connection) -> None:
    row = con.execute("PRAGMA user_version").fetchone()
    ver = row[0] if row else 0
    if ver != SCHEMA_VERSION:
        raise MuseMemoryKBError(
            f"Database schema version is {ver}, expected {SCHEMA_VERSION}. "
            "Run build again to recreate the index."
        )


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _in_code_fence(line: str, fence: str | None) -> tuple[str | None, bool]:
    """Update fence state; return (new_fence, was_inside_before_processing_line)."""
    stripped = line.strip()
    if fence is None:
        if stripped.startswith("```"):
            return stripped[:3], False
        if stripped.startswith("~~~"):
            return stripped[:3], False
        return None, False
    if stripped.startswith(fence):
        return None, True
    return fence, True


def split_sections(
    text: str, skip_first_lines: int = 0
) -> list[tuple[str, int, int, str]]:
    """Return (title, start_line, end_line, body). Preamble uses empty title.

    Lines up to skip_first_lines (e.g. a frontmatter block) are excluded from
    every section body, while line numbers stay relative to the original file.
    """
    lines = text.splitlines()
    sections: list[tuple[str, int, int, list[str]]] = []
    cur_title = ""
    cur_start = 1
    cur_lines: list[str] = []
    fence: str | None = None

    def flush(end_line: int) -> None:
        nonlocal cur_title, cur_start, cur_lines
        if cur_lines:
            sections.append((cur_title, cur_start, end_line, cur_lines))
        cur_lines = []

    for i, line in enumerate(lines, start=1):
        if i <= skip_first_lines:
            cur_start = i + 1
            continue
        inside_before = fence is not None
        fence, inside = _in_code_fence(line, fence)
        if (
            not inside_before
            and fence is None
            and line.startswith("## ")
        ):
            if cur_lines:
                flush(i - 1)
            cur_title = line[3:].strip()
            cur_start = i
            cur_lines = [line]
        else:
            cur_lines.append(line)

    if cur_lines:
        flush(len(lines))

    out: list[tuple[str, int, int, str]] = []
    for title, start, end, body_lines in sections:
        body = "\n".join(body_lines)
        if body.strip():
            out.append((title, start, end, body))
    return out


def _parse_scalar(value: str) -> Any:
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
        v = v[1:-1]
    lower = v.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    return v


def parse_frontmatter_and_body(text: str) -> tuple[dict[str, Any], str, int]:
    """meta, body_after_fm, fm_line_count (lines consumed at file start incl. closing ---)."""
    if not text.startswith("---"):
        return {}, text, 0
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text, 0
    fm_block = text[3:end]
    rest = text[end + 4 :]
    if rest.startswith("\r\n"):
        rest = rest[2:]
    elif rest.startswith("\n"):
        rest = rest[1:]
    meta: dict[str, Any] = {}
    for line in fm_block.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = _parse_scalar(v)
    fm_lines = fm_block.count("\n") + 1 + 1  # opening --- line + content + closing ---
    return meta, rest, fm_lines


def document_title(body: str, path: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    base = os.path.basename(path)
    if base.lower().endswith(".md"):
        base = base[:-3]
    return base


def _collect_muse_files(folder: str) -> list[str]:
    if not os.path.isdir(folder):
        raise MuseMemoryKBError(f"Source folder not found: {folder}")
    paths: list[str] = []
    for name in sorted(os.listdir(folder)):
        if not DATE_FILE.match(name):
            continue
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            paths.append(p)
    return paths


def _should_skip_dir(name: str) -> bool:
    if name.startswith("."):
        return True
    return name in SKIP_DIR_NAMES


def _collect_generic_files(folder: str) -> list[str]:
    if not os.path.isdir(folder):
        raise MuseMemoryKBError(f"Source folder not found: {folder}")
    paths: list[str] = []
    for root, dirs, files in os.walk(folder, topdown=True, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not _should_skip_dir(d))
        for name in sorted(files):
            if name.endswith(".md"):
                paths.append(os.path.join(root, name))
    return paths


def _init_schema(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        PRAGMA foreign_keys = ON;
        CREATE TABLE docs (
            id INTEGER PRIMARY KEY,
            path TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            date TEXT,
            meta TEXT
        );
        CREATE TABLE sections (
            id INTEGER PRIMARY KEY,
            doc_id INTEGER NOT NULL REFERENCES docs(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            start_line INTEGER NOT NULL,
            end_line INTEGER NOT NULL,
            body TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE sections_fts USING fts5(
            title, body, tokenize='trigram'
        );
        PRAGMA user_version = 1;
        """
    )


def _insert_document(
    con: sqlite3.Connection,
    rel_path: str,
    title: str,
    date: str | None,
    meta: dict[str, Any],
    sections: list[tuple[str, int, int, str]],
) -> tuple[int, int]:
    meta_json = json.dumps(meta, ensure_ascii=False) if meta else None
    cur = con.execute(
        "INSERT INTO docs(path, title, date, meta) VALUES (?,?,?,?)",
        (rel_path, title, date, meta_json),
    )
    doc_id = cur.lastrowid
    n_secs = 0
    for sec_title, start, end, body in sections:
        cur = con.execute(
            "INSERT INTO sections(doc_id, title, start_line, end_line, body) "
            "VALUES (?,?,?,?,?)",
            (doc_id, sec_title, start, end, body),
        )
        sid = cur.lastrowid
        fts_title = sec_title  # preamble keeps empty string
        con.execute(
            "INSERT INTO sections_fts(rowid, title, body) VALUES (?,?,?)",
            (sid, fts_title, body),
        )
        n_secs += 1
    return 1, n_secs


def _build_into_connection(
    con: sqlite3.Connection, folder: str, profile: str
) -> dict[str, Any]:
    if profile not in ("muse", "generic"):
        raise MuseMemoryKBError(f"Unknown profile: {profile!r} (use muse or generic)")

    _init_schema(con)
    n_files = 0
    n_secs = 0

    if profile == "muse":
        files = _collect_muse_files(folder)
        for p in files:
            name = os.path.basename(p)
            date = name[:-3]
            rel_path = name
            with open(p, encoding="utf-8", errors="replace") as f:
                text = f.read()
            _, body, fm_lines = parse_frontmatter_and_body(text)
            title = document_title(body, rel_path)
            sections = split_sections(text, skip_first_lines=fm_lines)
            nf, ns = _insert_document(con, rel_path, title, date, {}, sections)
            n_files += nf
            n_secs += ns
    else:
        files = _collect_generic_files(folder)
        for p in files:
            rel_path = os.path.relpath(p, folder)
            with open(p, encoding="utf-8", errors="replace") as f:
                text = f.read()
            meta, body, fm_lines = parse_frontmatter_and_body(text)
            title = document_title(body, rel_path)
            sections = split_sections(text, skip_first_lines=fm_lines)
            if not sections and not body.strip():
                sections = []  # frontmatter-only: docs row only
            nf, ns = _insert_document(con, rel_path, title, None, meta, sections)
            n_files += nf
            n_secs += ns

    con.commit()
    return {"files": n_files, "sections": n_secs, "profile": profile}


def _atomic_replace_db(tmp_path: str, dbpath: str) -> None:
    db_dir = os.path.dirname(os.path.abspath(dbpath)) or "."
    os.makedirs(db_dir, exist_ok=True)
    mode = 0o644
    if os.path.exists(dbpath):
        mode = os.stat(dbpath).st_mode & 0o777
        os.chmod(tmp_path, mode)
    os.replace(tmp_path, dbpath)
    for suffix in ("-wal", "-shm"):
        side = dbpath + suffix
        if os.path.exists(side):
            try:
                os.remove(side)
            except OSError:
                pass


def build(src: str, db: str, profile: str) -> dict[str, Any]:
    _check_fts_trigram()
    folder = os.path.abspath(src)
    # Validate source exists before touching output DB
    if profile == "muse":
        _collect_muse_files(folder)
    else:
        _collect_generic_files(folder)

    dbpath = os.path.abspath(db)
    db_dir = os.path.dirname(dbpath) or "."
    os.makedirs(db_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        prefix=".muse-memory-kb.tmp.", suffix=".db", dir=db_dir
    )
    os.close(fd)
    try:
        con = sqlite3.connect(tmp_path)
        try:
            result = _build_into_connection(con, folder, profile)
        finally:
            con.close()
        _atomic_replace_db(tmp_path, dbpath)
        tmp_path = ""  # replaced; do not delete
        result["db"] = dbpath
        result["bytes"] = os.path.getsize(dbpath)
        return result
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _display_title(sec_title: str) -> str:
    return "(preamble)" if sec_title == "" else sec_title


def _query_terms(query: str) -> list[str]:
    return [t for t in query.split() if t]


def _fts_phrase_and_match(query: str) -> str:
    parts = []
    for term in _query_terms(query):
        escaped = term.replace('"', '""')
        parts.append(f'"{escaped}"')
    return " AND ".join(parts) if parts else '""'


def _needs_like_fallback(query: str, raw: bool) -> bool:
    if raw:
        return False
    terms = _query_terms(query)
    if not terms:
        return True
    return any(len(t) <= 2 for t in terms)


def search(
    db: str,
    query: str,
    limit: int = 10,
    raw: bool = False,
    sort: str = "rank",
) -> list[dict[str, Any]]:
    if sort not in ("rank", "date"):
        raise MuseMemoryKBError(f"Invalid sort: {sort!r} (use rank or date)")
    con = connect_readonly(db)
    try:
        if _needs_like_fallback(query, raw):
            return _search_like(con, query, limit, sort)
        match = query if raw else _fts_phrase_and_match(query)
        order = _order_clause(sort, fts=True)
        sql = f"""
            SELECT s.id, d.date, d.path, s.title, s.start_line, s.end_line,
                   snippet(sections_fts, 1, '<<', '>>', '…', {SNIPPET_TOKENS}) AS snip,
                   s.body
            FROM sections_fts f
            JOIN sections s ON s.id = f.rowid
            JOIN docs d ON d.id = s.doc_id
            WHERE sections_fts MATCH ?
            {order}
            LIMIT ?
        """
        rows = con.execute(sql, (match, limit)).fetchall()
        return [_row_to_hit(r) for r in rows]
    finally:
        con.close()


def _order_clause(sort: str, *, fts: bool) -> str:
    if sort == "date":
        return "ORDER BY (d.date IS NULL), d.date DESC, d.path, s.start_line"
    if fts:
        return "ORDER BY rank, d.path, s.start_line"
    return "ORDER BY d.path, s.start_line"


def _search_like(
    con: sqlite3.Connection, query: str, limit: int, sort: str
) -> list[dict[str, Any]]:
    terms = _query_terms(query)
    if not terms:
        return []
    clauses = []
    params: list[Any] = []
    for term in terms:
        esc = _escape_like(term)
        pattern = f"%{esc}%"
        clauses.append(
            "(s.title LIKE ? ESCAPE '\\' OR s.body LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern])
    where = " AND ".join(clauses)
    order = _order_clause(sort, fts=False)
    sql = f"""
        SELECT s.id, d.date, d.path, s.title, s.start_line, s.end_line,
               NULL AS snip, s.body
        FROM sections s
        JOIN docs d ON d.id = s.doc_id
        WHERE {where}
        {order}
        LIMIT ?
    """
    params.append(limit)
    rows = con.execute(sql, params).fetchall()
    return [_row_to_hit(r, like_terms=terms) for r in rows]


def _row_to_hit(row: sqlite3.Row, like_terms: list[str] | None = None) -> dict[str, Any]:
    body = row["body"] or ""
    snip = (row["snip"] or "").replace("\n", " ")
    if not snip.strip():
        if like_terms:
            for term in like_terms:
                pos = body.find(term)
                if pos >= 0:
                    start = max(0, pos - 40)
                    snip = body[start : start + 120]
                    break
        if not snip.strip():
            snip = body[:120]
    return {
        "id": row["id"],
        "date": row["date"],
        "path": row["path"],
        "title": _display_title(row["title"]),
        "start_line": row["start_line"],
        "end_line": row["end_line"],
        "snippet": snip.strip(),
    }


def get(db: str, section_id: int) -> dict[str, Any] | None:
    con = connect_readonly(db)
    try:
        row = con.execute(
            """
            SELECT s.id, s.title, s.start_line, s.end_line, s.body,
                   d.path, d.date, d.title AS doc_title, d.meta
            FROM sections s
            JOIN docs d ON d.id = s.doc_id
            WHERE s.id = ?
            """,
            (section_id,),
        ).fetchone()
        if not row:
            return None
        meta = json.loads(row["meta"]) if row["meta"] else {}
        return {
            "id": row["id"],
            "date": row["date"],
            "path": row["path"],
            "doc_title": row["doc_title"],
            "title": _display_title(row["title"]),
            "start_line": row["start_line"],
            "end_line": row["end_line"],
            "body": row["body"],
            "meta": meta,
        }
    finally:
        con.close()


def stats(db: str) -> dict[str, Any]:
    con = connect_readonly(db)
    try:
        files = con.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        secs = con.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
        rng = con.execute(
            "SELECT MIN(date), MAX(date) FROM docs WHERE date IS NOT NULL"
        ).fetchone()
        avg_row = con.execute("SELECT AVG(LENGTH(body)) FROM sections").fetchone()[0]
        max_row = con.execute("SELECT MAX(LENGTH(body)) FROM sections").fetchone()[0]
        avg_len = int(avg_row) if avg_row is not None else 0
        max_len = int(max_row) if max_row is not None else 0
        meta_keys = con.execute(
            "SELECT DISTINCT je.key FROM docs, json_each(docs.meta) AS je "
            "WHERE docs.meta IS NOT NULL"
        ).fetchall()
        keys = [r[0] for r in meta_keys]
        return {
            "files": files,
            "sections": secs,
            "date_min": rng[0],
            "date_max": rng[1],
            "avg_section_chars": avg_len,
            "max_section_chars": max_len,
            "meta_keys": keys,
            "bytes": os.path.getsize(os.path.abspath(db)),
        }
    finally:
        con.close()


def cli_sql(db: str, sql: str) -> list[tuple]:
    con = connect_readonly(db)
    try:
        cur = con.execute(sql)
        if cur.description is None:
            return []
        return [tuple(row) for row in cur.fetchall()]
    finally:
        con.close()


def _emit_error(message: str, as_json: bool) -> None:
    if as_json:
        sys.stderr.write(json.dumps({"error": message}, ensure_ascii=False) + "\n")
    else:
        sys.stderr.write(message + "\n")


def main(argv: list[str] | None = None) -> None:
    _require_sqlite3()
    argv = argv if argv is not None else sys.argv[1:]
    parser = argparse.ArgumentParser(
        prog="muse-memory-kb",
        description="Index Markdown into SQLite for search → get workflows.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Rebuild index (full rebuild only)")
    p_build.add_argument("src")
    p_build.add_argument("db")
    p_build.add_argument("--profile", choices=("muse", "generic"), required=True)
    p_build.add_argument("--json", action="store_true")

    p_stats = sub.add_parser("stats", help="Show index statistics")
    p_stats.add_argument("db")
    p_stats.add_argument("--json", action="store_true")

    p_search = sub.add_parser(
        "search",
        help="Search sections (default: whitespace-split AND). "
        "Terms starting with '-' must appear after '--' (end of options).",
    )
    p_search.add_argument("db")
    p_search.add_argument("query", nargs="+", metavar="TERM")
    p_search.add_argument("--limit", type=int, default=10)
    p_search.add_argument("--raw", action="store_true")
    p_search.add_argument("--sort", choices=("rank", "date"), default="rank")
    p_search.add_argument("--json", action="store_true")

    p_get = sub.add_parser("get", help="Get one section body by id")
    p_get.add_argument("db")
    p_get.add_argument("section_id", type=int)
    p_get.add_argument("--json", action="store_true")

    p_sql = sub.add_parser("sql", help="Run read-only SQL")
    p_sql.add_argument("db")
    p_sql.add_argument("sql", help="SELECT statement")
    p_sql.add_argument("--json", action="store_true")

    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        raise SystemExit(e.code if e.code is not None else 2) from e

    as_json = getattr(args, "json", False)
    try:
        if args.command == "build":
            out = build(args.src, args.db, args.profile)
            if as_json:
                print(json.dumps(out, ensure_ascii=False))
            else:
                print(
                    f"Indexed {out['files']} files / {out['sections']} sections -> "
                    f"{out['db']} ({out['bytes'] / 1e6:.1f} MB)"
                )
        elif args.command == "stats":
            out = stats(args.db)
            if as_json:
                print(json.dumps(out, ensure_ascii=False))
            else:
                print(f"Files: {out['files']} ({out['date_min']} .. {out['date_max']})")
                print(
                    f"Sections: {out['sections']} / avg {out['avg_section_chars']} chars / "
                    f"max {out['max_section_chars']} chars"
                )
                print(f"DB: {out['bytes'] / 1e6:.1f} MB")
                if out["meta_keys"]:
                    print("Frontmatter keys:", ", ".join(out["meta_keys"]))
        elif args.command == "search":
            q = " ".join(args.query)
            out = search(args.db, q, limit=args.limit, raw=args.raw, sort=args.sort)
            if as_json:
                print(json.dumps(out, ensure_ascii=False))
            else:
                if not out:
                    print("(no matches)")
                for hit in out:
                    print(
                        f"#{hit['id']} | {hit['date']} | {hit['title']} | "
                        f"{hit['path']}:L{hit['start_line']}-L{hit['end_line']}"
                    )
                    print(f"    …{hit['snippet']}…")
        elif args.command == "get":
            out = get(args.db, args.section_id)
            if out is None:
                _emit_error(f"No section with id {args.section_id}", as_json)
                raise SystemExit(1)
            if as_json:
                print(json.dumps(out, ensure_ascii=False))
            else:
                print(
                    f"# {out['date']} | {out['title']} | {out['path']}:"
                    f"L{out['start_line']}-L{out['end_line']}\n"
                )
                print(out["body"])
        elif args.command == "sql":
            rows = cli_sql(args.db, args.sql)
            if as_json:
                print(json.dumps(rows, ensure_ascii=False))
            else:
                for row in rows:
                    print(" | ".join(str(c) for c in row))
    except MuseMemoryKBError as e:
        _emit_error(str(e), as_json)
        raise SystemExit(1) from e
    except sqlite3.Error as e:
        _emit_error(f"SQLite error: {e}", as_json)
        raise SystemExit(1) from e


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise