#!/usr/bin/env python3
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import muse_memory_kb as mkb  # noqa: E402

PY = os.environ.get(
    "MUSE_MEMORY_KB_PYTHON",
    "/home/hatch/workspace/tools/python-standalone/bin/python3",
)


class MuseMemoryKBTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "test.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, rel: str, content: str, *, muse_root: str | None = None) -> str:
        base = muse_root if muse_root is not None else self.tmp
        path = os.path.join(base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    def test_muse_build_stats_counts(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write(
            "2026-01-01.md",
            "# Day one\n\n## Alpha\n\nhello 日本語テスト\n\n## Beta\n\nother\n",
            muse_root=root,
        )
        self._write(
            "2026-01-02.md",
            "## Only section\n\ncontent\n",
            muse_root=root,
        )
        out = mkb.build(root, self.db, "muse")
        self.assertEqual(out["files"], 2)
        st = mkb.stats(self.db)
        self.assertEqual(st["files"], 2)
        self.assertEqual(st["sections"], out["sections"])
        self.assertGreaterEqual(st["sections"], 3)

    def test_generic_build_meta_doc_count(self):
        root = os.path.join(self.tmp, "generic")
        os.makedirs(root)
        self._write(
            "a.md",
            "---\nstatus: done\ncount: 3\n---\n\n# Doc A\n\n## One\n\nbody one\n",
            muse_root=root,
        )
        self._write(
            "sub/b.md",
            "---\nstatus: open\n---\n\n## Section\n\nRedis と Python\n",
            muse_root=root,
        )
        self._write(
            "fm_only.md",
            "---\ntitle: lonely\n---\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "generic")
        st = mkb.stats(self.db)
        self.assertEqual(st["files"], 3)
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM docs").fetchone()[0], 3)
        self.assertEqual(
            con.execute(
                "SELECT json_extract(meta, '$.status') FROM docs WHERE path='a.md'"
            ).fetchone()[0],
            "done",
        )
        con.close()

    def test_search_japanese_partial_and_and_raw_or(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write(
            "2026-03-01.md",
            "## 語彙\n\n部分一致検索のサンプル文です。\n\n## Other\n\nzzz\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "muse")
        hits = mkb.search(self.db, "部分一致")
        self.assertTrue(any("部分" in h["snippet"] or "一致" in h["snippet"] for h in hits))
        hits_and = mkb.search(self.db, "部分一致 サンプル")
        self.assertGreaterEqual(len(hits_and), 1)
        hits_or = mkb.search(self.db, "部分一致 OR zzz", raw=True)
        self.assertGreaterEqual(len(hits_or), 2)

    def test_search_two_char_like(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-04-01.md", "## T\n\nAI はここ\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        hits = mkb.search(self.db, "AI")
        self.assertGreaterEqual(len(hits), 1)

    def test_like_wildcard_escape(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write(
            "2026-05-01.md",
            "## With pct\n\n100% done\n\n## Plain\n\nno special\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "muse")
        con = sqlite3.connect(self.db)
        total = con.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
        con.close()
        self.assertEqual(total, 2)
        pct = mkb.search(self.db, "%", limit=100)
        self.assertEqual(len(pct), 1)
        self.assertIn("pct", pct[0]["title"])

    def test_fence_no_split(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write(
            "2026-06-01.md",
            "## Real\n\n```md\n## Fake heading\n```\n\n## Second\n\ntail\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "muse")
        con = sqlite3.connect(self.db)
        titles = [r[0] for r in con.execute("SELECT title FROM sections ORDER BY id")]
        con.close()
        self.assertIn("Real", titles)
        self.assertIn("Second", titles)
        self.assertNotIn("Fake heading", titles)

    def test_frontmatter_line_numbers(self):
        root = os.path.join(self.tmp, "generic")
        os.makedirs(root)
        content = "---\nk: v\n---\n\n# T\n\n## Sec\n\nline\n"
        self._write("num.md", content, muse_root=root)
        mkb.build(root, self.db, "generic")
        con = sqlite3.connect(self.db)
        start, end = con.execute(
            "SELECT start_line, end_line FROM sections WHERE title='Sec'"
        ).fetchone()
        con.close()
        lines = content.splitlines()
        sec_idx = next(i for i, l in enumerate(lines, 1) if l.startswith("## Sec"))
        self.assertEqual(start, sec_idx)

    def test_frontmatter_not_in_section_bodies(self):
        root = os.path.join(self.tmp, "generic")
        os.makedirs(root)
        content = "---\nstatus: draft\n---\n\n# T\n\n## Sec\n\nbody text\n"
        self._write("fm.md", content, muse_root=root)
        mkb.build(root, self.db, "generic")
        con = sqlite3.connect(self.db)
        bodies = [r[0] for r in con.execute("SELECT body FROM sections")]
        con.close()
        self.assertTrue(bodies)
        for b in bodies:
            self.assertNotIn("status: draft", b)
            self.assertNotIn("---", b.splitlines()[0] if b.splitlines() else "")
        self.assertEqual(mkb.search(self.db, "status"), [])

    def test_empty_db_stats(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        mkb.build(root, self.db, "muse")
        st = mkb.stats(self.db)
        self.assertEqual(st["files"], 0)
        self.assertEqual(st["sections"], 0)
        self.assertEqual(st["avg_section_chars"], 0)

    def test_wrong_user_version(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        mkb.build(root, self.db, "muse")
        con = sqlite3.connect(self.db)
        con.execute("PRAGMA user_version = 0")
        con.commit()
        con.close()
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.search(self.db, "x")

    def test_build_failure_keeps_existing_db(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-07-01.md", "## A\n\nok\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        with open(self.db, "rb") as f:
            before = f.read()
        missing = os.path.join(self.tmp, "nope")
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.build(missing, self.db, "muse")
        with open(self.db, "rb") as f:
            after = f.read()
        self.assertEqual(before, after)

    def test_cli_json_success_and_error(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-08-01.md", "## A\n\nfindme\n", muse_root=root)
        script = str(REPO / "muse_memory_kb.py")
        env = os.environ.copy()
        r = subprocess.run(
            [PY, script, "build", root, self.db, "--profile", "muse", "--json"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r.returncode, 0)
        data = json.loads(r.stdout)
        self.assertEqual(data["files"], 1)
        r2 = subprocess.run(
            [PY, script, "search", self.db, "findme", "--json"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r2.returncode, 0)
        hits = json.loads(r2.stdout)
        self.assertIsInstance(hits, list)
        r3 = subprocess.run(
            [PY, script, "get", self.db, "99999", "--json"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r3.returncode, 1)
        err = json.loads(r3.stderr)
        self.assertIn("error", err)

    def test_missing_sqlite3_message(self):
        fake_dir = os.path.join(self.tmp, "fakepath")
        os.makedirs(fake_dir)
        with open(os.path.join(fake_dir, "sqlite3.py"), "w") as f:
            f.write("raise ImportError('no sqlite3')\n")
        env = os.environ.copy()
        env["PYTHONPATH"] = fake_dir + os.pathsep + env.get("PYTHONPATH", "")
        r = subprocess.run(
            [PY, str(REPO / "muse_memory_kb.py"), "--version"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r.returncode, 1)
        self.assertIn("sqlite3", r.stderr.lower())
        self.assertNotIn("Traceback", r.stderr)

    def test_split_sections_unit(self):
        text = "## A\n\n```\n## inner\n```\n"
        secs = mkb.split_sections(text)
        self.assertEqual(len(secs), 1)
        self.assertEqual(secs[0][0], "A")

    def test_muse_skips_date_named_directory(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        os.makedirs(os.path.join(root, "2026-09-01.md"))
        self._write("2026-09-02.md", "## OK\n\nx\n", muse_root=root)
        out = mkb.build(root, self.db, "muse")
        self.assertEqual(out["files"], 1)


if __name__ == "__main__":
    unittest.main()