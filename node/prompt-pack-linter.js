#!/usr/bin/env node
"use strict";
// AMIIC Prompt Pack Linter (Node version). No dependencies. Node 18 or newer.
const fs = require("fs");
const path = require("path");

const VERSION = "1.0.0";
const WS = /[ \t\r\n\f\v]+/g;
const SQ = /\[([^\[\]\n]*)\]/g;
const CU = /\{\{([^{}\n]*)\}\}/g;
const TODO = /\bTODO\b|\bFIXME\b|\bXXX\b|\b[Ll]orem ipsum\b/;
const MIN_LEN = 20;
const MAX_LEN = 20000;

const stripWs = (s) => s.replace(/^[ \t\r\n\f\v]+|[ \t\r\n\f\v]+$/g, "");
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0); // UTF-16 code unit order
const cpLen = (s) => Array.from(s).length;

function usage() {
  return (
    "Usage: prompt-pack-linter.js PATH [--json] [--strict] [--ext md,txt] [--ignore NAME]...\n" +
    "  PATH      a folder of prompt files, or one file\n" +
    "  --json    print the report as JSON\n" +
    "  --strict  exit 1 on warnings too\n" +
    "  --ext     file extensions to check (default md,txt)\n" +
    "  --ignore  file name to skip, repeatable (default: README.md, README.txt)\n"
  );
}

function parseArgs(argv) {
  const o = { path: null, json: false, strict: false, ext: ["md", "txt"], ignore: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--json") o.json = true;
    else if (a === "--strict") o.strict = true;
    else if (a === "--ext" || a === "--ignore") {
      i++;
      if (i >= argv.length) return null;
      if (a === "--ext")
        o.ext = argv[i].split(",").map((e) => e.trim().replace(/^\.+/, "").toLowerCase()).filter((e) => e.trim());
      else o.ignore.push(argv[i].toLowerCase());
    } else if (a.startsWith("-") || o.path !== null) return null;
    else o.path = a;
  }
  if (o.path === null || o.ext.length === 0) return null;
  if (o.ignore.length === 0) o.ignore = ["readme.md", "readme.txt"];
  return o;
}

function collect(p, exts, ignore) {
  const st = fs.statSync(p);
  if (st.isFile()) return [[path.basename(p), p]];
  const out = [];
  const walk = (dir, relDir) => {
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, ent.name);
      const rel = relDir ? relDir + "/" + ent.name : ent.name;
      if (ent.isSymbolicLink()) continue;
      if (ent.isDirectory()) {
        if (!ent.name.startsWith(".")) walk(full, rel);
      } else if (ent.isFile()) {
        if (ent.name.startsWith(".")) continue;
        if (ignore.has(ent.name.toLowerCase())) continue;
        const dot = ent.name.lastIndexOf(".");
        const ext = dot >= 0 ? ent.name.slice(dot + 1).toLowerCase() : "";
        if (!exts.has(ext)) continue;
        out.push([rel, full]);
      }
    }
  };
  walk(p, "");
  out.sort((a, b) => cmp(a[0], b[0]));
  return out;
}

function lintText(text) {
  const f = [];
  let lines = text.split("\n").map((l) => (l.endsWith("\r") ? l.slice(0, -1) : l));
  if (!text.replace(WS, "")) return [[1, "empty-file", "error", "The file is empty."]];
  const live = [];
  let inFence = false;
  let fenceLine = 0;
  lines.forEach((l, idx) => {
    const n = idx + 1;
    if (l.replace(/^ +/, "").startsWith("```")) {
      if (inFence) inFence = false;
      else {
        inFence = true;
        fenceLine = n;
      }
      return;
    }
    if (!inFence) live.push([n, l]);
  });
  if (inFence) f.push([fenceLine, "unclosed-code-fence", "error", "A code fence is opened but never closed."]);
  if (cpLen(stripWs(text)) < MIN_LEN) f.push([1, "too-short", "warning", `Under ${MIN_LEN} characters. Is it a real prompt?`]);
  if (cpLen(text) > MAX_LEN) f.push([1, "too-long", "warning", `Over ${MAX_LEN} characters.`]);
  // square brackets
  let depth = 0, firstOpen = 0, bad = 0;
  for (const [n, l] of live) {
    for (const ch of l) {
      if (ch === "[") {
        if (depth === 0) firstOpen = n;
        depth++;
      } else if (ch === "]") {
        if (depth === 0) bad = bad || n;
        else depth--;
      }
    }
  }
  if (bad) f.push([bad, "unclosed-placeholder", "error", "A closing ] has no opening [."]);
  if (depth > 0) f.push([firstOpen, "unclosed-placeholder", "error", "A [ is never closed."]);
  // curly
  let opens = 0, closes = 0;
  firstOpen = 0;
  bad = 0;
  for (const [n, l] of live) {
    for (const m of l.matchAll(/\{\{|\}\}/g)) {
      if (m[0] === "{{") {
        if (opens === closes && !firstOpen) firstOpen = n;
        opens++;
      } else {
        closes++;
        if (closes > opens && !bad) bad = n;
      }
    }
  }
  if (bad) f.push([bad, "unclosed-placeholder", "error", "A closing }} has no opening {{."]);
  if (opens > closes) f.push([firstOpen, "unclosed-placeholder", "error", "A {{ is never closed."]);
  // empty
  for (const [n, l] of live) {
    for (const m of l.matchAll(SQ)) {
      if (m[1] === "") {
        f.push([n, "empty-placeholder", "error", "An empty [] placeholder."]);
        break;
      }
    }
    for (const m of l.matchAll(CU)) {
      if (!stripWs(m[1])) {
        f.push([n, "empty-placeholder", "error", "An empty {{}} placeholder."]);
        break;
      }
    }
  }
  // names
  const names = [];
  for (const [n, l] of live) {
    for (const m of l.matchAll(SQ)) {
      const inner = stripWs(m[1]);
      const after = l.slice(m.index + m[0].length, m.index + m[0].length + 1);
      if (!inner || after === "(" || inner === "x" || inner === "X") continue;
      names.push([n, "square", inner]);
    }
    for (const m of l.matchAll(CU)) {
      const inner = stripWs(m[1]);
      if (inner) names.push([n, "curly", inner]);
    }
  }
  const styles = new Set(names.map((x) => x[1]));
  if (styles.size > 1) {
    const line = Math.min(...names.filter((x) => x[1] === "curly").map((x) => x[0]));
    f.push([line, "mixed-placeholder-style", "warning", "Uses both [name] and {{name}} placeholders."]);
  }
  const groups = new Map();
  for (const [n, , nm] of names) {
    const k = nm.toLowerCase();
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push([n, nm]);
  }
  for (const key of [...groups.keys()].sort(cmp)) {
    const spell = [...new Set(groups.get(key).map((x) => x[1]))].sort(cmp);
    if (spell.length > 1) {
      const line = Math.min(...groups.get(key).map((x) => x[0]));
      f.push([line, "placeholder-case-mismatch", "warning", "Same placeholder spelled differently: " + spell.join(", ") + "."]);
    }
  }
  for (const [n, l] of live) {
    if (TODO.test(l)) {
      f.push([n, "todo-marker", "warning", "Contains a TODO, FIXME, XXX or lorem ipsum marker."]);
      break;
    }
  }
  return f;
}

