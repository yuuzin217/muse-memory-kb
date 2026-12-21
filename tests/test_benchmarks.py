#!/usr/bin/env python3
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from benchmarks import gen_corpus  # noqa: E402
from benchmarks import md_scan  # noqa: E402
from benchmarks.run_benchmark import (  # noqa: E402
    MONTHLY_SQL,
    _build_backends,
    run_correctness_gate,
    _load_queries,
)

PY = os.environ.get(
    "MUSE_MEMORY_KB_PYTHON",
    "/home/hatch/workspace/tools/python-standalone/bin/python3",
)


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.corpus = os.path.join(self.tmp, "corpus")
        self.db = os.path.join(self.tmp, "bench.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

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


if __name__ == "__main__":
    unittest.main()