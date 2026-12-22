#!/usr/bin/env python3
"""Synthetic muse daily-log corpus for benchmarks (deterministic, seed-controlled)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import shutil
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

HIRAGANA = "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん"
KATAKANA = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン"
KANJI = "攻防確証記録検索実装運用設定通信分析"
ASCII_WORDS = [
    "Redis",
    "Go",
    "Python",
    "API",
    "HTTP",
    "SQLite",
    "Docker",
    "PostgreSQL",
    "benchmark",
    "cache",
    "token",
    "deploy",
    "migration",
    "worker",
    "Cloudflare",
]

HEAD_WORDS = ["メモ", "調査", "作業", "検討", "実装", "運用", "設定", "記録", "テスト", "振り返り"]


@dataclass
class SectionSlot:
    file_name: str
    heading: str
    body_len: int
    with_fence: bool


@dataclass
class QuerySpec:
    id: str
    label: str
    query: str
    kind: str


def _zipf_pick(rng: random.Random, items: list[str], n: int) -> str:
    weights = [1.0 / (i + 1) for i in range(len(items))]
    return rng.choices(items, weights=weights, k=n)[0]


def _random_jp_word(rng: random.Random, maxlen: int = 6) -> str:
    n = rng.randint(2, maxlen)
    pool = HIRAGANA + KATAKANA + KANJI
    return "".join(rng.choice(pool) for _ in range(n))


def _lognormal_chars(rng: random.Random, mean: float, sigma: float) -> int:
    val = rng.lognormvariate(math.log(mean), sigma)
    return max(40, min(10_000, int(val)))


def _section_count_for_file(rng: random.Random) -> int:
    while True:
        # Bell-ish between 5 and 245, mean ~82
        base = rng.gauss(82, 35)
        n = int(round(base))
        if 5 <= n <= 245:
            return n


def _generate_slots(rng: random.Random, n_files: int, start: date) -> list[SectionSlot]:
    slots: list[SectionSlot] = []
    for i in range(n_files):
        d = start + timedelta(days=i)
        fname = d.isoformat() + ".md"
        n_secs = _section_count_for_file(rng)
        for _ in range(n_secs):
            heading = "## " + rng.choice(HEAD_WORDS) + _random_jp_word(rng, 4)
            body_len = _lognormal_chars(rng, 1100, 0.9)
            with_fence = rng.random() < 0.12
            slots.append(
                SectionSlot(
                    file_name=fname,
                    heading=heading,
                    body_len=body_len,
                    with_fence=with_fence,
                )
            )
    return slots


def _fill_body(rng: random.Random, target_len: int, with_fence: bool) -> str:
    parts: list[str] = []
    while sum(len(p) for p in parts) < target_len:
        if rng.random() < 0.35:
            parts.append(_zipf_pick(rng, ASCII_WORDS, 1))
        else:
            parts.append(_random_jp_word(rng, rng.randint(2, 8)))
    text = "。".join(parts)
    if len(text) > target_len:
        text = text[:target_len]
    if with_fence:
        fence = "```python\n" + text[: min(200, len(text))] + "\n```\n\n"
        text = fence + text
    return text


def _choose_sections(
    rng: random.Random, total: int, count: int, exclude: set[int] | None = None
) -> set[int]:
    exclude = exclude or set()
    pool = [i for i in range(total) if i not in exclude]
    count = max(0, min(count, len(pool)))
    if count == 0:
        return set()
    return set(rng.sample(pool, count))


def _inject_marker(body: str, marker: str) -> str:
    return body + f"\n\n〔marker:{marker}〕\n"


def _build_queries_and_embed(
    rng: random.Random, slots: list[SectionSlot]
) -> tuple[list[QuerySpec], dict[str, Any], list[str]]:
    total = len(slots)
    bodies = [_fill_body(rng, s.body_len, s.with_fence) for s in slots]

    def pct(n: float) -> int:
        return max(0, int(round(total * n)))

    rare_n = max(1, pct(0.001)) if total else 0
    mid_n = pct(0.02)
    high_n = pct(0.25)
    jp2_n = pct(0.01)
    and_high_n = max(0, min(5, total))
    and_jp_n = max(0, min(10, total))

    t_rare = f"稀語{_random_jp_word(rng, 2)}"
    t_mid = f"中頻{_random_jp_word(rng, 2)}"
    t_high_a = f"高頻甲{_random_jp_word(rng, 2)}"
    t_high_b = f"高頻乙{_random_jp_word(rng, 2)}"
    # Two-kanji marker token: never emitted by _random_jp_word / body filler pools.
    marker_kanji = "肴燭"
    t_jp2 = marker_kanji
    t_long = f"長語{_random_jp_word(rng, 4)}{rng.randint(1000, 9999)}"

    s_rare = _choose_sections(rng, total, rare_n)
    s_mid = _choose_sections(rng, total, mid_n, exclude=s_rare)
    s_high_a_only = _choose_sections(rng, total, high_n - and_high_n)
    s_high_b_only = _choose_sections(
        rng, total, high_n - and_high_n, exclude=s_high_a_only
    )
    s_both = _choose_sections(
        rng,
        total,
        and_high_n,
        exclude=s_high_a_only | s_high_b_only,
    )
    s_high_a = s_high_a_only | s_both
    s_high_b = s_high_b_only | s_both

    s_jp2 = _choose_sections(rng, total, jp2_n)
    s_and_jp = _choose_sections(rng, total, and_jp_n, exclude=s_jp2)

    for i in s_rare:
        bodies[i] = _inject_marker(bodies[i], t_rare)
    for i in s_mid:
        bodies[i] = _inject_marker(bodies[i], t_mid)
    for i in s_high_a_only:
        bodies[i] = _inject_marker(bodies[i], t_high_a)
    for i in s_high_b_only:
        bodies[i] = _inject_marker(bodies[i], t_high_b)
    for i in s_both:
        bodies[i] = _inject_marker(bodies[i], f"{t_high_a} {t_high_b}")
    for i in s_jp2:
        bodies[i] = _inject_marker(bodies[i], t_jp2)
    for i in s_and_jp:
        bodies[i] = _inject_marker(bodies[i], f"{t_jp2} {t_long}")

    queries = [
        QuerySpec("q1_rare", "稀少1語 (~0.1%)", t_rare, "search"),
        QuerySpec("q2_mid", "中頻度1語 (~2%)", t_mid, "search"),
        QuerySpec("q3_high", "高頻度1語 (~25%)", t_high_a, "search"),
        QuerySpec(
            "q4_and_high",
            "高頻度AND (各~25%, 共起5節)",
            f"{t_high_a} {t_high_b}",
            "search",
        ),
        QuerySpec("q5_jp2", "2文字日本語 (~1%, LIKE)", t_jp2, "search"),
        QuerySpec(
            "q6_and_jp2",
            "2文字+長語AND (共起10節)",
            f"{t_jp2} {t_long}",
            "search",
        ),
        QuerySpec("q7_monthly", "月別節数集計", "", "aggregate"),
    ]

    df_stats = {
        t_rare: len(s_rare),
        t_mid: len(s_mid),
        t_high_a: len(s_high_a),
        t_high_b: len(s_high_b),
        f"{t_high_a} {t_high_b}": len(s_both),
        t_jp2: len(s_jp2 | s_and_jp),
        f"{t_jp2} {t_long}": len(s_and_jp),
    }
    # df_sections values are exact injected section counts per query string.
    meta = {
        "total_sections": total,
        "df_sections": df_stats,
        "expected_like_q5": True,
        "expected_like_q6": True,
    }
    return queries, meta, bodies


def _write_corpus(
    out_dir: str,
    rng: random.Random,
    n_files: int,
    start: date,
    slots: list[SectionSlot],
    bodies: list[str],
) -> int:
    os.makedirs(out_dir, exist_ok=True)
    by_file: dict[str, list[tuple[SectionSlot, str]]] = {}
    for slot, body in zip(slots, bodies, strict=True):
        by_file.setdefault(slot.file_name, []).append((slot, body))

    total_bytes = 0
    for i in range(n_files):
        d = start + timedelta(days=i)
        fname = d.isoformat() + ".md"
        sections = by_file.get(fname, [])
        lines: list[str] = []
        if rng.random() < 0.2:
            lines.extend(
                [
                    "---",
                    "title: bench-log",
                    f"day: {d.isoformat()}",
                    "---",
                    "",
                ]
            )
        lines.append(f"# {d.isoformat()} ログ\n")
        for slot, body in sections:
            lines.append(slot.heading + "\n")
            lines.append(body + "\n")
        text = "\n".join(lines) + "\n"
        path = os.path.join(out_dir, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        total_bytes += len(text.encode("utf-8"))
    return total_bytes


def generate_corpus(
    out_dir: str,
    *,
    n_files: int,
    seed: int = 42,
    start_date: str = "2024-01-01",
) -> dict[str, Any]:
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    rng = random.Random(seed)
    start = date.fromisoformat(start_date)
    slots = _generate_slots(rng, n_files, start)
    queries, embed_meta, bodies = _build_queries_and_embed(rng, slots)
    total_bytes = _write_corpus(out_dir, rng, n_files, start, slots, bodies)
    manifest = {
        "seed": seed,
        "files": n_files,
        "start_date": start_date,
        "sections": len(slots),
        "total_bytes": total_bytes,
        "queries": [
            {"id": q.id, "label": q.label, "query": q.query, "kind": q.kind}
            for q in queries
        ],
        "embedding": embed_meta,
    }
    manifest_path = os.path.join(out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest


def corpus_content_hash(corpus_dir: str) -> str:
    h = hashlib.sha256()
    for name in sorted(os.listdir(corpus_dir)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(corpus_dir, name)
        with open(path, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def main(argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    p = argparse.ArgumentParser(description="Generate synthetic muse corpus.")
    p.add_argument("--out", required=True, help="Output directory")
    p.add_argument("--files", type=int, required=True, help="Number of YYYY-MM-DD.md files")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--start-date", default="2024-01-01")
    args = p.parse_args(argv)

    manifest = generate_corpus(
        args.out,
        n_files=args.files,
        seed=args.seed,
        start_date=args.start_date,
    )
    mb = manifest["total_bytes"] / 1e6
    lines = [
        f"Generated {manifest['files']} files, {manifest['sections']} sections",
        f"Total size: {manifest['total_bytes']} bytes ({mb:.2f} MB)",
        f"Manifest: {os.path.join(args.out, 'manifest.json')}",
    ]
    print("\n".join(lines))
    for q in manifest["queries"]:
        if q["kind"] == "search":
            term = q["query"].split()[0]
            df = manifest["embedding"]["df_sections"].get(q["query"])
            if df is None:
                df = manifest["embedding"]["df_sections"].get(term)
            print(f"  {q['id']}: {q['query']!r} -> {df} sections (DF)")


if __name__ == "__main__":
    main()