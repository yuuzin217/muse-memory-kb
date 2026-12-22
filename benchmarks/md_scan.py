#!/usr/bin/env python3
"""Naive Markdown corpus scan with section-aware search (SQLite-compatible semantics)."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import muse_memory_kb as mkb  # noqa: E402

DATE_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$")
SectionKey = tuple[str, int, int]


def _query_terms(query: str) -> list[str]:
    return [t for t in query.split() if t]


def _needs_like_fallback(query: str) -> bool:
    terms = _query_terms(query)
    if not terms:
        return True
    return any(len(t) <= 2 for t in terms)


def _substr_match(haystack: str, needle: str) -> bool:
    """Substring match: ASCII letters case-insensitive, else exact."""
    if not needle:
        return False
    if needle.isascii() and haystack.isascii():
        return needle.lower() in haystack.lower()
    if needle.isascii():
        h = haystack
        n = needle.lower()
        # Fold only ASCII runs in haystack
        buf: list[str] = []
        for c in h:
            buf.append(c.lower() if "A" <= c <= "Z" else c)
        return n in "".join(buf)
    return needle in haystack


def _field_matches(field: str, term: str) -> bool:
    return _substr_match(field, term)


def section_matches(title: str, body: str, query: str) -> bool:
    terms = _query_terms(query)
    if not terms:
        return False
    for term in terms:
        if not (_field_matches(title, term) or _field_matches(body, term)):
            return False
    return True


def _collect_muse_files(folder: str) -> list[str]:
    paths: list[str] = []
    for name in sorted(os.listdir(folder)):
        if not DATE_FILE.match(name):
            continue
        p = os.path.join(folder, name)
        if os.path.isfile(p) and not os.path.islink(p):
            paths.append(p)
    return paths


def iter_sections_in_file(corpus_dir: str, rel_path: str) -> list[dict[str, Any]]:
    """Yield sections for one YYYY-MM-DD.md file (basename path only)."""
    if not DATE_FILE.match(os.path.basename(rel_path)):
        return []
    full = os.path.join(corpus_dir, os.path.basename(rel_path))
    if not os.path.isfile(full) or os.path.islink(full):
        return []
    text = mkb._read_text_file(full)
    rel = os.path.basename(full)
    _meta, _body, fm_lines = mkb.parse_frontmatter_and_body(text)
    out: list[dict[str, Any]] = []
    for title, start, end, body in mkb.split_sections(text, skip_first_lines=fm_lines):
        out.append(
            {
                "path": rel,
                "start_line": start,
                "end_line": end,
                "title": title,
                "body": body,
            }
        )
    return out


def iter_sections(corpus_dir: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in _collect_muse_files(corpus_dir):
        out.extend(iter_sections_in_file(corpus_dir, os.path.basename(p)))
    return out


def search_sections(
    corpus_dir: str, query: str
) -> list[tuple[SectionKey, dict[str, Any]]]:
    hits: list[tuple[SectionKey, dict[str, Any]]] = []
    for sec in iter_sections(corpus_dir):
        if section_matches(sec["title"], sec["body"], query):
            key = (sec["path"], sec["start_line"], sec["end_line"])
            hits.append((key, sec))
    hits.sort(key=lambda x: x[0])
    return hits


def monthly_section_counts(corpus_dir: str) -> list[tuple[str, int]]:
    counts: dict[str, int] = defaultdict(int)
    for sec in iter_sections(corpus_dir):
        ym = sec["path"][:7]
        counts[ym] += 1
    return sorted(counts.items())


def stage1_payload(hits: list[tuple[SectionKey, dict[str, Any]]]) -> str:
    rows = [{"path": k[0], "start_line": k[1], "end_line": k[2]} for k, _ in hits]
    return json.dumps({"hits": rows}, ensure_ascii=False, separators=(",", ":"))


def first_hit_body(hits: list[tuple[SectionKey, dict[str, Any]]]) -> str:
    if not hits:
        return ""
    return hits[0][1]["body"]


def extract_section(
    corpus_dir: str, path: str, start_line: int, end_line: int
) -> str:
    """Return section body for one file using the same rules as iter_sections."""
    if not DATE_FILE.match(os.path.basename(path)):
        return ""
    full = os.path.join(corpus_dir, path)
    if not os.path.isfile(full) or os.path.islink(full):
        return ""
    text = mkb._read_text_file(full)
    _meta, _body, fm_lines = mkb.parse_frontmatter_and_body(text)
    for _title, start, end, body in mkb.split_sections(
        text, skip_first_lines=fm_lines
    ):
        if start == start_line and end == end_line:
            return body
    return ""


def estimate_tokens(text: str) -> int:
    ascii_count = sum(1 for c in text if ord(c) < 128)
    non_ascii = len(text) - ascii_count
    return non_ascii + ascii_count // 4


def output_metrics(text: str) -> dict[str, int]:
    return {
        "utf8_bytes": len(text.encode("utf-8")),
        "chars": len(text),
        "est_tokens": estimate_tokens(text),
    }


def main(argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    parser = argparse.ArgumentParser(description="Scan muse corpus Markdown.")
    parser.add_argument("corpus_dir")
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--monthly", action="store_true", help="Month-wise section counts")
    parser.add_argument(
        "--first-body",
        action="store_true",
        help="Print UTF-8 body of first hit in key order (full corpus scan; legacy)",
    )
    parser.add_argument(
        "--section-body",
        nargs=3,
        metavar=("PATH", "START", "END"),
        help="Print body for one section (path basename, 1-based line range)",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.monthly:
        rows = monthly_section_counts(args.corpus_dir)
        if args.json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for ym, n in rows:
                print(f"{ym}\t{n}")
        return

    if args.section_body:
        rel, start_s, end_s = args.section_body
        body = extract_section(args.corpus_dir, rel, int(start_s), int(end_s))
        sys.stdout.write(body)
        return

    hits = search_sections(args.corpus_dir, args.query)
    if args.first_body:
        sys.stdout.write(first_hit_body(hits))
        return
    if args.json:
        print(stage1_payload(hits))
    else:
        for key, sec in hits:
            print(f"{key[0]}:L{key[1]}-L{key[2]} | {sec['title'][:40]}")


if __name__ == "__main__":
    main()