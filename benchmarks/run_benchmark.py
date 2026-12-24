#!/usr/bin/env python3
"""Benchmark runner: corpus build, timed search/aggregate, correctness gate, RESULTS.md."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import muse_memory_kb as mkb  # noqa: E402

from benchmarks import gen_corpus  # noqa: E402
from benchmarks import md_scan  # noqa: E402

SectionKey = tuple[str, int, int]
SEARCH_LIMIT = 2_000_000
MONTHLY_SQL = """
SELECT substr(d.path, 1, 7) AS ym, COUNT(*) AS n
FROM sections s
JOIN docs d ON d.id = s.doc_id
WHERE d.path GLOB '????-??-??.md'
GROUP BY ym
ORDER BY ym
""".strip()

PY = os.environ.get("MUSE_MEMORY_KB_PYTHON", sys.executable)
MKB_SCRIPT = str(_REPO / "muse_memory_kb.py")
MD_SCAN_SCRIPT = str(_REPO / "benchmarks" / "md_scan.py")

RESULTS_PATH = _REPO / "benchmarks" / "RESULTS.md"
CORPUS_BASE = _REPO / "benchmarks" / "corpus"
RESULTS_DIR = _REPO / "benchmarks" / "results"

_SCALE_SECTION_HEADING_RE = re.compile(r"^## Scale (\d+) files\n", re.MULTILINE)
_SCOPE_HEADING = "\n## Scope\n"
_PRESERVATION_HEADER_RE = re.compile(
    r"- Preserved scale sections from earlier runs:.*\n"
)


def _git_head() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=_REPO,
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def _tool_version(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        text = (out.stdout or out.stderr or "").strip().split("\n")[0]
        return text or "unavailable"
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return "unavailable"


def _median_iqr(samples: list[float]) -> tuple[float, float]:
    if not samples:
        return 0.0, 0.0
    s = sorted(samples)
    med = statistics.median(s)
    if len(s) < 4:
        return med, 0.0
    q1 = statistics.quantiles(s, n=4)[0]
    q3 = statistics.quantiles(s, n=4)[2]
    return med, q3 - q1


@dataclass
class QuerySpec:
    id: str
    label: str
    query: str
    kind: str  # search | aggregate


@dataclass
class StageOut:
    keys: list[SectionKey] = field(default_factory=list)
    stage1_text: str = ""
    stage2_text: str = ""
    aggregate_rows: list[tuple[str, int]] | None = None
    tool_ms: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Backend:
    track: str
    method_id: str
    label: str
    run_search: Callable[[str, str, str], StageOut]
    run_aggregate: Callable[[str, str], StageOut] | None = None


def _keys_from_hits(hits: list[dict[str, Any]]) -> list[SectionKey]:
    keys = [(h["path"], h["start_line"], h["end_line"]) for h in hits]
    keys.sort()
    return keys


def _section_index_files(
    corpus_dir: str, rel_paths: set[str]
) -> dict[str, list[tuple[int, int, SectionKey]]]:
    idx: dict[str, list[tuple[int, int, SectionKey]]] = {}
    for rel in sorted(rel_paths):
        for sec in md_scan.iter_sections_in_file(corpus_dir, rel):
            key = (sec["path"], sec["start_line"], sec["end_line"])
            idx.setdefault(sec["path"], []).append(
                (sec["start_line"], sec["end_line"], key)
            )
    for path in idx:
        idx[path].sort()
    return idx


def _run_grep_term(
    corpus_dir: str, term: str, *, use_rg: bool
) -> tuple[float, list[str], dict[str, set[int]]]:
    t0 = time.perf_counter()
    hits_by_file: dict[str, set[int]] = {}
    stdout_lines: list[str] = []
    if use_rg:
        proc = subprocess.run(
            [
                "rg",
                "-i",
                "-n",
                "--glob",
                "????-??-??.md",
                "--",
                term,
                corpus_dir,
            ],
            capture_output=True,
            text=True,
        )
        stdout_lines = proc.stdout.splitlines()
    else:
        proc = subprocess.run(
            [
                "grep",
                "-r",
                "-i",
                "-n",
                "-E",
                "--include=????-??-??.md",
                term,
                corpus_dir,
            ],
            capture_output=True,
            text=True,
        )
        stdout_lines = proc.stdout.splitlines()
    tool_ms = (time.perf_counter() - t0) * 1000
    for line in stdout_lines:
        m = re.match(r"^(.+?):(\d+):", line)
        if not m:
            continue
        rel = os.path.basename(m.group(1))
        hits_by_file.setdefault(rel, set()).add(int(m.group(2)))
    return tool_ms, stdout_lines, hits_by_file


def _lines_to_keys(
    idx: dict[str, list[tuple[int, int, SectionKey]]],
    path: str,
    lines: set[int],
) -> set[SectionKey]:
    out: set[SectionKey] = set()
    ranges = idx.get(path, [])
    for ln in lines:
        for start, end, key in ranges:
            if start <= ln <= end:
                out.add(key)
                break
    return out


def _grep_rg_search(
    corpus_dir: str,
    query: str,
    *,
    use_rg: bool,
    include_body: bool = True,
) -> StageOut:
    terms = [t for t in query.split() if t]
    if not terms:
        return StageOut()
    t0_all = time.perf_counter()
    key_sets: list[set[SectionKey]] = []
    tool_ms_total = 0.0
    raw_chunks: list[str] = []
    for term in terms:
        tool_ms, stdout_lines, hits_by_file = _run_grep_term(
            corpus_dir, term, use_rg=use_rg
        )
        tool_ms_total += tool_ms
        raw_chunks.extend(stdout_lines)
        idx = _section_index_files(corpus_dir, set(hits_by_file.keys()))
        sec_keys: set[SectionKey] = set()
        for rel, lns in hits_by_file.items():
            sec_keys |= _lines_to_keys(idx, rel, lns)
        key_sets.append(sec_keys)
    intersect = key_sets[0]
    for s in key_sets[1:]:
        intersect &= s
    keys = sorted(intersect)
    total_ms = (time.perf_counter() - t0_all) * 1000
    post_ms = max(0.0, total_ms - tool_ms_total)
    s1 = "\n".join(raw_chunks)
    s2 = ""
    if include_body and keys:
        k = keys[0]
        s2 = md_scan.extract_section(corpus_dir, k[0], k[1], k[2])
    return StageOut(
        keys=keys,
        stage1_text=s1,
        stage2_text=s2,
        tool_ms=tool_ms_total,
        extra={
            "postprocess_ms": post_ms,
            "total_ms": total_ms,
        },
    )


def _sqlite_explain_kind(db: str, query: str) -> str:
    con = sqlite3.connect(f"file:{os.path.abspath(db)}?mode=ro", uri=True)
    try:
        if mkb._needs_like_fallback(query, False):
            terms = mkb._query_terms(query)
            clauses = []
            params: list[Any] = []
            for term in terms:
                esc = mkb._escape_like(term)
                pattern = f"%{esc}%"
                clauses.append(
                    "(s.title LIKE ? ESCAPE '\\' OR s.body LIKE ? ESCAPE '\\')"
                )
                params.extend([pattern, pattern])
            where = " AND ".join(clauses)
            sql = f"EXPLAIN QUERY PLAN SELECT 1 FROM sections s WHERE {where} LIMIT 1"
            plan = " ".join(r[3] for r in con.execute(sql, params).fetchall()).upper()
        else:
            match = mkb._fts_phrase_and_match(query)
            sql = (
                "EXPLAIN QUERY PLAN SELECT 1 FROM sections_fts "
                "WHERE sections_fts MATCH ? LIMIT 1"
            )
            plan = " ".join(r[3] for r in con.execute(sql, (match,)).fetchall()).upper()
    finally:
        con.close()
    if "FTS5" in plan or "FTS" in plan:
        return "FTS5"
    return "SCAN"


def _sqlite_api_aggregate(corpus_dir: str, db: str) -> StageOut:
    con = sqlite3.connect(f"file:{os.path.abspath(db)}?mode=ro", uri=True)
    try:
        rows = [(str(r[0]), int(r[1])) for r in con.execute(MONTHLY_SQL).fetchall()]
    finally:
        con.close()
    text = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return StageOut(aggregate_rows=rows, stage1_text=text, stage2_text="")


def _sqlite_cli_aggregate(corpus_dir: str, db: str) -> StageOut:
    proc = subprocess.run(
        [PY, MKB_SCRIPT, "sql", db, MONTHLY_SQL, "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    raw = json.loads(proc.stdout)
    rows = [(str(r[0]), int(r[1])) for r in raw]
    return StageOut(aggregate_rows=rows, stage1_text=proc.stdout.strip(), stage2_text="")


def _md_scan_cli_stage1(corpus_dir: str, query: str) -> tuple[StageOut, float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [PY, MD_SCAN_SCRIPT, corpus_dir, query, "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    ms = (time.perf_counter() - t0) * 1000
    payload = json.loads(proc.stdout)
    keys = sorted(
        (r["path"], r["start_line"], r["end_line"]) for r in payload.get("hits", [])
    )
    out = StageOut(keys=keys, stage1_text=proc.stdout.strip(), stage2_text="")
    return out, ms


def _md_scan_cli_stage2(corpus_dir: str, out: StageOut) -> tuple[str, float]:
    t0 = time.perf_counter()
    if not out.keys:
        return "", (time.perf_counter() - t0) * 1000
    k = out.keys[0]
    proc = subprocess.run(
        [
            PY,
            MD_SCAN_SCRIPT,
            corpus_dir,
            "--section-body",
            k[0],
            str(k[1]),
            str(k[2]),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout, (time.perf_counter() - t0) * 1000


def _md_scan_aggregate(corpus_dir: str, _db: str) -> StageOut:
    rows = md_scan.monthly_section_counts(corpus_dir)
    text = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return StageOut(aggregate_rows=rows, stage1_text=text, stage2_text="")


def _md_scan_proc_aggregate(corpus_dir: str, db: str) -> StageOut:
    proc = subprocess.run(
        [PY, MD_SCAN_SCRIPT, corpus_dir, "--monthly", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    raw = json.loads(proc.stdout)
    rows = [(str(a), int(b)) for a, b in raw]
    return StageOut(aggregate_rows=rows, stage1_text=proc.stdout.strip(), stage2_text="")


def _backend_run_search_unused(*_args: Any, **_kwargs: Any) -> StageOut:
    raise RuntimeError("run_search is not used; timing uses _timed_stages dispatch")


def _build_backends(include_rg: bool) -> list[Backend]:
    unused = _backend_run_search_unused
    backends = [
        Backend("A", "sqlite_cli", "SQLite (CLI)", unused, _sqlite_cli_aggregate),
        Backend("B", "sqlite_api", "SQLite (API)", unused, _sqlite_api_aggregate),
        Backend("A", "md_scan_cli", "Markdown scan (CLI)", unused, _md_scan_proc_aggregate),
        Backend("B", "md_scan_api", "Markdown scan (API)", unused, _md_scan_aggregate),
        Backend("A", "grep", "grep -ri (subprocess)", unused, None),
        Backend("B", "grep", "grep -ri (subprocess)", unused, None),
    ]
    if include_rg:
        backends.extend(
            [
                Backend("A", "rg", "ripgrep (subprocess)", unused, None),
                Backend("B", "rg", "ripgrep (subprocess)", unused, None),
            ]
        )
    return backends


def _run_timed(fn: Callable[[], StageOut]) -> tuple[StageOut, float]:
    t0 = time.perf_counter()
    out = fn()
    return out, (time.perf_counter() - t0) * 1000


def _compare_stage(
    reference: StageOut,
    other: StageOut,
    *,
    is_aggregate: bool,
) -> list[str]:
    errs: list[str] = []
    if is_aggregate:
        if reference.aggregate_rows != other.aggregate_rows:
            errs.append(f"aggregate mismatch: {reference.aggregate_rows!r} vs {other.aggregate_rows!r}")
        return errs
    if set(reference.keys) != set(other.keys):
        only_a = set(reference.keys) - set(other.keys)
        only_b = set(other.keys) - set(reference.keys)
        errs.append(f"key set mismatch: only ref {len(only_a)}, only other {len(only_b)}")
    if reference.stage2_text != other.stage2_text:
        errs.append("stage2 body mismatch")
    return errs


def _load_queries(manifest_path: Path) -> list[QuerySpec]:
    with open(manifest_path, encoding="utf-8") as f:
        man = json.load(f)
    return [
        QuerySpec(q["id"], q["label"], q["query"], q["kind"])
        for q in man["queries"]
    ]


def _stage_out_for_gate(
    be: Backend,
    corpus_dir: str,
    db: str,
    query: str,
    *,
    is_agg: bool,
) -> StageOut:
    _, _, out = _timed_stages(be, corpus_dir, db, query, is_agg=is_agg)
    return out


def run_correctness_gate(
    corpus_dir: str,
    db: str,
    backends: list[Backend],
    queries: list[QuerySpec],
) -> list[str]:
    errors: list[str] = []
    ref_backend = next(
        b for b in backends if b.method_id == "sqlite_cli" and b.track == "A"
    )
    for q in queries:
        is_agg = q.kind == "aggregate"
        if is_agg:
            cmp_backends = [b for b in backends if b.run_aggregate is not None]
        else:
            cmp_backends = backends
        if not cmp_backends:
            continue
        try:
            ref = _stage_out_for_gate(
                ref_backend, corpus_dir, db, q.query, is_agg=is_agg
            )
        except Exception as exc:
            errors.append(
                f"{q.id} {ref_backend.track}/{ref_backend.method_id}: {exc!r}"
            )
            continue
        for be in cmp_backends:
            if be is ref_backend:
                continue
            try:
                got = _stage_out_for_gate(be, corpus_dir, db, q.query, is_agg=is_agg)
            except Exception as exc:
                errors.append(f"{q.id} {be.track}/{be.method_id}: {exc!r}")
                continue
            for msg in _compare_stage(ref, got, is_aggregate=is_agg):
                errors.append(f"{q.id} {be.track}/{be.method_id}: {msg}")
    return errors


def _iterations_for_scale(n_files: int) -> int:
    return 5 if n_files >= 5800 else 15


def _sqlite_cli_stage1(
    db: str, query: str, *, scan_kind: str | None = None
) -> tuple[StageOut, float]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [
            PY,
            MKB_SCRIPT,
            "search",
            db,
            *query.split(),
            "--limit",
            str(SEARCH_LIMIT),
            "--sort",
            "date",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    ms = (time.perf_counter() - t0) * 1000
    hits = json.loads(proc.stdout)
    keys = sorted(_keys_from_hits(hits))
    kind = scan_kind if scan_kind is not None else _sqlite_explain_kind(db, query)
    out = StageOut(
        keys=keys,
        stage1_text=proc.stdout.strip(),
        stage2_text="",
        extra={"scan": kind, "_hits": hits},
    )
    return out, ms


def _sqlite_cli_stage2(db: str, out: StageOut) -> tuple[str, float]:
    if not out.keys:
        return "", 0.0
    hits = out.extra.get("_hits") or []
    by_key = {
        (h["path"], h["start_line"], h["end_line"]): h["id"] for h in hits
    }
    sid = by_key[out.keys[0]]
    t0 = time.perf_counter()
    proc = subprocess.run(
        [PY, MKB_SCRIPT, "get", db, str(sid), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    body = json.loads(proc.stdout).get("body", "")
    return body, (time.perf_counter() - t0) * 1000


def _sqlite_api_stage1(
    db: str, query: str, *, scan_kind: str | None = None
) -> tuple[StageOut, float]:
    t0 = time.perf_counter()
    hits = mkb.search(db, query, limit=SEARCH_LIMIT, sort="date")
    ms = (time.perf_counter() - t0) * 1000
    keys = sorted(_keys_from_hits(hits))
    id_map = {(h["path"], h["start_line"], h["end_line"]): h["id"] for h in hits}
    kind = scan_kind if scan_kind is not None else _sqlite_explain_kind(db, query)
    out = StageOut(
        keys=keys,
        stage1_text=json.dumps(hits, ensure_ascii=False, separators=(",", ":")),
        stage2_text="",
        extra={"scan": kind, "_id_map": id_map},
    )
    return out, ms


def _sqlite_api_stage2(db: str, out: StageOut) -> tuple[str, float]:
    if not out.keys:
        return "", 0.0
    id_map = out.extra.get("_id_map") or {}
    sid = id_map[out.keys[0]]
    t0 = time.perf_counter()
    sec = mkb.get(db, sid)
    return (sec["body"] if sec else ""), (time.perf_counter() - t0) * 1000


def _md_scan_api_stage1(corpus_dir: str, query: str) -> tuple[StageOut, float]:
    t0 = time.perf_counter()
    hits = md_scan.search_sections(corpus_dir, query)
    ms = (time.perf_counter() - t0) * 1000
    keys = [h[0] for h in hits]
    out = StageOut(
        keys=keys,
        stage1_text=md_scan.stage1_payload(hits),
        stage2_text="",
        extra={"_hits": hits},
    )
    return out, ms


def _md_scan_api_stage2(out: StageOut) -> tuple[str, float]:
    t0 = time.perf_counter()
    hits = out.extra.get("_hits") or []
    body = md_scan.first_hit_body(hits)
    return body, (time.perf_counter() - t0) * 1000


def _grep_stage1(corpus_dir: str, query: str, *, use_rg: bool) -> tuple[StageOut, float]:
    out = _grep_rg_search(corpus_dir, query, use_rg=use_rg, include_body=False)
    total = float(out.extra.get("total_ms", 0.0))
    return out, total


def _grep_stage2_inprocess(corpus_dir: str, out: StageOut) -> tuple[str, float]:
    t0 = time.perf_counter()
    body = ""
    if out.keys:
        k = out.keys[0]
        body = md_scan.extract_section(corpus_dir, k[0], k[1], k[2])
    return body, (time.perf_counter() - t0) * 1000


def _timed_stages(
    be: Backend,
    corpus_dir: str,
    db_path: str,
    query: str,
    *,
    is_agg: bool,
    sqlite_scan_kind: str | None = None,
) -> tuple[float, float, StageOut]:
    if is_agg:
        if be.run_aggregate is None:
            return 0.0, 0.0, StageOut()
        out, ms = _run_timed(lambda: be.run_aggregate(corpus_dir, db_path))
        return ms, 0.0, out

    if be.method_id == "sqlite_cli":
        out, ms1 = _sqlite_cli_stage1(
            db_path, query, scan_kind=sqlite_scan_kind
        )
        s2, ms2 = _sqlite_cli_stage2(db_path, out)
        out.stage2_text = s2
        return ms1, ms2, out
    if be.method_id == "sqlite_api":
        out, ms1 = _sqlite_api_stage1(
            db_path, query, scan_kind=sqlite_scan_kind
        )
        s2, ms2 = _sqlite_api_stage2(db_path, out)
        out.stage2_text = s2
        return ms1, ms2, out
    if be.method_id == "md_scan_cli":
        out, ms1 = _md_scan_cli_stage1(corpus_dir, query)
        s2, ms2 = _md_scan_cli_stage2(corpus_dir, out)
        out.stage2_text = s2
        return ms1, ms2, out
    if be.method_id == "md_scan_api":
        out, ms1 = _md_scan_api_stage1(corpus_dir, query)
        s2, ms2 = _md_scan_api_stage2(out)
        out.stage2_text = s2
        return ms1, ms2, out
    if be.method_id == "grep":
        out, ms1 = _grep_stage1(corpus_dir, query, use_rg=False)
        if be.track == "A":
            s2, ms2 = _md_scan_cli_stage2(corpus_dir, out)
        else:
            s2, ms2 = _grep_stage2_inprocess(corpus_dir, out)
        out.stage2_text = s2
        return ms1, ms2, out
    if be.method_id == "rg":
        out, ms1 = _grep_stage1(corpus_dir, query, use_rg=True)
        if be.track == "A":
            s2, ms2 = _md_scan_cli_stage2(corpus_dir, out)
        else:
            s2, ms2 = _grep_stage2_inprocess(corpus_dir, out)
        out.stage2_text = s2
        return ms1, ms2, out
    out, ms = _run_timed(lambda: be.run_search(corpus_dir, db_path, query))
    return ms, 0.0, out


def _breakeven(build_ms: float, sqlite_ms: float, baseline_ms: float) -> str:
    delta = baseline_ms - sqlite_ms
    if delta <= 0:
        return "N/A"
    return str(int(math.ceil(build_ms / delta)))


def benchmark_scale(
    n_files: int,
    *,
    seed: int,
    backends: list[Backend],
    skip_measure: bool = False,
    iterations: int | None = None,
    warmup: int | None = None,
) -> dict[str, Any]:
    scale_tag = f"scale-{n_files}"
    corpus_dir = str(CORPUS_BASE / scale_tag)
    db_path = str(CORPUS_BASE / f"{scale_tag}.db")

    manifest = gen_corpus.generate_corpus(corpus_dir, n_files=n_files, seed=seed)
    queries = _load_queries(Path(corpus_dir) / "manifest.json")

    t0 = time.perf_counter()
    mkb.build(corpus_dir, db_path, "muse")
    build_ms = (time.perf_counter() - t0) * 1000

    md_bytes = manifest["total_bytes"]
    db_bytes = os.path.getsize(db_path)

    measurements: dict[str, Any] = {
        "build_ms": build_ms,
        "md_bytes": md_bytes,
        "db_bytes": db_bytes,
        "queries": {},
    }

    if skip_measure:
        return {
            "scale": n_files,
            "corpus_dir": corpus_dir,
            "db_path": db_path,
            "manifest": manifest,
            "build_ms": build_ms,
            "gate_errors": run_correctness_gate(corpus_dir, db_path, backends, queries),
            "measurements": measurements,
        }

    n_iter = (
        iterations
        if iterations is not None
        else _iterations_for_scale(n_files)
    )
    n_warmup = 3 if warmup is None else warmup
    for q in queries:
        is_agg = q.kind == "aggregate"
        qrec: dict[str, Any] = {"label": q.label, "kind": q.kind, "backends": {}}
        per_be: dict[str, dict[str, Any]] = {
            f"{b.track}:{b.method_id}": {
                "first_s1": 0.0,
                "first_s2": 0.0,
                "s1": [],
                "s2": [],
                "last_out": None,
            }
            for b in backends
        }

        active = [
            b
            for b in backends
            if not is_agg or b.run_aggregate is not None
        ]
        sqlite_scan_by_be: dict[str, str] = {}
        if not is_agg:
            for be in active:
                if be.method_id.startswith("sqlite"):
                    bkey = f"{be.track}:{be.method_id}"
                    sqlite_scan_by_be[bkey] = _sqlite_explain_kind(db_path, q.query)

        for be in active:
            bkey = f"{be.track}:{be.method_id}"
            scan_kind = sqlite_scan_by_be.get(bkey)
            s1, s2, out = _timed_stages(
                be,
                corpus_dir,
                db_path,
                q.query,
                is_agg=is_agg,
                sqlite_scan_kind=scan_kind,
            )
            per_be[bkey]["first_s1"] = s1
            per_be[bkey]["first_s2"] = s2
            per_be[bkey]["last_out"] = out
            for _ in range(n_warmup):
                _timed_stages(
                    be,
                    corpus_dir,
                    db_path,
                    q.query,
                    is_agg=is_agg,
                    sqlite_scan_kind=scan_kind,
                )

        for _ in range(n_iter):
            for be in active:
                bkey = f"{be.track}:{be.method_id}"
                scan_kind = sqlite_scan_by_be.get(bkey)
                s1, s2, out = _timed_stages(
                    be,
                    corpus_dir,
                    db_path,
                    q.query,
                    is_agg=is_agg,
                    sqlite_scan_kind=scan_kind,
                )
                per_be[bkey]["s1"].append(s1)
                if s2:
                    per_be[bkey]["s2"].append(s2)
                per_be[bkey]["last_out"] = out

        sqlite_med_by_track: dict[str, float] = {}
        for be in backends:
            if be.method_id == "sqlite_cli" and be.track == "A":
                bkey = f"{be.track}:{be.method_id}"
                med, _ = _median_iqr(per_be[bkey]["s1"])
                sqlite_med_by_track["A"] = med
            if be.method_id == "sqlite_api" and be.track == "B":
                bkey = f"{be.track}:{be.method_id}"
                med, _ = _median_iqr(per_be[bkey]["s1"])
                sqlite_med_by_track["B"] = med

        for be in active:
            bkey = f"{be.track}:{be.method_id}"
            st = per_be[bkey]
            out = st["last_out"] or StageOut()
            med1, iqr1 = _median_iqr(st["s1"])
            med2, iqr2 = _median_iqr(st["s2"]) if st["s2"] else (0.0, 0.0)
            m1 = md_scan.output_metrics(out.stage1_text)
            m2 = md_scan.output_metrics(out.stage2_text)
            rec: dict[str, Any] = {
                "first_run_ms_stage1": st["first_s1"],
                "first_run_ms_stage2": st["first_s2"],
                "median_ms_stage1": med1,
                "iqr_ms_stage1": iqr1,
                "median_ms_stage2": med2,
                "iqr_ms_stage2": iqr2,
                "hit_count": len(out.keys) if not is_agg else "",
                "stage1_metrics": m1,
                "stage2_metrics": m2,
                "extra": {k: v for k, v in out.extra.items() if not k.startswith("_")},
            }
            if not is_agg and be.method_id.startswith("sqlite"):
                rec["scan"] = out.extra.get("scan") or sqlite_scan_by_be.get(
                    bkey, ""
                )
            sqlite_ref = sqlite_med_by_track.get(be.track)
            if (
                not is_agg
                and sqlite_ref is not None
                and not be.method_id.startswith("sqlite")
            ):
                rec["breakeven_queries"] = _breakeven(build_ms, sqlite_ref, med1)
            qrec["backends"][bkey] = rec
        measurements["queries"][q.id] = qrec

    # The correctness gate runs AFTER timing (or on a separate corpus copy):
    # running it first would execute every query once and warm the page cache,
    # which would invalidate the first-run measurements.
    gate_errors = run_correctness_gate(corpus_dir, db_path, backends, queries)
    if gate_errors:
        return {
            "scale": n_files,
            "corpus_dir": corpus_dir,
            "db_path": db_path,
            "manifest": manifest,
            "build_ms": build_ms,
            "gate_errors": gate_errors,
            "measurements": None,
        }

    return {
        "scale": n_files,
        "corpus_dir": corpus_dir,
        "db_path": db_path,
        "manifest": manifest,
        "build_ms": build_ms,
        "gate_errors": [],
        "measurements": measurements,
    }


def _parse_results_scale_sections(md_text: str) -> dict[int, str]:
    matches = list(_SCALE_SECTION_HEADING_RE.finditer(md_text))
    sections: dict[int, str] = {}
    for i, m in enumerate(matches):
        scale = int(m.group(1))
        start = m.start()
        if i + 1 < len(matches):
            end = matches[i + 1].start()
        else:
            scope_idx = md_text.find(_SCOPE_HEADING, start)
            end = scope_idx if scope_idx >= 0 else len(md_text)
        sections[scale] = md_text[start:end].rstrip("\n")
    return sections


def _join_scale_section_bodies(sections: dict[int, str]) -> str:
    """Join parsed scale sections with the same spacing as _format_results_md."""
    scales = sorted(sections)
    if not scales:
        return ""
    parts = [sections[s] for s in scales]
    return "\n\n".join(parts) + "\n"


def _insert_preservation_header_line(fresh: str, preserved_scales: list[int]) -> str:
    if not preserved_scales:
        return fresh
    nums = ", ".join(str(s) for s in preserved_scales)
    line = f"- Preserved scale sections from earlier runs: {nums}\n"
    head = _PRESERVATION_HEADER_RE.sub("", fresh)
    anchor = "\n\n## Reproduce\n"
    if anchor in head:
        return head.replace(anchor, "\n" + line + "\n## Reproduce\n", 1)
    marker = "\n## Reproduce\n"
    if marker in head:
        return head.replace(marker, "\n" + line + marker, 1)
    return head


def merge_preserved_scale_sections(
    fresh_md: str, existing_md: str, run_scales: set[int]
) -> str:
    fresh_sections = _parse_results_scale_sections(fresh_md)
    old_sections = _parse_results_scale_sections(existing_md)
    preserved_scales = [s for s in sorted(old_sections) if s not in run_scales]
    if not preserved_scales:
        return fresh_md

    merged: dict[int, str] = dict(fresh_sections)
    for scale in preserved_scales:
        merged[scale] = old_sections[scale]

    scope_idx = fresh_md.find(_SCOPE_HEADING)
    if scope_idx < 0:
        return fresh_md
    scale_matches = list(_SCALE_SECTION_HEADING_RE.finditer(fresh_md))
    if not scale_matches:
        return fresh_md

    head = fresh_md[: scale_matches[0].start()]
    scope = fresh_md[scope_idx:]
    head = _insert_preservation_header_line(head, preserved_scales)
    body = _join_scale_section_bodies(merged)
    return head + body + scope


def _format_results_md(
    scale_results: list[dict[str, Any]],
    meta: dict[str, Any],
) -> str:
    lines: list[str] = []
    lines.append("# muse-memory-kb benchmarks\n")
    lines.append(f"- Generated: {meta['generated']}\n")
    lines.append(f"- Git commit: `{meta['git_commit']}`\n")
    lines.append(f"- Python: {meta['python']}\n")
    lines.append(f"- SQLite: {meta['sqlite']}\n")
    lines.append(f"- grep: {meta['grep']}\n")
    lines.append(f"- ripgrep: {meta['rg']}\n")
    lines.append(f"- OS: {meta['os']}\n")
    lines.append("\n## Reproduce\n\n```bash\n")
    lines.append(meta["reproduce_cmd"])
    lines.append("\n```\n")
    lines.append(
        "\n> Timings use a **first-run** sample (page cache may be warm from corpus "
        "generation/build), then 3 warm-up iterations, then interleaved measured "
        "iterations. Track A uses subprocess CLIs; Track B uses in-process Python APIs "
        "for SQLite and Markdown scan. grep/ripgrep Stage 1 is always subprocess; "
        "Track A Stage 2 uses `md_scan --section-body`, Track B uses in-process "
        "section extraction. ripgrep is omitted if `rg` is not installed.\n"
    )

    for sr in scale_results:
        man = sr["manifest"]
        lines.append(f"\n## Scale {sr['scale']} files\n")
        lines.append(
            f"- Files: {man['files']}, sections: {man['sections']}, "
            f"corpus MB: {man['total_bytes'] / 1e6:.2f}\n"
        )
        meas = sr.get("measurements") or {}
        lines.append(f"- Build: {meas.get('build_ms', sr['build_ms']):.1f} ms\n")
        if meas:
            lines.append(
                f"- DB size: {meas['db_bytes'] / 1e6:.2f} MB vs Markdown "
                f"{meas['md_bytes'] / 1e6:.2f} MB "
                f"(×{meas['db_bytes'] / max(meas['md_bytes'], 1):.2f})\n"
            )
        if man.get("queries"):
            lines.append("\n### Query hit counts (measured)\n\n")
            qmeas = (meas or {}).get("queries") or {}
            for q in man["queries"]:
                if q["kind"] != "search":
                    continue
                qd = qmeas.get(q["id"], {}).get("backends", {})
                for bkey, rec in sorted(qd.items()):
                    if bkey.endswith(":sqlite_api"):
                        lines.append(
                            f"- {q['id']}: {rec.get('hit_count', '?')} sections\n"
                        )
                        break
        lines.append("\n### Query timings (median ms, IQR)\n\n")
        lines.append(
            "| Query | Track | Method | Stage1 med (IQR) | Stage2 med (IQR) | "
            "Hits | Scan | Break-even vs SQLite (same track) |\n"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |\n")
        qmeas = (meas or {}).get("queries") or {}
        for q in man["queries"]:
            qid = q["id"]
            qd = qmeas.get(qid, {}).get("backends", {})
            for bkey, rec in sorted(qd.items()):
                track, method = bkey.split(":", 1)
                s1 = f"{rec['median_ms_stage1']:.2f} ({rec['iqr_ms_stage1']:.2f})"
                s2 = f"{rec['median_ms_stage2']:.2f} ({rec['iqr_ms_stage2']:.2f})"
                scan = rec.get("scan", "")
                be = (
                    ""
                    if method.startswith("sqlite")
                    else rec.get("breakeven_queries", "")
                )
                lines.append(
                    f"| {qid} | {track} | {method} | {s1} | {s2} | "
                    f"{rec.get('hit_count', '')} | {scan} | {be} |\n"
                )

    lines.append(
        "\n## Scope\n\n"
        "Synthetic corpus; not representative of production muse logs. "
        "First-run samples assume a warm page cache unless you cold-boot the host. "
        "Track A / B differ only in SQLite and Markdown invocation (CLI vs API); "
        "grep/rg Stage 1 is subprocess on both tracks (Track A Stage 2 via "
        "`md_scan --section-body`, Track B in-process). "
        "`md_scan_api` Stage 2 median near zero reuses bodies loaded in Stage 1. "
        "Break-even is stage-1 queries to repay build cost vs the same-track SQLite "
        "baseline (Track A: sqlite_cli, Track B: sqlite_api); "
        "N/A means SQLite is not faster per query.\n"
    )
    return "".join(lines)


def main(argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    p = argparse.ArgumentParser(description="Run muse-memory-kb benchmarks.")
    p.add_argument(
        "--scales",
        default="58",
        help="Comma-separated file counts (58,580,5800)",
    )
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--gate-only", action="store_true", help="Build corpus and run gate only")
    args = p.parse_args(argv)

    scales = [int(s.strip()) for s in args.scales.split(",") if s.strip()]
    include_rg = shutil.which("rg") is not None
    backends = _build_backends(include_rg)

    scale_results: list[dict[str, Any]] = []
    for n in scales:
        sr = benchmark_scale(n, seed=args.seed, backends=backends, skip_measure=args.gate_only)
        scale_results.append(sr)
        if sr["gate_errors"]:
            sys.stderr.write("Correctness gate failed:\n")
            for e in sr["gate_errors"][:50]:
                sys.stderr.write(f"  {e}\n")
            raise SystemExit(1)

    if args.gate_only:
        print("Correctness gate passed (gate-only; no RESULTS.md or raw JSON written).")
        return

    meta = {
        "generated": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "git_commit": _git_head(),
        "python": sys.version.replace("\n", " "),
        "sqlite": sqlite3.sqlite_version,
        "grep": _tool_version(["grep", "--version"]),
        "rg": _tool_version(["rg", "--version"]) if include_rg else "skipped (not installed)",
        "os": platform.platform(),
        "reproduce_cmd": f"python3 benchmarks/run_benchmark.py --scales {','.join(str(s) for s in scales)}",
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    raw_path = RESULTS_DIR / f"raw-{ts}.json"
    raw_payload = {"meta": meta, "scales": scale_results}
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(raw_payload, f, ensure_ascii=False, indent=2)

    md = _format_results_md(scale_results, meta)
    if RESULTS_PATH.is_file():
        md = merge_preserved_scale_sections(
            md, RESULTS_PATH.read_text(encoding="utf-8"), set(scales)
        )
    RESULTS_PATH.write_text(md, encoding="utf-8")
    print(f"Wrote {RESULTS_PATH}")
    print(f"Raw JSON: {raw_path}")


if __name__ == "__main__":
    main()