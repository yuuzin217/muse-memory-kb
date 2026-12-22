#!/usr/bin/env python3
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from benchmarks import gen_corpus  # noqa: E402
from benchmarks import md_scan  # noqa: E402
from benchmarks.run_benchmark import (  # noqa: E402
    MONTHLY_SQL,
    RESULTS_PATH,
    StageOut,
    _build_backends,
    _breakeven,
    benchmark_scale,
    main,
    run_correctness_gate,
    _load_queries,
)

PY = os.environ.get(
    "MUSE_MEMORY_KB_PYTHON",
    "/home/hatch/workspace/tools/python-standalone/bin/python3",
)
REPO_CORPUS = REPO / "benchmarks" / "corpus"


def _repo_corpus_entry_names() -> frozenset[str]:
    if not REPO_CORPUS.is_dir():
        return frozenset()
    return frozenset(p.name for p in REPO_CORPUS.iterdir())


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.corpus = os.path.join(self.tmp, "corpus")
        self.db = os.path.join(self.tmp, "bench.db")
        self._repo_corpus_before = _repo_corpus_entry_names()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        after = _repo_corpus_entry_names()
        leaked = after - self._repo_corpus_before
        self.assertFalse(
            leaked,
            msg=f"benchmark test must not add repo corpus entries: {sorted(leaked)}",
        )

    def test_gen_corpus_deterministic_hash(self):
        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=99)
        h1 = gen_corpus.corpus_content_hash(self.corpus)
        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=99)
        h2 = gen_corpus.corpus_content_hash(self.corpus)
        self.assertEqual(h1, h2)

    def test_estimate_tokens_formula(self):
        text = "abcd日本"
        # non-ASCII: 2, ASCII: 4 -> 2 + 4//4 = 3
        self.assertEqual(md_scan.estimate_tokens(text), 3)

    def test_extract_section_matches_first_hit(self):
        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=7)
        manifest = Path(self.corpus) / "manifest.json"
        queries = _load_queries(manifest)
        q = next(item for item in queries if item.kind == "search")
        hits = md_scan.search_sections(self.corpus, q.query)
        self.assertTrue(hits, msg=f"expected hits for {q.query!r}")
        key, sec = hits[0]
        body = md_scan.extract_section(self.corpus, key[0], key[1], key[2])
        self.assertEqual(body, sec["body"])

    def test_correctness_gate_small_corpus(self):
        import muse_memory_kb as mkb

        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=7)
        mkb.build(self.corpus, self.db, "muse")
        manifest = Path(self.corpus) / "manifest.json"
        queries = _load_queries(manifest)
        backends = _build_backends(include_rg=shutil.which("rg") is not None)
        errors = run_correctness_gate(self.corpus, self.db, backends, queries)
        self.assertEqual(errors, [], msg="\n".join(errors[:20]))

    def test_monthly_aggregate_matches_sql(self):
        import muse_memory_kb as mkb
        import sqlite3

        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=3)
        mkb.build(self.corpus, self.db, "muse")
        md_rows = md_scan.monthly_section_counts(self.corpus)
        con = sqlite3.connect(self.db)
        try:
            sql_rows = [
                (str(r[0]), int(r[1])) for r in con.execute(MONTHLY_SQL).fetchall()
            ]
        finally:
            con.close()
        self.assertEqual(md_rows, sql_rows)

    def test_manifest_df_matches_md_scan_hits(self):
        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=7)
        manifest = json.loads((Path(self.corpus) / "manifest.json").read_text())
        df = manifest["embedding"]["df_sections"]
        for q in manifest["queries"]:
            if q["kind"] != "search":
                continue
            expected = df[q["query"]]
            hits = md_scan.search_sections(self.corpus, q["query"])
            self.assertEqual(
                len(hits),
                expected,
                msg=f"{q['id']} {q['query']!r}: manifest={expected} scan={len(hits)}",
            )

    def test_gate_failure_does_not_rewrite_results_md(self):
        import muse_memory_kb as mkb

        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=7)
        mkb.build(self.corpus, self.db, "muse")
        manifest = Path(self.corpus) / "manifest.json"
        queries = _load_queries(manifest)
        backends = _build_backends(include_rg=shutil.which("rg") is not None)

        def broken_search(_c: str, _d: str, _q: str) -> StageOut:
            return StageOut(keys=[("9999-01-01.md", 1, 2)])

        from benchmarks.run_benchmark import Backend

        backends = list(backends)
        backends.append(
            Backend("B", "broken_test", "broken", broken_search, None)
        )
        before = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.is_file() else ""
        errors = run_correctness_gate(self.corpus, self.db, backends, queries)
        after = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.is_file() else ""
        self.assertTrue(errors)
        self.assertEqual(before, after)

    def test_correctness_gate_records_backend_exception(self):
        import muse_memory_kb as mkb

        gen_corpus.generate_corpus(self.corpus, n_files=12, seed=7)
        mkb.build(self.corpus, self.db, "muse")
        manifest = Path(self.corpus) / "manifest.json"
        queries = _load_queries(manifest)
        backends = list(_build_backends(include_rg=False))

        def broken_search(_c: str, _d: str, _q: str) -> StageOut:
            raise json.JSONDecodeError("bad", "{}", 0)

        from benchmarks.run_benchmark import Backend

        backends.append(
            Backend("B", "broken_json", "broken", broken_search, None)
        )
        errors = run_correctness_gate(self.corpus, self.db, backends, queries)
        self.assertTrue(errors)

    def test_main_exit_one_on_gate_failure_no_results_touch(self):
        before = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.is_file() else ""
        fake = {
            "scale": 8,
            "gate_errors": ["injected gate failure"],
            "manifest": {},
            "build_ms": 0,
            "measurements": None,
        }
        with mock.patch("benchmarks.run_benchmark.benchmark_scale", return_value=fake):
            with self.assertRaises(SystemExit) as ctx:
                main(["--scales", "8"])
            self.assertEqual(ctx.exception.code, 1)

        after = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.is_file() else ""
        self.assertEqual(before, after)

    def test_gate_only_does_not_rewrite_results_md(self):
        corpus_base = Path(self.tmp) / "bench_corpus"
        corpus_base.mkdir(parents=True, exist_ok=True)
        before = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.is_file() else ""
        with mock.patch("benchmarks.run_benchmark.CORPUS_BASE", corpus_base):
            main(["--scales", "8", "--gate-only"])
        after = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.is_file() else ""
        self.assertEqual(before, after)

    def test_benchmark_scale_small_corpus_rows_and_breakeven(self):
        backends = _build_backends(include_rg=shutil.which("rg") is not None)
        corpus_base = Path(self.tmp) / "bench_corpus"
        corpus_base.mkdir(parents=True, exist_ok=True)
        with mock.patch("benchmarks.run_benchmark.CORPUS_BASE", corpus_base):
            sr = benchmark_scale(8, seed=11, backends=backends, skip_measure=False)
        self.assertEqual(sr["gate_errors"], [], msg="\n".join(sr["gate_errors"][:20]))
        meas = sr["measurements"]
        self.assertIsNotNone(meas)
        queries = sr["manifest"]["queries"]
        for q in queries:
            qid = q["id"]
            qrec = meas["queries"][qid]
            is_agg = q["kind"] == "aggregate"
            expected_backends = {
                f"{b.track}:{b.method_id}"
                for b in backends
                if not is_agg or b.run_aggregate is not None
            }
            self.assertEqual(set(qrec["backends"].keys()), expected_backends, msg=qid)

        q1 = meas["queries"]["q1_rare"]["backends"]
        cli_med = q1["A:sqlite_cli"]["median_ms_stage1"]
        scan_med = q1["A:md_scan_cli"]["median_ms_stage1"]
        be = q1["A:md_scan_cli"].get("breakeven_queries")
        self.assertNotIn("breakeven_queries", q1["A:sqlite_cli"])
        if scan_med > cli_med:
            self.assertEqual(be, _breakeven(meas["build_ms"], cli_med, scan_med))

    def test_sqlite_scan_kind_q5_q6_like(self):
        backends = _build_backends(include_rg=False)
        corpus_base = Path(self.tmp) / "bench_corpus"
        corpus_base.mkdir(parents=True, exist_ok=True)
        with mock.patch("benchmarks.run_benchmark.CORPUS_BASE", corpus_base):
            sr = benchmark_scale(12, seed=7, backends=backends, skip_measure=False)
        self.assertEqual(sr["gate_errors"], [])
        meas = sr["measurements"]
        for qid, expected in [
            ("q1_rare", "FTS5"),
            ("q5_jp2", "SCAN"),
            ("q6_and_jp2", "SCAN"),
        ]:
            scan = meas["queries"][qid]["backends"]["B:sqlite_api"]["scan"]
            self.assertEqual(scan, expected, msg=qid)


