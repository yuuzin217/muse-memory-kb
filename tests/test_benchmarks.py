#!/usr/bin/env python3
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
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
    _format_results_md,
    _insert_preservation_header_line,
    _parse_results_scale_sections,
    benchmark_scale,
    main,
    merge_preserved_scale_sections,
    run_correctness_gate,
    _load_queries,
)

REPO_CORPUS = REPO / "benchmarks" / "corpus"

_SCALE_OR_SCOPE_HEADING_RE = re.compile(r"^## (?:Scale \d+ files|Scope)\n", re.MULTILINE)
_FROZEN_BENCHMARK_TIME = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)


def _assert_scale_and_scope_headings_have_blank_line_before(md: str) -> None:
    for m in _SCALE_OR_SCOPE_HEADING_RE.finditer(md):
        pos = m.start()
        if pos < 2:
            raise AssertionError(f"heading too early in document: {m.group(0)!r}")
        if md[pos - 2 : pos] != "\n\n":
            snippet = md[max(0, pos - 3) : pos + 20]
            raise AssertionError(
                f"expected exactly two newlines before {m.group(0)!r}, near {snippet!r}"
            )
        if pos >= 3 and md[pos - 3] == "\n":
            raise AssertionError(f"extra newline before {m.group(0)!r} at offset {pos}")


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
            sr = benchmark_scale(
                8,
                seed=11,
                backends=backends,
                skip_measure=False,
                iterations=1,
                warmup=0,
            )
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

    def _fake_scale_result(self, scale: int) -> dict:
        return {
            "scale": scale,
            "manifest": {
                "files": scale,
                "sections": 10,
                "total_bytes": 12345,
                "queries": [],
            },
            "build_ms": 100.0,
            "gate_errors": [],
            "measurements": {
                "build_ms": 100.0,
                "md_bytes": 12345,
                "db_bytes": 60000,
                "queries": {},
            },
        }

    def _run_fake_benchmark_write_results(
        self,
        tmp_results: Path,
        scales: int | list[int],
        *,
        freeze_generated_time: bool = False,
    ) -> None:
        if isinstance(scales, int):
            scale_list = [scales]
        else:
            scale_list = list(scales)
        corpus_base = Path(self.tmp) / "bench_corpus"
        corpus_base.mkdir(parents=True, exist_ok=True)
        results_dir = Path(self.tmp) / "bench_results"

        def fake_benchmark_scale(n: int, **_kwargs):
            return self._fake_scale_result(n)

        patches = [
            mock.patch("benchmarks.run_benchmark.RESULTS_PATH", tmp_results),
            mock.patch("benchmarks.run_benchmark.RESULTS_DIR", results_dir),
            mock.patch("benchmarks.run_benchmark.CORPUS_BASE", corpus_base),
            mock.patch(
                "benchmarks.run_benchmark.benchmark_scale",
                side_effect=fake_benchmark_scale,
            ),
        ]
        if freeze_generated_time:
            frozen = _FROZEN_BENCHMARK_TIME

            class _FrozenDateTime(datetime):
                @classmethod
                def now(cls, tz=None):
                    if tz is not None:
                        return frozen.astimezone(tz)
                    return frozen.replace(tzinfo=None)

            patches.append(
                mock.patch("benchmarks.run_benchmark.datetime", _FrozenDateTime)
            )

        with ExitStack() as stack:
            for patcher in patches:
                stack.enter_context(patcher)
            main(["--scales", ",".join(str(s) for s in scale_list)])

    def test_results_md_preserves_unrun_scale_sections(self):
        if not RESULTS_PATH.is_file():
            self.skipTest("RESULTS.md missing")
        existing = RESULTS_PATH.read_text(encoding="utf-8")
        sections_before = _parse_results_scale_sections(existing)
        if 5800 not in sections_before:
            self.skipTest("no Scale 5800 section in RESULTS.md")
        preserved_scales = [s for s in (8, 58, 580, 5800) if s in sections_before]
        tmp_results = Path(self.tmp) / "RESULTS.md"
        tmp_results.write_text(existing, encoding="utf-8")
        self._run_fake_benchmark_write_results(
            tmp_results, 8, freeze_generated_time=True
        )
        out = tmp_results.read_text(encoding="utf-8")
        sections_after = _parse_results_scale_sections(out)
        for scale in preserved_scales:
            if scale == 8:
                continue
            self.assertEqual(
                sections_after[scale],
                sections_before[scale],
                msg=f"Scale {scale} section must be byte-identical",
            )
        self.assertRegex(
            out,
            r"- OS: .+\n- Preserved scale sections from earlier runs:",
        )
        heading_positions = [
            out.find(f"## Scale {s} files") for s in sorted(sections_after)
        ]
        self.assertTrue(all(p > 0 for p in heading_positions))
        self.assertEqual(heading_positions, sorted(heading_positions))
        scope_pos = out.find("## Scope\n")
        self.assertGreater(scope_pos, heading_positions[-1])
        _assert_scale_and_scope_headings_have_blank_line_before(out)
        self._run_fake_benchmark_write_results(
            tmp_results, 8, freeze_generated_time=True
        )
        out_repeat = tmp_results.read_text(encoding="utf-8")
        self.assertEqual(out, out_repeat)

    def test_results_md_merge_section_heading_spacing(self):
        if not RESULTS_PATH.is_file():
            self.skipTest("RESULTS.md missing")
        existing = RESULTS_PATH.read_text(encoding="utf-8")
        sections_before = _parse_results_scale_sections(existing)
        if not {58, 580, 5800}.issubset(sections_before):
            self.skipTest("need Scale 58/580/5800 sections in RESULTS.md")
        cases: list[int | list[int]] = [
            58,
            [58, 580],
            8,
            10000,
            5800,
        ]
        for fresh_scales in cases:
            with self.subTest(fresh_scales=fresh_scales):
                tmp_results = Path(self.tmp) / f"RESULTS-{fresh_scales}.md"
                tmp_results.write_text(existing, encoding="utf-8")
                self._run_fake_benchmark_write_results(
                    tmp_results,
                    fresh_scales,
                    freeze_generated_time=True,
                )
                out = tmp_results.read_text(encoding="utf-8")
                _assert_scale_and_scope_headings_have_blank_line_before(out)
                if isinstance(fresh_scales, int):
                    run_set = {fresh_scales}
                else:
                    run_set = set(fresh_scales)
                for scale, body in sections_before.items():
                    if scale in run_set:
                        continue
                    self.assertEqual(
                        _parse_results_scale_sections(out)[scale],
                        body,
                        msg=f"preserved scale {scale}",
                    )
                self._run_fake_benchmark_write_results(
                    tmp_results,
                    fresh_scales,
                    freeze_generated_time=True,
                )
                out_again = tmp_results.read_text(encoding="utf-8")
                self.assertEqual(out, out_again)

    def test_results_md_partial_rerun_orders_scales_ascending(self):
        if not RESULTS_PATH.is_file():
            self.skipTest("RESULTS.md missing")
        existing = RESULTS_PATH.read_text(encoding="utf-8")
        sections_before = _parse_results_scale_sections(existing)
        if not {58, 580, 5800}.issubset(sections_before):
            self.skipTest("need Scale 58/580/5800 sections in RESULTS.md")
        tmp_results = Path(self.tmp) / "RESULTS.md"
        tmp_results.write_text(existing, encoding="utf-8")
        self._run_fake_benchmark_write_results(tmp_results, 5800)
        out = tmp_results.read_text(encoding="utf-8")
        pos_58 = out.find("## Scale 58 files")
        pos_580 = out.find("## Scale 580 files")
        pos_5800 = out.find("## Scale 5800 files")
        self.assertLess(pos_58, pos_580)
        self.assertLess(pos_580, pos_5800)
        self.assertEqual(sections_before[58], _parse_results_scale_sections(out)[58])
        self.assertEqual(sections_before[580], _parse_results_scale_sections(out)[580])

    def test_merge_preserved_scale_sections_two_section_blank_line(self):
        meta = {
            "generated": "t",
            "git_commit": "deadbeef",
            "python": "py",
            "sqlite": "3",
            "grep": "g",
            "rg": "rg",
            "os": "test-os",
            "reproduce_cmd": "cmd",
        }
        old_sr = {
            "scale": 58,
            "manifest": {"files": 58, "sections": 1, "total_bytes": 1000, "queries": []},
            "build_ms": 1.0,
            "measurements": {"build_ms": 1.0, "md_bytes": 1000, "db_bytes": 2000, "queries": {}},
        }
        new_sr = {
            "scale": 580,
            "manifest": {"files": 580, "sections": 1, "total_bytes": 2000, "queries": []},
            "build_ms": 2.0,
            "measurements": {"build_ms": 2.0, "md_bytes": 2000, "db_bytes": 4000, "queries": {}},
        }
        existing = _format_results_md([old_sr, new_sr], meta)
        section_58 = _parse_results_scale_sections(existing)[58]
        fresh = _format_results_md([new_sr], meta)
        merged = merge_preserved_scale_sections(fresh, existing, {580})
        merged_sections = _parse_results_scale_sections(merged)
        self.assertEqual(merged_sections[58], section_58)
        self.assertIn("|\n\n## Scale 580 files", merged)

    def test_insert_preservation_header_line_no_blank_before_bullet(self):
        head = "# t\n- OS: linux\n\n## Reproduce\n\n"
        out = _insert_preservation_header_line(head, [58, 5800])
        self.assertIn("- OS: linux\n- Preserved scale sections", out)
        self.assertNotIn("- OS: linux\n\n- Preserved", out)

    def test_sqlite_scan_kind_q5_q6_like(self):
        backends = [
            b
            for b in _build_backends(include_rg=False)
            if b.method_id.startswith("sqlite")
        ]
        corpus_base = Path(self.tmp) / "bench_corpus"
        corpus_base.mkdir(parents=True, exist_ok=True)
        with mock.patch("benchmarks.run_benchmark.CORPUS_BASE", corpus_base):
            sr = benchmark_scale(
                8,
                seed=7,
                backends=backends,
                skip_measure=False,
                iterations=1,
                warmup=0,
            )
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
    """Meta-tests: run real BenchmarkTests setUp/tearDown against patched REPO_CORPUS."""

    def _run_case_lifecycle(self, case: BenchmarkTests) -> None:
        case.setUp()
        try:
            getattr(case, case._testMethodName)()
        finally:
            case.tearDown()

    def test_benchmark_tests_teardown_no_false_positive_with_preexisting(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_corpus = Path(tmp) / "corpus"
            fake_corpus.mkdir()
            (fake_corpus / "scale-8").mkdir()
            (fake_corpus / "scale-8.db").touch()

            with mock.patch(f"{__name__}.REPO_CORPUS", fake_corpus):
                case = BenchmarkTests(methodName="test_estimate_tokens_formula")
                self._run_case_lifecycle(case)

    def test_benchmark_tests_teardown_detects_new_repo_corpus_writes(self):
        class LeakyBenchmarkTests(BenchmarkTests):
            def test_writes_repo_corpus(self):
                REPO_CORPUS.mkdir(parents=True, exist_ok=True)
                (REPO_CORPUS / "scale-12").mkdir()

        with tempfile.TemporaryDirectory() as tmp:
            fake_corpus = Path(tmp) / "corpus"
            fake_corpus.mkdir()

            with mock.patch(f"{__name__}.REPO_CORPUS", fake_corpus):
                case = LeakyBenchmarkTests(methodName="test_writes_repo_corpus")
                case.setUp()
                try:
                    case.test_writes_repo_corpus()
                finally:
                    with self.assertRaises(AssertionError):
                        case.tearDown()


if __name__ == "__main__":
    unittest.main()