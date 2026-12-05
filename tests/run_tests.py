#!/usr/bin/env python3
"""Tests for both versions. Run: python3 tests/run_tests.py (needs python3 and node)."""
import json, os, random, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = [sys.executable, os.path.join(ROOT, "python", "prompt_pack_linter.py")]
JS = ["node", os.path.join(ROOT, "node", "prompt-pack-linter.js")]
IMPLS = {"python": PY, "node": JS}


def run(cmd, *args):
    p = subprocess.run(cmd + list(args), capture_output=True)
    return p.returncode, p.stdout, p.stderr


def write(d, name, data):
    p = os.path.join(d, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


class Golden(unittest.TestCase):
    def test_golden(self):
        # An empty file cannot be stored by GitHub's web upload, so the fixture is made here.
        open(os.path.join(HERE, "fixtures", "bad", "empty.md"), "wb").close()
        for name, cmd in IMPLS.items():
            for d, code in (("good", 0), ("bad", 1)):
                fx = os.path.join(HERE, "fixtures", d)
                rc, out, _ = run(cmd, fx)
                self.assertEqual(rc, code, (name, d))
                self.assertEqual(out, open(os.path.join(HERE, "expected", d + ".txt"), "rb").read(), (name, d, "text"))
                rc, out, _ = run(cmd, fx, "--json")
                self.assertEqual(out, open(os.path.join(HERE, "expected", d + ".json"), "rb").read(), (name, d, "json"))


class Rules(unittest.TestCase):
    def lint(self, cmd, files, *extra):
        with tempfile.TemporaryDirectory() as d:
            for k, v in files.items():
                write(d, k, v)
            rc, out, _ = run(cmd, d, "--json", *extra)
            return rc, json.loads(out)

    def test_line_numbers_and_rules(self):
        for name, cmd in IMPLS.items():
            rc, j = self.lint(cmd, {
                "a.md": "line one is fine and long enough\nline two\nuse [open here\nmore\n",
                "b.md": "ok text that is long enough [x]\n\n\n{{a}} and {{ }}\n",
                "c.md": "text long enough for the check here\r\nTODO later\r\n",
            })
            f = {(x["file"], x["rule"]): x["line"] for x in j["findings"]}
            self.assertEqual(f[("a.md", "unclosed-placeholder")], 3, name)
            self.assertEqual(f[("b.md", "empty-placeholder")], 4, name)
            self.assertEqual(f[("c.md", "todo-marker")], 2, name)
            self.assertEqual(rc, 1)

    def test_fenced_code_ignored(self):
        for name, cmd in IMPLS.items():
            rc, j = self.lint(cmd, {"a.md": "Intro text that is long enough.\n```\n[ { {{ ]] }}\n```\nEnd [ok]\n"})
            self.assertEqual(j["findings"], [], name)
            self.assertEqual(rc, 0)

    def test_links_and_checkboxes_not_placeholders(self):
        for name, cmd in IMPLS.items():
            rc, j = self.lint(cmd, {"a.md": "See [docs](https://x.y) and {{topic}}. Tasks: [ ] one [x] two\n"})
            self.assertEqual(j["findings"], [], name)

    def test_strict_and_exit_codes(self):
        for name, cmd in IMPLS.items():
            with tempfile.TemporaryDirectory() as d:
                write(d, "w.md", "Write about [topic] and {{audience}} together.\n")
                self.assertEqual(run(cmd, d)[0], 0, name)
                self.assertEqual(run(cmd, d, "--strict")[0], 1, name)
                self.assertEqual(run(cmd)[0], 2, name)
                self.assertEqual(run(cmd, d, "--bogus")[0], 2, name)
                self.assertEqual(run(cmd, os.path.join(d, "nope"))[0], 2, name)
                self.assertEqual(run(cmd, d, "--ext")[0], 2, name)

    def test_ext_ignore_hidden(self):
        for name, cmd in IMPLS.items():
            with tempfile.TemporaryDirectory() as d:
                write(d, "a.md", "")
                write(d, "b.prompt", "")
                write(d, ".hidden.md", "")
                write(d, ".git/x.md", "")
                write(d, "README.md", "")
                write(d, "sub/c.TXT", "")
                rc, out, _ = run(cmd, d, "--json")
                self.assertEqual([x["file"] for x in json.loads(out)["findings"]], ["a.md", "sub/c.TXT"], name)
                rc, out, _ = run(cmd, d, "--json", "--ext", "prompt", "--ignore", "x")
                self.assertEqual([x["file"] for x in json.loads(out)["findings"]], ["b.prompt"], name)

    def test_single_file(self):
        for name, cmd in IMPLS.items():
            with tempfile.TemporaryDirectory() as d:
                write(d, "z.md", "")
                rc, out, _ = run(cmd, os.path.join(d, "z.md"))
                self.assertIn(b"z.md:1  error  empty-file", out, name)


class Agree(unittest.TestCase):
    """Random packs: the Python and Node versions must print identical bytes."""

    PIECES = ["[topic]", "[Topic]", "[", "]", "{{name}}", "{{Name}}", "{{", "}}", "{{ }}", "[]", "[ x ]",
              "[docs](u)", "```", "  ```js", "TODO", "XXX", "lorem ipsum", "Lorem ipsum", "plain words here",
              "caf\u00e9", "\u65e5\u672c\u8a9e", "\U0001F600", "a" * 30, "\t", "  ", "\r"]

    def gen(self, rnd, d):
        n = rnd.randint(1, 8)
        names = []
        for i in range(n):
            stem = rnd.choice(["a", "A", "b", "c d", "x\u00e9", "\U0001F600p", "z"])
            ext = rnd.choice(["md", "txt", "MD", "md", "csv"])
            sub = rnd.choice(["", "", "sub/", "Sub/", "\u00e9/"])
            names.append(sub + stem + str(rnd.randint(0, 2)) + "." + ext)
        base = [" ".join(rnd.choice(self.PIECES) for _ in range(rnd.randint(0, 6))) for _ in range(3)]
        for nm in names:
            kind = rnd.random()
            if kind < 0.1:
                data = bytes(rnd.randint(0, 255) for _ in range(rnd.randint(0, 20)))
            elif kind < 0.3:
                data = rnd.choice(base).encode()
            else:
                lines = []
                for _ in range(rnd.randint(0, 6)):
                    lines.append(" ".join(rnd.choice(self.PIECES) for _ in range(rnd.randint(0, 6))))
                data = rnd.choice(["\n", "\r\n"]).join(lines).encode("utf-8")
                if rnd.random() < 0.1:
                    data = b"\xef\xbb\xbf" + data
            write(d, nm, data)

    def test_fuzz(self):
        rnd = random.Random(20261205)
        diffs = 0
        total_findings = 0
        for i in range(300):
            with tempfile.TemporaryDirectory() as d:
                self.gen(rnd, d)
                for extra in ([], ["--json"], ["--strict"]):
                    a = run(PY, d, *extra)
                    b = run(JS, d, *extra)
                    if a[:2] != b[:2]:
                        diffs += 1
                        print("DIFF", i, extra, a[1][:300], b[1][:300], file=sys.stderr)
                    if not extra:
                        total_findings += a[1].count(b"\n") - 1
        self.assertEqual(diffs, 0)
        self.assertGreater(total_findings, 300)
        print("fuzz: 300 packs x 3 modes identical; %d findings compared" % total_findings)


if __name__ == "__main__":
    unittest.main(verbosity=2)