function run(opts) {
  const files = collect(opts.path, new Set(opts.ext), new Set(opts.ignore));
  const findings = [];
  const seenContent = new Map();
  const seenStem = new Map();
  const dec = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
  for (const [rel, full] of files) {
    const raw = fs.readFileSync(full);
    let text;
    try {
      text = dec.decode(raw);
    } catch (e) {
      findings.push([rel, 1, "not-utf8", "error", "The file is not valid UTF-8."]);
      continue;
    }
    if (text.startsWith("\ufeff")) text = text.slice(1);
    for (const [line, rule, sev, msg] of lintText(text)) findings.push([rel, line, rule, sev, msg]);
    const norm = stripWs(text.replace(WS, " ")).toLowerCase();
    if (norm) {
      if (seenContent.has(norm)) findings.push([rel, 1, "duplicate-content", "error", "Same content as " + seenContent.get(norm) + "."]);
      else seenContent.set(norm, rel);
    }
    const slash = rel.lastIndexOf("/");
    const d = slash >= 0 ? rel.slice(0, slash) : "";
    const base = slash >= 0 ? rel.slice(slash + 1) : rel;
    const dot = base.lastIndexOf(".");
    const stem = ((d ? d + "/" : "") + (dot >= 0 ? base.slice(0, dot) : base)).toLowerCase();
    if (seenStem.has(stem)) findings.push([rel, 1, "duplicate-name", "warning", "Same name as " + seenStem.get(stem) + " apart from case or extension."]);
    else seenStem.set(stem, rel);
  }
  const so = { error: 0, warning: 1 };
  findings.sort((x, y) => cmp(x[0], y[0]) || x[1] - y[1] || so[x[3]] - so[y[3]] || cmp(x[2], y[2]));
  return [files.length, findings];
}

function main(argv) {
  const opts = parseArgs(argv);
  if (!opts) {
    process.stderr.write(usage());
    return 2;
  }
  if (!fs.existsSync(opts.path)) {
    process.stderr.write(`Path not found: ${opts.path}\n`);
    return 2;
  }
  const [n, findings] = run(opts);
  const errors = findings.filter((x) => x[3] === "error").length;
  const warnings = findings.length - errors;
  let out;
  if (opts.json) {
    out =
      JSON.stringify(
        {
          version: VERSION,
          files_checked: n,
          summary: { errors, warnings },
          findings: findings.map(([a, b, c, d, e]) => ({ file: a, line: b, rule: c, severity: d, message: e })),
        },
        null,
        2
      ) + "\n";
  } else {
    const lines = findings.map(([a, b, c, d, e]) => `${a}:${b}  ${d}  ${c}  ${e}`);
    lines.push(`Checked ${n} file${n === 1 ? "" : "s"}: ${errors} error${errors === 1 ? "" : "s"}, ${warnings} warning${warnings === 1 ? "" : "s"}.`);
    out = lines.join("\n") + "\n";
  }
  fs.writeSync(1, out);
  return errors || (opts.strict && warnings) ? 1 : 0;
}

process.exitCode = main(process.argv.slice(2));