class BenchmarkRepoCorpusGuardTests(unittest.TestCase):
    """Meta-tests: leak guard tolerates pre-existing corpus; detects new entries."""

    def test_entry_diff_no_false_positive_when_preexisting(self):
        with tempfile.TemporaryDirectory() as tmp:
            corpus = Path(tmp) / "corpus"
            corpus.mkdir()
            (corpus / "scale-8").mkdir()
            (corpus / "scale-8.db").touch()

            def names():
                return frozenset(p.name for p in corpus.iterdir())

            before = names()
            after = names()
            self.assertFalse(after - before)

    def test_entry_diff_detects_new_repo_corpus_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            corpus = Path(tmp) / "corpus"
            corpus.mkdir()
            before = frozenset(p.name for p in corpus.iterdir())
            (corpus / "scale-12").mkdir()
            after = frozenset(p.name for p in corpus.iterdir())
            leaked = after - before
            self.assertEqual(leaked, frozenset({"scale-12"}))


class BenchmarkTestsPreexistingCorpus(unittest.TestCase):
    """Pure unit test must pass tearDown when scale-8 already exists in repo corpus."""

    _created_repo_corpus_entries: list[Path] = []

    @classmethod
    def setUpClass(cls):
        REPO_CORPUS.mkdir(parents=True, exist_ok=True)
        for name in ("scale-8", "scale-8.db"):
            path = REPO_CORPUS / name
            if path.exists():
                continue
            if name.endswith(".db"):
                path.touch()
            else:
                path.mkdir()
            cls._created_repo_corpus_entries.append(path)

    @classmethod
    def tearDownClass(cls):
        for path in reversed(cls._created_repo_corpus_entries):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
        cls._created_repo_corpus_entries.clear()

    def setUp(self):
        self._repo_corpus_before = _repo_corpus_entry_names()

    def tearDown(self):
        after = _repo_corpus_entry_names()
        leaked = after - self._repo_corpus_before
        self.assertFalse(
            leaked,
            msg=f"benchmark test must not add repo corpus entries: {sorted(leaked)}",
        )

    def test_pure_unit_survives_teardown_with_preexisting_scale8(self):
        self.assertEqual(md_scan.estimate_tokens("abcd日本"), 3)


if __name__ == "__main__":
    unittest.main()