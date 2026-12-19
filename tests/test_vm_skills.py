"""Offline integration tests. Run python3 -m unittest discover -s tests."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SKILLS = {
    "budget": "vm-budget", "checkpoint": "task-checkpoint", "queue": "lease-queue",
    "cursor": "read-delta", "delta": "workspace-delta", "run": "timebox-run",
    "memory": "memory-search", "page": "extract-webpage", "archive": "select-archive",
    "bundle": "pack-artifacts", "office": "office-slice"
}


def script(name):
    return ROOT/SKILLS[name]/"scripts"/(name + ".py")


class VM(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name).resolve()

    def save(self, name, data):
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def call(self, key, *args, code=0):
        cmd = [sys.executable, "-I", "-B", str(script(key)), *map(str, args)]
        r = subprocess.run(cmd, cwd=self.path, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=12, stdin=subprocess.DEVNULL)
        out = r.stdout.decode("utf-8")
        err = r.stderr.decode("utf-8", "replace")
        self.assertNotIn("Traceback (most recent call last)", err)
        self.assertEqual(r.returncode, code, (cmd, out[:250], err[:250]))
        return err if code and err else out

    def query(self, key, *args):
        return json.loads(self.call(key, *args))

    def test_entrypoints(self):
        for name, slug in SKILLS.items():
            with self.subTest(name=name):
                self.assertIn("usage:", self.call(name, "--help"))
                doc = (ROOT/slug/"SKILL.md").read_text("utf-8")
                self.assertEqual(doc.splitlines()[1], "name: " + slug)
                self.assertIn("scripts/" + name + ".py", doc)
                self.assertIn("$" + slug, (ROOT/slug/"agents"/"openai.yaml").read_text("utf-8"))

    def test_resource_caps(self):
        status = self.query("budget", "--ram", 1, "--cap", 2, "--need", "missing-skill-test-bin")
        self.assertIn(status["workers"], (0, 1, 2))
        self.assertEqual(status["missing_tools"], ["missing-skill-test-bin"])
        self.assertEqual(self.query("budget", "--ram", 1, "--scratch", 10**18)["workers"], 0)
        self.call("budget", "--ram", 0, code=2)

    def test_group_limits(self):
        spec = importlib.util.spec_from_file_location("vm_budget", script("budget"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.save("a/b/cpu.max", "300000 100000")
        self.save("a/b/memory.max", "1024")
        self.save("a/b/memory.current", "768")
        self.save("a/cpu.max", "50000 100000")
        self.save("a/memory.max", "4096")
        self.save("a/memory.current", "3200")
        self.assertEqual(mod.group_limits(self.path, "0::/a/b"), (0.5, 256))
        self.assertEqual(mod.group_limits(self.path, ""), (None, None))

    def test_checkpoint_relocate(self):
        self.save("src/data.txt", "内容")
        self.save("src/out.csv", "x\n12")
        self.call("checkpoint", "save", "c.json", "--root", "src", "--input", "data.txt",
                  "--output", "out.csv", "--goal", "check", "--next", "run")
        (self.path/"src").rename(self.path/"copy")
        args = ["resume", "c.json", "--root", "copy"]
        state = self.query("checkpoint", *args)
        self.assertEqual(state["verified"], 2)
        (self.path/"copy/out.csv").unlink()
        self.save("copy/data.txt", "変更")
        self.assertEqual(json.loads(self.call("checkpoint", *args, code=3))["drift"], 2)

    def test_checkpoint_no_overwrite(self):
        item = self.save("existing.json", "old")
        self.call("checkpoint", "save", "existing.json", "--goal", "task", "--next", "n", code=1)
        self.assertEqual(item.read_text(), "old")

    def test_checkpoint_rejects_escape(self):
        self.save("info", "x")
        self.save("job/input", "y")
        self.call("checkpoint", "save", "save.json", "--root", "job", "--input", "../info",
                  "--goal", "task", "--next", "step", code=1)
        self.assertFalse((self.path/"save.json").exists())

    def batch(self, count=4):
        self.save("tasks.jsonl", "".join(json.dumps({"id": str(n), "v": n}) + "\n" for n in range(count)))
        self.call("queue", "db", "init", "tasks.jsonl")

    def test_concurrent_claims(self):
        self.batch(6)
        with ThreadPoolExecutor(max_workers=6) as pool:
            claims = list(pool.map(lambda _: self.query("queue", "db", "claim"), range(8)))
        items = [c for c in claims if c["item"]]
        self.assertEqual(sorted(c["item"]["v"] for c in items), list(range(6)))
        self.assertEqual(len(set(c["ticket"] for c in items)), 6)
        self.assertEqual(self.query("queue", "db", "status")["leased"], 6)

    def test_reclaim_after_expiration(self):
        self.batch(1)
        a = self.query("queue", "db", "claim")
        with sqlite3.connect(self.path/"db") as db:
            db.execute("UPDATE jobs SET until=0")
        db.close()
        b = self.query("queue", "db", "claim")
        self.assertEqual(b["attempt"], 2)
        self.assertNotEqual(a["ticket"], b["ticket"])
        self.save("r.json", "123")
        self.call("queue", "db", "done", a["ticket"], "r.json", code=1)
        self.call("queue", "db", "renew", b["ticket"])
        self.call("queue", "db", "done", b["ticket"], "r.json")
        self.call("queue", "db", "done", b["ticket"], "r.json", code=1)
        self.assertEqual(self.query("queue", "db", "export"), {"id": "0", "result": 123})

    def test_batch_order_and_precision(self):
        self.batch(2)
        a, b = [self.query("queue", "db", "claim") for _ in range(2)]
        self.save("r.json", '{\n "n":1.00000000000000001\n}')
        self.call("queue", "db", "done", b["ticket"], "r.json")
        self.call("queue", "db", "export", code=1)
        self.assertIn("1.00000000000000001", self.call("queue", "db", "export", "--partial"))
        self.call("queue", "db", "release", a["ticket"])
        new = self.query("queue", "db", "claim")
        self.call("queue", "db", "done", new["ticket"], "r.json")
        output = self.call("queue", "db", "export")
        self.assertEqual([json.loads(row)["id"] for row in output.splitlines()], ["0", "1"])

    def test_duplicate_batch_rollback(self):
        self.save("bad", '{"id":"x"}\n{"id":"x"}\n')
        self.call("queue", "db", "init", "bad", code=1)
        self.assertFalse((self.path/"db").exists())
        original = self.save("db", "existing")
        self.call("queue", "db", "init", "bad", code=1)
        self.assertEqual(original.read_text(), "existing")

    def test_cursor_utf8(self):
        text = "abc日本語ZZZ\n"
        log = self.save("log", text.encode()[:5])
        args = ("log", "--cursor", "pos", "--budget", 4)
        header, out = self.call("cursor", *args).split("\n", 1)
        self.assertEqual(out, "abc")
        self.assertEqual(json.loads(header)["pending"], 1)
        with log.open("ab") as f:
            f.write(text.encode()[5:])
        for _ in range(7):
            header, data = self.call("cursor", *args).split("\n", 1)
            out += data
            if not json.loads(header)["more"]:
                break
        self.assertEqual(out, text)
        self.assertEqual(self.call("cursor", *args).partition("\n")[2], "")

    def test_cursor_rewrite_and_rotate(self):
        self.save("log", "abcdef")
        args = ("log", "--cursor", "pos")
        self.call("cursor", *args, "--peek")
        self.assertFalse((self.path/"pos").exists())
        self.call("cursor", *args)
        self.save("log", "123456")
        self.assertIn("rewritten", self.call("cursor", *args))
        self.save("log", "xy")
        self.assertIn("truncated", self.call("cursor", *args))
        (self.path/"log").rename(self.path/"old")
        self.save("log", "12")
        self.assertIn("replaced", self.call("cursor", *args))
        self.call("cursor", "old", "--cursor", "pos", code=1)

    @unittest.skipUnless(os.name == "posix", "POSIX only")
    def test_tail_and_status(self):
        code = 'import sys; print("X"*80000+"FIN");sys.exit(13)'
        result = self.call("run", "--timeout", 4, "--tail", 64, "--", sys.executable, "-c", code, code=13)
        self.assertIn("tail-bytes=64", result)
        self.assertTrue(result.endswith("FIN\n"))

    @unittest.skipUnless(os.name == "posix", "POSIX only")
    def test_idle_and_wall_timeout(self):
        for mode, options in (("idle", ["--idle", 0.15, "--timeout", 3]), ("timeout", ["--timeout", 0.15])):
            result = self.call("run", *options, "--grace", 0.05, "--", sys.executable, "-c",
                               "import time;time.sleep(5)", code=124)
            self.assertIn("result=" + mode, result)

    @unittest.skipUnless(os.name == "posix", "POSIX only")
    def test_group_termination(self):
        sub = "import time,pathlib;time.sleep(1.2);pathlib.Path('late').touch()"
        parent = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{sub!r}]);time.sleep(8)"
        self.call("run", "--timeout", 0.4, "--grace", 0.05, "--", sys.executable, "-c", parent, code=124)
        time.sleep(1)
        self.assertFalse((self.path/"late").exists())

    def test_snapshot_unique_moves_and_edits(self):
        self.save("work/new.txt", "abc")
        self.save("work/stable", "data")
        self.save("work/ignore.raw", "raw")
        self.call("delta", "save", "work", "snap", "--exclude", "*.raw")
        (self.path/"work/new.txt").rename(self.path/"work/renamed.txt")
        self.save("work/stable", "diff")
        self.save("work/new.raw", "x")
        out = self.call("delta", "compare", "work", "snap")
        self.assertIn("changed=1 moved?=1 removed=0", out)
        self.assertNotIn("new.raw", out)

    def test_snapshot_duplicates_not_renamed(self):
        for s in ("a", "b"):
            self.save("tree/"+s, "same")
        self.call("delta", "save", "tree", "snapshot")
        (self.path/"tree/b").rename(self.path/"tree/c")
        out = self.call("delta", "compare", "tree", "snapshot")
        self.assertIn("added=1 changed=0 moved?=0 removed=1", out)
        self.call("delta", "save", "tree", "tree/snapshot", code=2)

    def test_note_index(self):
        self.save("notes/daily.md", "# 価格\n料金は月額300円です。\n# 試験\nrelease date\n")
        self.save("notes/private.bin", "料金一覧")
        self.save("notes/.hidden.md", "料金一覧")
        args = ["notes", "料金", "--db", "memo.db", "-C", 0]
        out = self.call("memory", *args)
        self.assertIn("daily.md:2-2", out)
        self.assertIn("月額300円", out)
        self.assertNotIn("料金一覧", out)
        self.assertIn("indexed=0", self.call("memory", *args))
        self.save("notes/daily.md", "他の情報")
        self.assertIn("matches=0", self.call("memory", *args))
        (self.path/"notes/daily.md").unlink()
        self.assertIn("removed=1", self.call("memory", *args))

    def test_note_fullwidth_and_exact_order(self):
        self.save("notes/a.txt", "ＡＰＩの更新\n")
        self.save("notes/b.txt", "api changes\n")
        out = self.call("memory", "notes", "api changes", "--top", 1)
        self.assertIn("b.txt", out)
        self.assertIn("更新", self.call("memory", "notes", "api"))

    def test_saved_html(self):
        self.save("test.html", '<nav>wrong</nav><main><p>公開日</p><p>deadline <a href="../docs">詳細</a>'
                  '<a href="javascript:void(0)">more</a></p><p hidden>hidden</p><script>script</script></main>')
        out = self.call("page", "test.html", "--base", "https://example.org/content/today/",
                        "--links", "--find", "DEADLINE", "-C", 1)
        self.assertIn("https://example.org/content/docs", out)
        self.assertIn("公開日", out)
        for text in ("wrong", "javascript", "hidden", "script"):
            self.assertNotIn(text, out)

    def test_pagination(self):
        self.save("input.html", "<p>ABCあ</p>"*95)
        pages, offset = [], 0
        for _ in range(20):
            text = self.call("page", "input.html", "--budget", 180, "--offset", offset)
            self.assertLessEqual(len(text), 180)
            part, more, suffix = text.partition("\n[more: --offset ")
            pages.append(part)
            if not more:
                break
            offset = int(suffix.split("]")[0])
        self.assertEqual("".join(pages), self.call("page", "input.html"))

    def zipped(self, files, path="a.zip"):
        with zipfile.ZipFile(self.path/path, "w", zipfile.ZIP_DEFLATED) as z:
            for n, v in files.items():
                z.writestr(n, v)

    def test_zip_selection(self):
        self.zipped({"input/例.txt":"必要", "other":"skip", "../outside":"bad"})
        self.assertIn("[blocked]", self.call("archive", "a.zip"))
        self.call("archive", "a.zip", "--match", "*.txt", "--into", "sel")
        self.assertEqual((self.path/"sel/input/例.txt").read_text("utf-8"), "必要")
        self.assertFalse((self.path/"sel/other").exists())
        self.call("archive", "a.zip", "--match", "*", "--into", "all", code=1)
        self.assertFalse((self.path/"all").exists())
        self.assertFalse((self.path/"outside").exists())

    def test_zip_cap_and_file_collisions(self):
        for files in ({"A":"x", "a":"y"}, {"a/b":"x","a":"y"}, {"a":"x"*1048577}, {"CON":"x"}):
            self.zipped(files)
            self.call("archive", "a.zip", "--match", "*", "--into", "out", "--max-mib", 1, code=1)
            self.assertFalse((self.path/"out").exists())

    def test_zip_symlink(self):
        meta = zipfile.ZipInfo("pointer")
        meta.create_system = 3
        meta.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.zipped({meta: "../other"})
        self.call("archive", "a.zip", "--match", "*", "--into", "out", code=1)

    def test_tar_subset_and_links(self):
        with tarfile.open(self.path/"a.tar.gz", "w:gz") as t:
            a = tarfile.TarInfo("./folder/data")
            a.size = 3
            t.addfile(a, io.BytesIO(b"ABC"))
            symlink = tarfile.TarInfo("alias")
            symlink.type = tarfile.SYMTYPE
            symlink.linkname = "../outside"
            t.addfile(symlink)
        self.call("archive", "a.tar.gz", "--match", "folder/*", "--into", "out")
        self.assertEqual((self.path/"out/folder/data").read_bytes(), b"ABC")
        self.call("archive", "a.tar.gz", "--match", "alias", "--into", "links", code=1)

    def test_bundle_reproducible(self):
        self.save("dir/a", "x")
        self.save("dir/b", "内容")
        self.save("dir/private", "skip")
        self.call("bundle", "create", "one.zip", "--root", "dir", "b", "a")
        self.call("bundle", "create", "two.zip", "--root", "dir", "a", "b")
        self.assertEqual((self.path/"one.zip").read_bytes(), (self.path/"two.zip").read_bytes())
        with zipfile.ZipFile(self.path/"one.zip") as z:
            self.assertEqual(z.namelist(), ["a","b","MANIFEST.json"])
            m = json.loads(z.read("MANIFEST.json"))
            self.assertEqual(m["files"]["a"]["sha256"], hashlib.sha256(b"x").hexdigest())
        self.call("bundle", "verify", "two.zip")
        self.call("bundle", "create", "two.zip", "dir/a", code=1)

    def test_manifest_mismatch(self):
        self.save("a", "x")
        self.call("bundle", "create", "good.zip", "a")
        with zipfile.ZipFile(self.path/"good.zip") as z:
            self.zipped({"a":"y", "MANIFEST.json":z.read("MANIFEST.json")})
        self.assertIn("mismatch", self.call("bundle", "verify", "a.zip", code=1))

    def test_word_paragraph(self):
        self.zipped({"word/document.xml": '<doc><p><r><t>first</t></r></p><p><t>sec</t><t>ond</t></p></doc>'})
        out = self.call("office", "a.zip", "--find", "SECOND")
        self.assertIn("2|second", out)
        self.assertNotIn("first", out)

    def test_sheet_shared_strings_and_formula(self):
        self.zipped({"xl/workbook.xml": '<doc xmlns:r="r"><sheet name="DATA" r:id="r1"/></doc>',
                     "xl/_rels/workbook.xml.rels": '<r><rel Id="r1" Target="/xl/worksheets/sheet2.xml"/></r>',
                     "xl/worksheets/sheet2.xml": '<worksheet><row r="3"><c r="C3" t="s"><v>0</v></c>'
                     '<c r="D3"><f>1+1</f><v>2</v></c><c r="E3"><f>TODAY()</f></c></row></worksheet>',
                     "xl/sharedStrings.xml": '<sst><si><t>項目</t></si></sst>'})
        out = self.call("office", "a.zip", "--part", 1, "--start", 3)
        self.assertIn("C3:項目 | D3:2 | E3:(uncached)", out)
        self.assertIn("D3:=1+1", self.call("office", "a.zip", "--formulas"))

    def test_slide_order(self):
        self.zipped({"ppt/presentation.xml": '<doc xmlns:r="r"><sldId r:id="B"/><sldId r:id="A"/></doc>',
                     "ppt/_rels/presentation.xml.rels": '<r><rel Id="A" Target="slides/1.xml"/>'
                     '<rel Id="B" Target="slides/2.xml"/></r>',
                     "ppt/slides/1.xml": "<s><p><t>first</t></p></s>",
                     "ppt/slides/2.xml": "<s><p><t>second</t></p></s>"})
        out = self.call("office", "a.zip", "--part", 1)
        self.assertIn("second", out)
        self.assertNotIn("first", out)

    def test_cursor_raw_and_peek(self):
        self.save("utf8", "データ\n")
        args = ("utf8", "--cursor", "pos", "--raw")
        self.assertEqual(self.call("cursor", *args, "--peek"), "データ\n")
        self.assertEqual(self.call("cursor", *args), "データ\n")
        self.assertEqual(self.call("cursor", *args), "")
        self.save("utf8", "データ\n追加")
        self.assertEqual(self.call("cursor", *args), "追加")

    def test_compare_original_and_retried_arrivals(self):
        self.batch(1)
        old = self.query("queue", "db", "claim", "--seconds", 1)
        time.sleep(1.1)
        new = self.query("queue", "db", "claim")
        self.save("result.json", "[1,2]")
        self.assertNotEqual(old["ticket"], new["ticket"])
        self.call("queue", "db", "done", old["ticket"], "result.json", code=1)
        self.call("queue", "db", "done", new["ticket"], "result.json")
        self.assertEqual(self.query("queue", "db", "status")["attempts"], 2)

    def test_hidden_bad_markup(self):
        self.save("p.html", "<head><title>title</title><body><main>valid</main></body>")
        self.assertIn("valid", self.call("page", "p.html"))
        self.call("page", "p.html", "--base", "none", code=2)

    def test_changing_files_same_size(self):
        self.save("files/f", "abcdefgh")
        self.call("delta", "save", "files", "index")
        self.save("files/f", "abcdEfgh")
        self.assertIn("changed=1", self.call("delta", "compare", "files", "index"))


if __name__ == "__main__":
    unittest.main()
