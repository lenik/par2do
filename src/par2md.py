#!/usr/bin/env python3
# Copyright (C) 2026 Lenik <par2md@bodz.net>
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import getopt
import os
import sys
from typing import TextIO

from commons import init_i18n, program_version
from parlang import NestMode, convert


def usage(out: TextIO) -> None:
    out.write(
        _(
            "Usage: par2md [OPTION]... [FILE]...\n"
            "Convert simple parlang (packup) outlines to Markdown todo lists.\n"
            "With no FILE, or when FILE is -, read standard input.\n"
        )
    )
    out.write("\n")
    out.write("  -t, --toc-offset N ")
    out.write(_("heading level for the title (default: 1); sections use N+1\n"))
    out.write("      --nested       ")
    out.write(_("parse nested style (parents separated by 3+ newlines)\n"))
    out.write("      --indented     ")
    out.write(_("parse indented style (children indented under parents)\n"))
    out.write("  -o, --output FILE  ")
    out.write(_("write Markdown to FILE instead of standard output\n"))
    out.write("  -x, --checked      ")
    out.write(_("emit checked todos (- [x]) instead of unchecked (- [ ])\n"))
    out.write("  -v, --verbose      ")
    out.write(_("repeat for more verbose loggings\n"))
    out.write("  -q, --quiet        ")
    out.write(_("show less logging messages\n"))
    out.write("  -h, --help         ")
    out.write(_("display this help and exit\n"))
    out.write("      --version      ")
    out.write(_("output version information and exit\n"))
    out.write("\n")
    out.write(
        _(
            "By default the nesting style is auto-detected: indented input uses\n"
            "indentation; otherwise nested blank-line grouping is used.\n"
        )
    )
    out.write(_("Report bugs to: <{email}>\n").format(email="par2md@bodz.net"))


def version(out: TextIO) -> None:
    out.write(f"par2md {program_version()}\n")
    out.write(_("Copyright (C) {year} {author}\n").format(year=2026, author="Lenik"))
    out.write(_("License AGPL-3.0-or-later: <https://www.gnu.org/licenses/agpl-3.0.html>\n"))
    out.write(_("This is free software: you are free to change and redistribute it.\n"))
    out.write(_("This project opposes AI exploitation and AI hegemony.\n"))
    out.write(
        _(
            "This project rejects mindless MIT-style licensing and politically naive "
            "BSD-style licensing.\n"
        )
    )
    out.write(_("There is NO WARRANTY, to the extent permitted by law.\n"))


def _error(program: str, message: str) -> int:
    print(f"{program}: {message}", file=sys.stderr)
    return 1


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def main(argv: list[str]) -> int:
    init_i18n(argv[0])
    program = os.path.basename(argv[0]) or "par2md"

    try:
        opts, files = getopt.gnu_getopt(
            argv[1:],
            "t:o:xvqh",
            [
                "toc-offset=",
                "nested",
                "indented",
                "output=",
                "checked",
                "verbose",
                "quiet",
                "help",
                "version",
            ],
        )
    except getopt.GetoptError as e:
        return _error(program, str(e))

    toc_offset = 1
    mode = NestMode.AUTO
    out_path: str | None = None
    checked = False
    verbose = 0

    for opt, arg in opts:
        if opt in ("-h", "--help"):
            usage(sys.stdout)
            return 0
        if opt == "--version":
            version(sys.stdout)
            return 0
        if opt in ("-v", "--verbose"):
            verbose += 1
        elif opt in ("-q", "--quiet"):
            verbose = -1
        elif opt in ("-t", "--toc-offset"):
            try:
                toc_offset = int(arg)
            except ValueError:
                return _error(program, _("invalid toc-offset: {value}").format(value=arg))
            if toc_offset < 1:
                return _error(program, _("toc-offset must be >= 1"))
        elif opt == "--nested":
            if mode is not NestMode.AUTO:
                return _error(program, _("cannot combine --nested and --indented"))
            mode = NestMode.NESTED
        elif opt == "--indented":
            if mode is not NestMode.AUTO:
                return _error(program, _("cannot combine --nested and --indented"))
            mode = NestMode.INDENTED
        elif opt in ("-o", "--output"):
            out_path = arg
        elif opt in ("-x", "--checked"):
            checked = True

    if not files:
        files = ["-"]

    chunks: list[str] = []
    for path in files:
        label = "standard input" if path == "-" else path
        if verbose > 0:
            print(f"{program}: converting {label}", file=sys.stderr)
        try:
            text = _read_input(path)
        except OSError as e:
            return _error(program, str(e))
        try:
            chunks.append(
                convert(text, mode=mode, toc_offset=toc_offset, checked=checked)
            )
        except ValueError as e:
            return _error(program, str(e))

    result = "\n".join(chunk.rstrip("\n") for chunk in chunks if chunk)
    if result:
        result += "\n"

    if out_path is None or out_path == "-":
        sys.stdout.write(result)
    else:
        try:
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write(result)
        except OSError as e:
            return _error(program, str(e))

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
