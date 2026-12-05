#!/usr/bin/env python3
"""AMIIC Prompt Pack Linter (Python version). Standard library only."""
import json
import os
import re
import sys

VERSION = "1.0.0"
FLAGS = re.ASCII
WS = re.compile(r"[ \t\r\n\f\v]+")
SQ = re.compile(r"\[([^\[\]\n]*)\]")
CU = re.compile(r"\{\{([^{}\n]*)\}\}")
TODO = re.compile(r"\bTODO\b|\bFIXME\b|\bXXX\b|\b[Ll]orem ipsum\b", FLAGS)
MIN_LEN = 20
MAX_LEN = 20000


def strip_ws(s):
    return s.strip(" \t\r\n\f\v")


def skey(s):
    # UTF-16 code unit order, so Python and Node sort the same way.
    return s.encode("utf-16-be", "surrogatepass")


def usage():
    return (
        "Usage: prompt_pack_linter.py PATH [--json] [--strict] [--ext md,txt] [--ignore NAME]...\n"
        "  PATH      a folder of prompt files, or one file\n"
        "  --json    print the report as JSON\n"
        "  --strict  exit 1 on warnings too\n"
        "  --ext     file extensions to check (default md,txt)\n"
        "  --ignore  file name to skip, repeatable (default: README.md, README.txt)\n"
    )


def parse_args(argv):
    o = {"path": None, "json": False, "strict": False, "ext": ["md", "txt"], "ignore": []}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            o["json"] = True
        elif a == "--strict":
            o["strict"] = True
        elif a in ("--ext", "--ignore"):
            i += 1
            if i >= len(argv):
                return None
            if a == "--ext":
                o["ext"] = [e.strip().lstrip(".").lower() for e in argv[i].split(",") if e.strip()]
            else:
                o["ignore"].append(argv[i].lower())
        elif a.startswith("-") or o["path"] is not None:
            return None
        else:
            o["path"] = a
        i += 1
    if o["path"] is None or not o["ext"]:
        return None
    if not o["ignore"]:
        o["ignore"] = ["readme.md", "readme.txt"]
    return o


def collect(path, exts, ignore):
    """Return list of (relpath, abspath) sorted."""
    if os.path.isfile(path):
        return [(os.path.basename(path), path)]
    out = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not os.path.islink(os.path.join(root, d))]
        for f in files:
            full = os.path.join(root, f)
            if f.startswith(".") or os.path.islink(full):
                continue
            if f.lower() in ignore:
                continue
            ext = f.rsplit(".", 1)[-1].lower() if "." in f else ""
            if ext not in exts:
                continue
            rel = os.path.relpath(full, path).replace(os.sep, "/")
            out.append((rel, full))
    out.sort(key=lambda t: skey(t[0]))
    return out


