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

PY = os.environ.get("MUSE_MEMORY_KB_PYTHON", sys.executable)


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

    def test_sql_readonly_denies_vacuum_and_attach(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-01-01.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        target = os.path.join(self.tmp, "leak.db")
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.cli_sql(self.db, f"VACUUM INTO '{target}'")
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.cli_sql(self.db, f"ATTACH DATABASE '{target}' AS evil")

    def test_generic_skips_symlink_and_broken_symlink_ok(self):
        root = os.path.join(self.tmp, "generic")
        os.makedirs(root)
        self._write("real.md", "## R\n\nreal\n", muse_root=root)
        link = os.path.join(root, "link.md")
        os.symlink("real.md", link)
        ext = os.path.join(self.tmp, "outside.md")
        with open(ext, "w", encoding="utf-8") as f:
            f.write("## X\n\nexternal\n")
        os.symlink(ext, os.path.join(root, "external.md"))
        bad = os.path.join(root, "missing.md")
        os.symlink(os.path.join(root, "nope.md"), bad)
        out = mkb.build(root, self.db, "generic")
        self.assertEqual(out["files"], 1)

    def test_frontmatter_four_dashes_not_treated(self):
        meta, body, n = mkb.parse_frontmatter_and_body("----\nkey: x\n---\n\n## S\n\n")
        self.assertEqual(meta, {})
        self.assertEqual(n, 0)
        self.assertTrue(body.startswith("----"))

    def test_frontmatter_bad_close_not_treated(self):
        text = "---\nkey: v\n---not-close\n\n## S\n\nbody\n"
        meta, body, n = mkb.parse_frontmatter_and_body(text)
        self.assertEqual(meta, {})
        self.assertEqual(n, 0)

    def test_frontmatter_unicode_line_separator(self):
        text = "---\nk: v\u2028---\n\nbody\n"
        meta, body, n = mkb.parse_frontmatter_and_body(text)
        self.assertEqual(meta, {"k": "v"})
        self.assertEqual(n, 3)
        self.assertIn("body", body)

    def test_frontmatter_invalid_line_treats_as_body(self):
        text = "---\nnot-a-key-line\n---\n\n## S\n\nx\n"
        meta, body, n = mkb.parse_frontmatter_and_body(text)
        self.assertEqual(meta, {})
        self.assertEqual(n, 0)

    def test_fence_four_backticks_nested(self):
        text = "## A\n\n````\n```\n## inner\n```\n````\n"
        secs = mkb.split_sections(text)
        self.assertEqual(len(secs), 1)
        self.assertEqual(secs[0][0], "A")
        self.assertIn("## inner", secs[0][3])

    def test_fence_same_line_no_open(self):
        text = "## A\n\n``` ```inline``` text ```\n\n## B\n\ntail\n"
        secs = mkb.split_sections(text)
        titles = [s[0] for s in secs]
        self.assertIn("A", titles)
        self.assertIn("B", titles)

    def test_quoted_frontmatter_scalars_stay_strings(self):
        meta, _, _ = mkb.parse_frontmatter_and_body(
            '---\nid: "00123"\nflag: "true"\n---\n'
        )
        self.assertEqual(meta["id"], "00123")
        self.assertEqual(meta["flag"], "true")
        self.assertIsInstance(meta["id"], str)

    def test_muse_stores_frontmatter_meta(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write(
            "2026-10-01.md",
            "---\nmood: calm\n---\n\n# D\n\n## Sec\n\nx\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "muse")
        con = sqlite3.connect(self.db)
        meta = con.execute(
            "SELECT meta FROM docs WHERE path='2026-10-01.md'"
        ).fetchone()[0]
        con.close()
        self.assertEqual(json.loads(meta)["mood"], "calm")

    def test_cli_sql_json_blob(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-11-01.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        script = str(REPO / "muse_memory_kb.py")
        env = os.environ.copy()
        r = subprocess.run(
            [
                PY,
                script,
                "sql",
                self.db,
                "SELECT zeroblob(4)",
                "--json",
            ],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r.returncode, 0)
        data = json.loads(r.stdout)
        self.assertEqual(data[0][0], "00000000")

    def test_get_huge_section_id_no_traceback(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-01.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        huge = 2**80
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.get(self.db, huge)
        script = str(REPO / "muse_memory_kb.py")
        r = subprocess.run(
            [PY, script, "get", self.db, str(huge), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)
        err = json.loads(r.stderr)
        self.assertIn("error", err)

    def test_search_limit_nonpositive(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-02.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.search(self.db, "x", limit=0)
        script = str(REPO / "muse_memory_kb.py")
        r = subprocess.run(
            [PY, script, "search", self.db, "x", "--limit", "0", "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 2)
        err = json.loads(r.stderr)
        self.assertIn("error", err)

    def test_empty_heading_section_skipped(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write(
            "2026-12-03.md",
            "## Real\n\nok\n\n##    \n\n\n## Tail\n\nend\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "muse")
        con = sqlite3.connect(self.db)
        titles = [r[0] for r in con.execute("SELECT title FROM sections")]
        con.close()
        self.assertIn("Real", titles)
        self.assertIn("Tail", titles)
        self.assertEqual(len(titles), 2)

    def test_document_title_ignores_fence_heading(self):
        body = "```\n# Hidden\n```\n\n# Visible\n"
        self.assertEqual(mkb.document_title(body, "x.md"), "Visible")

    def test_like_snippet_case_insensitive(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write(
            "2026-12-04.md",
            "## T\n\nhello WORLD value\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "muse")
        hits = mkb.search(self.db, "world")
        self.assertGreaterEqual(len(hits), 1)
        self.assertIn("WORLD", hits[0]["snippet"])
        self.assertNotIn("\n", hits[0]["snippet"])

    def test_cli_argparse_error_json(self):
        script = str(REPO / "muse_memory_kb.py")
        r = subprocess.run(
            [PY, script, "search", "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        err = json.loads(r.stderr)
        self.assertIn("error", err)

    def test_search_limit_overflow_library_and_cli(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-05.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        over = 9223372036854775807 + 1
        with self.assertRaises(mkb.MuseMemoryKBError) as ctx:
            mkb.search(self.db, "x", limit=over)
        self.assertIn("INTEGER", str(ctx.exception))
        script = str(REPO / "muse_memory_kb.py")
        r = subprocess.run(
            [PY, script, "search", self.db, "x", "--limit", str(over), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr + r.stdout)
        err = json.loads(r.stderr)
        self.assertIn("error", err)
        r2 = subprocess.run(
            [
                PY,
                "-c",
                "import sys; sys.path.insert(0, '.'); import muse_memory_kb as m; "
                "m.main(['search', 'db', 'q', '--limit', str(9223372036854775807 + 1), '--json'])",
            ],
            capture_output=True,
            text=True,
            cwd=str(REPO),
        )
        self.assertNotIn("Traceback", r2.stderr)
        self.assertEqual(r2.returncode, 2)

    def test_fence_info_backtick_not_opener(self):
        text = "## Real\n\n```lang`x\nbody\n\n## After\n\ntail\n"
        secs = mkb.split_sections(text)
        titles = [s[0] for s in secs]
        self.assertIn("Real", titles)
        self.assertIn("After", titles)

    def test_fence_mixed_tilde_backtick_no_false_split(self):
        for md in (
            "## A\n\n~~~ ```\n## Fake\n~~~\n\n## B\n\nok\n",
            "## A\n\n~~~```md\n## Fake\n~~~\n\n## B\n\nok\n",
            "## A\n\n``` ~~~\n## Fake\n```\n\n## B\n\nok\n",
            "## A\n\n~~~ ~~~\n## Fake\n~~~\n\n## B\n\nok\n",
            "## A\n\n~~~ ``` ~~~\n## Fake\n~~~\n\n## B\n\nok\n",
            "## A\n\n~~~~ ~~~ ~~~~\n## Fake\n~~~~\n\n## B\n\nok\n",
        ):
            with self.subTest(md=md[:20]):
                secs = mkb.split_sections(md)
                titles = [s[0] for s in secs]
                self.assertIn("A", titles)
                self.assertIn("B", titles)
                self.assertNotIn("Fake", titles)

    def test_frontmatter_markdown_after_nonempty_key_not_stripped(self):
        """D-2: blocks with Date:/lists after a key must not be treated as frontmatter."""
        cases = (
            (
                "---\n# Meeting Summary\nDate: 2026-12-19\n- Discussed roadmap\n"
                "- Assigned owners\n## Action Items\n---\n\n## Next\n\nbody\n",
            ),
            (
                "---\nauthor:\n  name: Alice\n- orphan item\n## Lost\n---\n\n## Next\n\nbody\n",
            ),
        )
        for (text,) in cases:
            with self.subTest(text=text[:40]):
                meta, body, n = mkb.parse_frontmatter_and_body(text)
                self.assertEqual(meta, {}, text)
                self.assertEqual(n, 0, text)
                self.assertIn("## Next", body)
                self.assertIn("body", body)
                root = os.path.join(self.tmp, "muse")
                os.makedirs(root, exist_ok=True)
                self._write("2026-12-19.md", text, muse_root=root)
                mkb.build(root, self.db, "muse")
                con = sqlite3.connect(self.db)
                titles = [r[0] for r in con.execute("SELECT title FROM sections")]
                con.close()
                self.assertIn("Next", titles, text)
                if "Action Items" in text:
                    self.assertIn("Action Items", titles, text)
                if "Lost" in text:
                    self.assertIn("Lost", titles, text)

    def test_frontmatter_list_only_without_key_not_treated(self):
        cases = (
            ("---\n# Main Title\n- alpha item\n## Lost Section\n---\n\n## Body\n\nx\n",),
            ("---\n- alpha\n- beta\n---\n\n## Body\n\nx\n",),
            ("---\n- Note: check logs\n- buy milk\n---\n\n## Body\n\nx\n",),
        )
        for (text,) in cases:
            with self.subTest(text=text[:30]):
                meta, body, n = mkb.parse_frontmatter_and_body(text)
                self.assertEqual(meta, {}, text)
                self.assertEqual(n, 0, text)
                self.assertIn("---", body)
                self.assertIn("## Body", body)

    def test_utf8_bom_frontmatter(self):
        root = os.path.join(self.tmp, "generic")
        os.makedirs(root)
        content = "\ufeff---\nk: v\n---\n\n## Sec\n\nbody\n"
        path = os.path.join(root, "bom.md")
        with open(path, "wb") as f:
            f.write(content.encode("utf-8"))
        mkb.build(root, self.db, "generic")
        hits = mkb.search(self.db, "body")
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(hits[0]["title"], "Sec")

    def test_heading_only_dash_block_not_frontmatter(self):
        text = "---\n# Not frontmatter\n## Real\n\n---\n\n## Sec\n\nx\n"
        meta, body, n = mkb.parse_frontmatter_and_body(text)
        self.assertEqual(meta, {})
        self.assertEqual(n, 0)
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-06.md", text, muse_root=root)
        mkb.build(root, self.db, "muse")
        con = sqlite3.connect(self.db)
        titles = [r[0] for r in con.execute("SELECT title FROM sections")]
        con.close()
        self.assertIn("Sec", titles)

    def test_search_raw_empty_returns_empty_no_sqlite_leak(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-07.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        self.assertEqual(mkb.search(self.db, "", raw=True), [])
        self.assertEqual(mkb.search(self.db, "   ", raw=True), [])

    def test_search_bad_match_wrapped_muse_error(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-08.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        with self.assertRaises(mkb.MuseMemoryKBError) as ctx:
            mkb.search(self.db, '"unclosed', raw=True)
        self.assertIn("SQLite", str(ctx.exception))

    def test_authorizer_recursive_and_pragma_read_only(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-09.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        rows = mkb.cli_sql(
            self.db,
            "WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM cnt WHERE x<3) "
            "SELECT x FROM cnt",
        )
        self.assertEqual([r[0] for r in rows], [1, 2, 3])
        ver = mkb.cli_sql(self.db, "PRAGMA user_version")
        self.assertEqual(ver[0][0], 1)
        info = mkb.cli_sql(
            self.db,
            "SELECT name FROM pragma_table_info('docs') ORDER BY cid LIMIT 1",
        )
        self.assertTrue(info)
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.cli_sql(self.db, "PRAGMA query_only = 0")
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.cli_sql(self.db, "PRAGMA user_version = 0")

    def test_frontmatter_list_and_inner_quote_scalar(self):
        meta, _, _ = mkb.parse_frontmatter_and_body(
            "---\ntags:\n  - one\n  - two\nquote: \"say \\\"hi\\\"\"\n---\n"
        )
        self.assertEqual(meta["tags"], ["one", "two"])
        self.assertEqual(meta["quote"], '"say \\"hi\\""')

    def test_connect_readonly_closes_on_bad_schema(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        mkb.build(root, self.db, "muse")
        con = sqlite3.connect(self.db)
        con.execute("PRAGMA user_version = 0")
        con.commit()
        con.close()
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.connect_readonly(self.db)

    def test_build_new_db_mode_and_bad_profile_no_dir(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        new_db = os.path.join(self.tmp, "nested", "fresh.db")
        mkb.build(root, new_db, "muse")
        mode = os.stat(new_db).st_mode & 0o777
        self.assertEqual(mode, 0o644)
        bad_out = os.path.join(self.tmp, "should_not_exist", "x.db")
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.build(root, bad_out, "nope")
        self.assertFalse(os.path.exists(os.path.dirname(bad_out)))

    def test_muse_skips_symlink(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-10.md", "## R\n\nreal\n", muse_root=root)
        os.symlink("2026-12-10.md", os.path.join(root, "2026-12-11.md"))
        out = mkb.build(root, self.db, "muse")
        self.assertEqual(out["files"], 1)

    def test_argv_wants_json_ignores_after_double_dash(self):
        self.assertFalse(
            mkb._argv_wants_json(["search", "db", "--", "term", "--json"])
        )
        self.assertTrue(mkb._argv_wants_json(["search", "db", "q", "--json"]))

    def test_main_entrypoint_search_limit_error_json(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-11.md", "## A\n\nneedle\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        over = 9223372036854775807 + 1
        with self.assertRaises(SystemExit) as ctx:
            mkb.main(
                ["search", self.db, "needle", "--limit", str(over), "--json"]
            )
        self.assertEqual(ctx.exception.code, 2)

    def test_fence_tilde_info_allows_tilde_in_info(self):
        md = "## A\n\n~~~ foo~bar\n## Fake\n~~~\n\n## B\n\nok\n"
        secs = mkb.split_sections(md)
        titles = [s[0] for s in secs]
        self.assertIn("A", titles)
        self.assertIn("B", titles)
        self.assertNotIn("Fake", titles)
        md2 = "## A\n\n~~~ ```\nbody\n~~~\n\n## B\n\nok\n"
        secs2 = mkb.split_sections(md2)
        self.assertEqual([s[0] for s in secs2], ["A", "B"])

    def test_authorizer_rejects_empty_pragma_assignment(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-12.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        for sql in (
            "PRAGMA trusted_schema = ''",
            "PRAGMA query_only = ''",
            "PRAGMA user_version = ''",
        ):
            with self.subTest(sql=sql):
                with self.assertRaises(mkb.MuseMemoryKBError):
                    mkb.cli_sql(self.db, sql)

    def test_authorizer_pragma_name_case_insensitive(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-13.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        ver = mkb.cli_sql(self.db, "PRAGMA USER_VERSION")
        self.assertEqual(ver[0][0], 1)
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.cli_sql(self.db, "PRAGMA QUERY_ONLY = 0")

    def test_authorizer_pragma_function_not_via_pragma_assign(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-14.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        rows = mkb.cli_sql(
            self.db,
            "SELECT name FROM pragma_table_info('docs') ORDER BY cid LIMIT 1",
        )
        self.assertTrue(rows)
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.cli_sql(self.db, "PRAGMA pragma_table_info = 1")

    def test_search_raw_empty_after_validation(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-15.md", "## A\n\nx\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        missing = os.path.join(self.tmp, "no.db")
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.search(missing, "", raw=True)
        with self.assertRaises(mkb.MuseMemoryKBError):
            mkb.search(self.db, "", raw=True, sort="nope")
        self.assertEqual(mkb.search(self.db, "", raw=True), [])
        self.assertEqual(mkb.search(self.db, "   ", raw=True), [])

    def test_argv_wants_json_prefix_forms(self):
        for flag in ("--j", "--js", "--jso", "--json"):
            with self.subTest(flag=flag):
                self.assertTrue(
                    mkb._argv_wants_json(["search", "db", "q", flag])
                )

    def test_main_entrypoint_json_error_abbreviated_flag(self):
        root = os.path.join(self.tmp, "muse")
        os.makedirs(root)
        self._write("2026-12-16.md", "## A\n\nneedle\n", muse_root=root)
        mkb.build(root, self.db, "muse")
        over = 9223372036854775807 + 1
        r = subprocess.run(
            [
                PY,
                str(REPO / "muse_memory_kb.py"),
                "search",
                self.db,
                "needle",
                "--limit",
                str(over),
                "--js",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)
        err = json.loads(r.stderr)
        self.assertIn("error", err)

    def test_frontmatter_zero_indent_mapping_array_and_wrapped_list(self):
        """0-indent block lists: mapping-array items and wrapped scalars."""
        meta_auth, _, n_auth = mkb.parse_frontmatter_and_body(
            "---\nauthors:\n- name: Alice\n  role: lead\n- name: Bob\n  role: dev\n---\n\n## B\n\n"
        )
        self.assertGreater(n_auth, 0)
        self.assertEqual(
            meta_auth["authors"],
            ["name: Alice", "name: Bob"],
        )
        meta_items, _, n_items = mkb.parse_frontmatter_and_body(
            "---\nitems:\n- first line\n  continued\n- second item\n---\n\n## B\n\n"
        )
        self.assertGreater(n_items, 0)
        self.assertEqual(meta_items["items"], ["first line", "second item"])

    def test_frontmatter_zero_indent_list_and_comment_in_list(self):
        meta, _, _ = mkb.parse_frontmatter_and_body(
            "---\ntags:\n# pick one\n- alpha\n- beta\n---\n"
        )
        self.assertEqual(meta["tags"], ["alpha", "beta"])
        meta2, _, _ = mkb.parse_frontmatter_and_body(
            "---\nitems:\n- one\n- two\nkey: val\n---\n"
        )
        self.assertEqual(meta2["items"], ["one", "two"])
        self.assertEqual(meta2["key"], "val")

    def test_frontmatter_nested_list_items_not_in_parent_meta(self):
        """P3-A: deeper ``- `` lines are nested content, not parent list scalars."""
        meta, _, n = mkb.parse_frontmatter_and_body(
            "---\nauthors:\n- name: Alice\n  roles:\n    - admin\n- name: Bob\n  role: dev\n---\n\n## B\n\n"
        )
        self.assertGreater(n, 0)
        self.assertEqual(meta["authors"], ["name: Alice", "name: Bob"])
        meta_body, _, n_body = mkb.parse_frontmatter_and_body(
            "---\nbody: |\n  - fix bug\n  - later\nother: x\n---\n\n## B\n\n"
        )
        self.assertGreater(n_body, 0)
        self.assertEqual(meta_body.get("other"), "x")
        self.assertNotIn("- fix bug", str(meta_body.values()))

    def test_frontmatter_tab_bullet_not_fake_key(self):
        """P3-B: ``-\t`` lines are list markers, not ``key:`` pairs."""
        meta, body, n = mkb.parse_frontmatter_and_body(
            "---\nDate: 2026-12-19\n-\thttps://example.com\n---\n\n## Next\n\nbody\n"
        )
        self.assertEqual(meta, {})
        self.assertEqual(n, 0)
        self.assertIn("## Next", body)
        meta_ok, _, n_ok = mkb.parse_frontmatter_and_body(
            "---\nlinks:\n-\thttps://good.example\n---\n\n## B\n\n"
        )
        self.assertGreater(n_ok, 0)
        self.assertEqual(meta_ok["links"], ["https://good.example"])

    def test_frontmatter_nested_yaml_and_inline_comment_empty_key(self):
        """P2/P3: indented lists and block scalars stay valid; inline # on empty keys."""
        accept_cases = (
            "---\nauthor:\n  name: Alice\n  roles:\n    - admin\n---\n\n## B\n\n",
            "---\nauthors:\n  - name: Alice\n    role: lead\n  - name: Bob\n    role: dev\n---\n\n## B\n\n",
            "---\nsummary: |\n  Changes:\n  - fix bug\n---\n\n## B\n\n",
            "---\nitems:\n  - first line\n    continued\n  - second item\n---\n\n## B\n\n",
            "---\ntags: # topic tags\n- alpha\n- beta\n---\n\n## B\n\n",
        )
        for text in accept_cases:
            with self.subTest(text=text[:35]):
                meta, body, n = mkb.parse_frontmatter_and_body(text)
                self.assertGreater(n, 0, text)
                self.assertTrue(meta, text)
                self.assertIn("## B", body)
                self.assertNotIn("---", body.split("## B")[0])
        meta_tags, _, n_tags = mkb.parse_frontmatter_and_body(
            "---\ntags: # topic tags\n- alpha\n- beta\n---\n\n## B\n\n"
        )
        self.assertEqual(n_tags, 5)
        self.assertEqual(meta_tags["tags"], ["alpha", "beta"])
        reject_texts = (
            "---\nDate: 2026-12-19\n- Discussed roadmap\n---\n\n## Next\n\nbody\n",
            "---\nauthor:\n  name: Alice\n- orphan item\n---\n\n## Next\n\nbody\n",
            "---\ntags:\n  - alpha\n- orphan item\n---\n\n## Next\n\nbody\n",
            "---\nkey: x\n- https://evil\n---\n\n## Next\n\nbody\n",
        )
        for text in reject_texts:
            with self.subTest(text=text[:35]):
                meta, body, n = mkb.parse_frontmatter_and_body(text)
                self.assertEqual(meta, {}, text)
                self.assertEqual(n, 0, text)
                self.assertIn("## Next", body)

    def test_generic_plain_text_omits_none_dates(self):
        root = os.path.join(self.tmp, "generic")
        os.makedirs(root)
        self._write(
            "docs/overview.md",
            "# Overview\n\n## Section\n\nalpha beta\n",
            muse_root=root,
        )
        mkb.build(root, self.db, "generic")
        script = str(REPO / "muse_memory_kb.py")
        env = os.environ.copy()
        r_stats = subprocess.run(
            [PY, script, "stats", self.db],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r_stats.returncode, 0)
        self.assertIn("Files: 1", r_stats.stdout)
        self.assertNotIn("None", r_stats.stdout)
        self.assertNotRegex(r_stats.stdout, r"Files: \d+ \(")
        r_search = subprocess.run(
            [PY, script, "search", self.db, "alpha"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r_search.returncode, 0)
        self.assertNotIn("None", r_search.stdout)
        self.assertRegex(r_search.stdout, r"#\d+ \| Section \|")
        sid = mkb.search(self.db, "alpha", limit=1)[0]["id"]
        r_get = subprocess.run(
            [PY, script, "get", self.db, str(sid)],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r_get.returncode, 0)
        self.assertNotIn("None", r_get.stdout)
        self.assertTrue(r_get.stdout.startswith("# Section |"))

        r_search_json = subprocess.run(
            [PY, script, "search", self.db, "alpha", "--json"],
            capture_output=True,
            text=True,
            env=env,
        )
        hits = json.loads(r_search_json.stdout)
        self.assertIsNone(hits[0]["date"])

    def test_missing_sqlite3_json(self):
        fake_dir = os.path.join(self.tmp, "fakepath2")
        os.makedirs(fake_dir)
        with open(os.path.join(fake_dir, "sqlite3.py"), "w") as f:
            f.write("raise ImportError('no sqlite3')\n")
        env = os.environ.copy()
        env["PYTHONPATH"] = fake_dir + os.pathsep + env.get("PYTHONPATH", "")
        r = subprocess.run(
            [PY, str(REPO / "muse_memory_kb.py"), "stats", "x.db", "--json"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r.returncode, 1)
        err = json.loads(r.stderr)
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()