# AMIIC Prompt Pack Linter

![License: MIT](https://img.shields.io/badge/license-MIT-blue) ![Python](https://img.shields.io/badge/Python-3-3776ab) ![Node](https://img.shields.io/badge/Node-5fa04e)

A free command-line tool by AMIIC AI. It checks a folder of AI prompts (`.md` and `.txt` files, one prompt per file) for mistakes before you sell or share the pack: broken placeholders, empty files, duplicates and leftover notes.

The same tool is written twice, in **Python** and in **Node.js**. Both use no packages (Python needs only the standard library) and print the same report, byte for byte. Use whichever you have.

**Try it in your browser: https://amiic-prompt-pack-linter.pages.dev/**

## Use it

```bash
python3 python/prompt_pack_linter.py my-pack/
node node/prompt-pack-linter.js my-pack/
```

Example (`examples/my-pack`):

```
poem.md:1  warning  mixed-placeholder-style  Uses both [name] and {{name}} placeholders.
translate.md:1  error  unclosed-placeholder  A [ is never closed.
Checked 4 files: 1 error, 1 warning.
```

| Option | What it does |
|---|---|
| `--json` | Print the report as JSON (for scripts and CI) |
| `--strict` | Exit with code 1 on warnings too |
| `--ext md,txt` | File types to check (default `md,txt`) |
| `--ignore NAME` | Skip a file name, repeatable (default skips `README.md` and `README.txt`) |

Exit codes: `0` no errors, `1` errors found (or warnings with `--strict`), `2` bad usage or path not found.

## What it checks

| Rule | Level | Meaning |
|---|---|---|
| `empty-file` | error | The file has no text |
| `not-utf8` | error | The file is not valid UTF-8 text |
| `unclosed-placeholder` | error | A `[`, `]`, `{{` or `}}` has no partner |
| `empty-placeholder` | error | `[]` or `{{ }}` with nothing inside |
| `unclosed-code-fence` | error | A ``` fence is opened and never closed |
| `duplicate-content` | error | Two files have the same text (ignoring case and spacing) |
| `mixed-placeholder-style` | warning | A file uses both `[name]` and `{{name}}` |
| `placeholder-case-mismatch` | warning | `[Topic]` and `[topic]` in the same file |
| `todo-marker` | warning | `TODO`, `FIXME`, `XXX` or lorem ipsum is left in |
| `too-short` | warning | Under 20 characters |
| `too-long` | warning | Over 20,000 characters |
| `duplicate-name` | warning | Same file name apart from case or extension |

Rules that skip on purpose: text inside code fences is ignored for placeholder checks, `[text](link)` and `[ ]` / `[x]` checkboxes are not placeholders, hidden files and folders are skipped, and symbolic links are not followed.

## Browser version

Prefer not to install anything? Open **https://amiic-prompt-pack-linter.pages.dev/**. It is one page (`web/index.html`) that you can also open from your own disk. It uses the same rules as the command-line tool, copied from the Node version. Your files stay on your device and nothing is uploaded.

How it differs from the command line:

- You add a folder, files, a dropped folder or pasted text by hand. There is no folder scan on disk.
- Up to 2,000 files and 50 MB per run.
- Checked against the Node version: a 200-pack random test printed identical JSON, and the downloaded report matches the command-line output.
- Tested in Chromium and Firefox at 8 screen sizes. Not tested: real phones, Safari, Windows. Folder picking is not supported by many mobile browsers.
- In Chromium on two small emulated phone sizes (360x640 and 375x667), my automated folder-pick step timed out. The cause is not known. File picks and drag-drop work.

## Limits

- It checks the shape of a prompt, not whether the prompt is good.
- One file is one prompt. A file that holds many prompts is checked as one.
- Case folding for duplicates uses each language's own lowercase function. Unusual letters (for example Turkish dotted I) could differ between the Python and Node versions.

## Tested on

Python 3.10 and Node 22 on Linux. Not tested: older Python or Node versions, Windows and Mac.

## Tests

```bash
python3 tests/run_tests.py
```

Needs `python3` and `node`. The tests cover every rule with line numbers, exit codes, options, fixtures with saved expected output, and a random test that builds 300 packs (with BOMs, CRLF line endings, emoji, bad bytes and nested folders) and checks that the Python and Node versions print identical text and JSON.

## Privacy

Runs on your computer. Nothing is uploaded.

MIT licence. Made by AMIIC AI.