def lint_text(text):
    """Return list of (line, rule, severity, message) for one decoded file."""
    f = []
    lines = text.split("\n")
    lines = [l[:-1] if l.endswith("\r") else l for l in lines]
    if not WS.sub("", text):
        return [(1, "empty-file", "error", "The file is empty.")]
    # code fences
    live = []  # (lineno, text) outside fences
    in_fence = False
    fence_line = 0
    for n, l in enumerate(lines, 1):
        if l.lstrip(" ").startswith("```"):
            if in_fence:
                in_fence = False
            else:
                in_fence = True
                fence_line = n
            continue
        if not in_fence:
            live.append((n, l))
    if in_fence:
        f.append((fence_line, "unclosed-code-fence", "error", "A code fence is opened but never closed."))
    if len(strip_ws(text)) < MIN_LEN:
        f.append((1, "too-short", "warning", "Under %d characters. Is it a real prompt?" % MIN_LEN))
    if len(text) > MAX_LEN:
        f.append((1, "too-long", "warning", "Over %d characters." % MAX_LEN))
    # brackets
    for opener, closer, name in (("[", "]", "square bracket"),):
        depth = 0
        first_open = 0
        bad = 0
        for n, l in live:
            for ch in l:
                if ch == opener:
                    if depth == 0:
                        first_open = n
                    depth += 1
                elif ch == closer:
                    if depth == 0:
                        bad = bad or n
                    else:
                        depth -= 1
        if bad:
            f.append((bad, "unclosed-placeholder", "error", "A closing ] has no opening [."))
        if depth > 0:
            f.append((first_open, "unclosed-placeholder", "error", "A [ is never closed."))
    opens = closes = 0
    first_open = bad = 0
    for n, l in live:
        for m in re.finditer(r"\{\{|\}\}", l):
            if m.group(0) == "{{":
                if opens == closes and not first_open:
                    first_open = n
                opens += 1
            else:
                closes += 1
                if closes > opens and not bad:
                    bad = n
    if bad:
        f.append((bad, "unclosed-placeholder", "error", "A closing }} has no opening {{."))
    if opens > closes:
        f.append((first_open, "unclosed-placeholder", "error", "A {{ is never closed."))
    # empty placeholders
    for n, l in live:
        for m in SQ.finditer(l):
            if m.group(1) == "":
                f.append((n, "empty-placeholder", "error", "An empty [] placeholder."))
                break
        for m in CU.finditer(l):
            if not strip_ws(m.group(1)):
                f.append((n, "empty-placeholder", "error", "An empty {{}} placeholder."))
                break
    # placeholder names
    names = []  # (line, style, name)
    for n, l in live:
        for m in SQ.finditer(l):
            inner = strip_ws(m.group(1))
            after = l[m.end():m.end() + 1]
            if not inner or after == "(" or inner in ("x", "X"):
                continue
            names.append((n, "square", inner))
        for m in CU.finditer(l):
            inner = strip_ws(m.group(1))
            if inner:
                names.append((n, "curly", inner))
    styles = {s for _, s, _ in names}
    if len(styles) > 1:
        line = min(n for n, s, _ in names if s == "curly")
        f.append((line, "mixed-placeholder-style", "warning", "Uses both [name] and {{name}} placeholders."))
    groups = {}
    for n, _, nm in names:
        groups.setdefault(nm.lower(), []).append((n, nm))
    for key in sorted(groups):
        spell = sorted({nm for _, nm in groups[key]}, key=skey)
        if len(spell) > 1:
            line = min(n for n, _ in groups[key])
            f.append((line, "placeholder-case-mismatch", "warning",
                      "Same placeholder spelled differently: " + ", ".join(spell) + "."))
    for n, l in live:
        if TODO.search(l):
            f.append((n, "todo-marker", "warning", "Contains a TODO, FIXME, XXX or lorem ipsum marker."))
            break
    return f


def run(opts):
    files = collect(opts["path"], set(opts["ext"]), set(opts["ignore"]))
    findings = []
    seen_content = {}
    seen_stem = {}
    for rel, full in files:
        with open(full, "rb") as fh:
            raw = fh.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            findings.append((rel, 1, "not-utf8", "error", "The file is not valid UTF-8."))
            continue
        if text.startswith("\ufeff"):
            text = text[1:]
        for line, rule, sev, msg in lint_text(text):
            findings.append((rel, line, rule, sev, msg))
        norm = strip_ws(WS.sub(" ", text)).lower()
        if norm:
            if norm in seen_content:
                findings.append((rel, 1, "duplicate-content", "error",
                                 "Same content as " + seen_content[norm] + "."))
            else:
                seen_content[norm] = rel
        d, _, base = rel.rpartition("/")
        stem = (d + "/" if d else "") + (base.rsplit(".", 1)[0] if "." in base else base)
        stem = stem.lower()
        if stem in seen_stem:
            findings.append((rel, 1, "duplicate-name", "warning",
                             "Same name as " + seen_stem[stem] + " apart from case or extension."))
        else:
            seen_stem[stem] = rel
    sev_order = {"error": 0, "warning": 1}
    findings.sort(key=lambda x: (skey(x[0]), x[1], sev_order[x[3]], x[2]))
    return len(files), findings


def main(argv):
    opts = parse_args(argv)
    if opts is None:
        sys.stderr.write(usage())
        return 2
    if not os.path.exists(opts["path"]):
        sys.stderr.write("Path not found: %s\n" % opts["path"])
        return 2
    n, findings = run(opts)
    errors = sum(1 for x in findings if x[3] == "error")
    warnings = len(findings) - errors
    if opts["json"]:
        out = {
            "version": VERSION,
            "files_checked": n,
            "summary": {"errors": errors, "warnings": warnings},
            "findings": [{"file": a, "line": b, "rule": c, "severity": d, "message": e}
                         for a, b, c, d, e in findings],
        }
        sys.stdout.buffer.write((json.dumps(out, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    else:
        lines = ["%s:%d  %s  %s  %s" % (a, b, d, c, e) for a, b, c, d, e in findings]
        lines.append("Checked %d file%s: %d error%s, %d warning%s." % (
            n, "" if n == 1 else "s", errors, "" if errors == 1 else "s",
            warnings, "" if warnings == 1 else "s"))
        sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    if errors or (opts["strict"] and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
