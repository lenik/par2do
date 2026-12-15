# par2do

Convert simple **parlang** (aka **packup**) outlines to Markdown todo lists.

## Usage

```bash
par2do [OPTION]... [FILE]...
```

- No `FILE`, or `FILE` is `-`: read stdin.
- Default output: stdout (`-o FILE` to write a file).

### Nesting styles

**Indented** (auto-detected when lines are indented):

```text
Title

Frontend Team (@frontend-team)
    - Component library update
    - Responsive design fixes

QA Team (@qa-team)
    1. Test plan creation
    1. Automated test updates
```

**Nested** (parents separated by two blank lines):

```text
Title


Frontend Team (@frontend-team)

Component library update
Responsive design fixes
```

Force a style with `--indented` or `--nested`.

### Conversion rules

- First childless paragraph → title heading
- Parent with children → section heading + checkbox todos
- `-t` / `--toc-offset N` (default `1`): title is `hN`, sections are `hN+1`
- Numbered items like repeated `1.` are renumbered inside each section

Example result:

```markdown
# Title

## Frontend Team (@frontend-team)
- [ ] Component library update
- [ ] Responsive design fixes

## QA Team (@qa-team)
- [ ] 1. Test plan creation
- [ ] 2. Automated test updates
```

### Options

| Option | Meaning |
| --- | --- |
| `-t`, `--toc-offset N` | Title heading level (default 1) |
| `--nested` / `--indented` | Force nesting style |
| `-o`, `--output FILE` | Write to FILE |
| `-p`, `--print` | Print via xprinter/aclas (pass-through), or `-g` CUPS after labelutils PDF |
| `-P`, `--print-preview` | PDF preview; with `-o FILE` write that PDF (else viewer) |
| `-g`, `--generic` | With `-p`, render via labelutils then `lp` to CUPS |
| `--sans` / `-T`/`--serif` / `-M`/`--monospace` | Body face (forwarded to labelutils / label tools) |
| `-m`/`--margin` | CSS margin shorthand (forwarded to label tools) |
| `--font-size` _SIZE_ | Body size (CSS length; default unit pt) |
| `--font-weight` _WEIGHT_ | Body weight (`light`/`bold`/… or `100`..`900`) |
| `-x`, `--checked` | Emit `- [x]` instead of `- [ ]` |
| `-v` / `-q` | Verbose / quiet |
| `-h` / `--version` | Help / version |

## Repository layout

- `src/` — `par2do.py` CLI, `parlang.py` parser/converter
- `tests/` — Python unit tests
- `debian/` — Debian packaging
- `po/` — gettext catalogs
- `man/` — AsciiDoc man page
- `meson.build` — build, install, tests

## Build and test

```bash
sudo apt install meson ninja-build python3 gettext asciidoctor
meson setup /build
ninja -C /build
meson test -C /build
```

## i18n (gettext)

Catalogs live under `po/`. Sync with:

```bash
ninja -C /build posync
```

Quick locale check:

```bash
LANGUAGE=zh_CN /build/par2do -h
```

## Install

```bash
meson install -C /build
# or debug symlinks:
ninja -C /build install-symlinks
```

## License

Copyright (C) 2026 Lenik <par2do@bodz.net>

Licensed under **AGPL-3.0-or-later**.
This project explicitly opposes AI exploitation and AI hegemony, and rejects
mindless MIT-style licensing and politically naive BSD-style licensing.
See `LICENSE` for the full text and supplemental project terms.
