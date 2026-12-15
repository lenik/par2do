#!/usr/bin/env python3
# Copyright (C) 2026 Lenik <par2do@bodz.net>
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import getopt
import gettext
import locale
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TextIO

from parlang import NestMode, convert

TEXT_DOMAIN = "par2do"


def init_i18n(argv0: str) -> gettext.NullTranslations:
    locale.setlocale(locale.LC_ALL, "")

    localedir = os.environ.get("PAR2DO_LOCALEDIR")
    if not localedir and "/" in argv0:
        build_po = Path(argv0).resolve().parent / "po"
        if build_po.is_dir():
            localedir = str(build_po)

    trans = gettext.translation(TEXT_DOMAIN, localedir=localedir, fallback=True)
    trans.install()
    return trans


def program_version() -> str:
    env = os.environ.get("PAR2DO_VERSION")
    if env:
        return env.strip().lstrip("v")
    here = Path(__file__).resolve().parent
    for candidate in (here / "VERSION", here.parent / "VERSION"):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8").splitlines()[0].strip().lstrip("v")
    return "dev"


def usage(out: TextIO) -> None:
    out.write(
        _(
            "Usage: par2do [OPTION]... [FILE]...\n"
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
    out.write("  -p, --print        ")
    out.write(
        _("print via xprinter or aclas (no Markdown on stdout)\n")
    )
    out.write("  -P, --print-preview ")
    out.write(
        _(
            "open a PDF preview via xprinter/aclas `print --preview` (no paper)\n"
        )
    )
    out.write("  -g, --generic      ")
    out.write(
        _("with -p/--print, also allow a CUPS queue via lp(1)\n")
    )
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
    out.write(_("Report bugs to: <{email}>\n").format(email="par2do@bodz.net"))


def version(out: TextIO) -> None:
    out.write(f"par2do {program_version()}\n")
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


def _run_quiet(cmd: list[str]) -> int:
    """Run *cmd*; return exit status (non-zero on OSError)."""
    try:
        return subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
    except OSError:
        return 1


def _label_tool_available(tool: str) -> str | None:
    """Return the tool path if ``list`` finds a device the tool can drive.

    ``TOOL list`` reports any ``/dev/usb/lp*`` node (unfiltered). Confirm with
    ``TOOL status -q``, which succeeds only when a model plugin matches.
    """
    path = shutil.which(tool)
    if not path:
        return None
    if _run_quiet([path, "list"]) != 0:
        return None
    if _run_quiet([path, "status", "-q"]) != 0:
        return None
    return path


def _cups_queues() -> list[str]:
    """Enabled, accepting CUPS queue names (idle or processing)."""
    lpstat = shutil.which("lpstat")
    if not lpstat:
        return []
    try:
        proc = subprocess.run(
            [lpstat, "-p"],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return []
    if proc.returncode != 0:
        return []
    queues: list[str] = []
    for line in proc.stdout.splitlines():
        # "printer NAME is idle.  enabled since ..."
        # "printer NAME disabled since ..."
        parts = line.split()
        if len(parts) < 4 or parts[0] != "printer":
            continue
        name = parts[1]
        if " disabled " in f" {line} ":
            continue
        if " is idle." in line or " is printing." in line or " is processing." in line:
            queues.append(name)
        elif "enabled" in line and "disabled" not in line:
            queues.append(name)
    return queues


def _select_print_backend(
    *,
    preview: bool = False,
    generic: bool = False,
) -> tuple[str, str, list[str]] | None:
    """Pick the first available backend: xprinter, then aclas.

    When *generic* is true and *preview* is false, fall back to an enabled
    CUPS queue via ``lp``. ``-P``/``--print-preview`` never uses CUPS.

    Returns ``(kind, label, base_cmd)`` where *base_cmd* is ready for options
    and the markdown path to be appended.
    """
    for tool in ("xprinter", "aclas"):
        path = _label_tool_available(tool)
        if path:
            return tool, tool, [path, "print"]
    if preview or not generic:
        return None
    lp = shutil.which("lp")
    queues = _cups_queues()
    if lp and queues:
        return "cups", queues[0], [lp, "-d", queues[0]]
    return None


def _print_markdown(
    program: str,
    markdown: str,
    verbose: int,
    *,
    preview: bool = False,
    generic: bool = False,
) -> int:
    """Send markdown to the first available printer backend."""
    backend = _select_print_backend(preview=preview, generic=generic)
    if backend is None:
        if preview:
            return _error(
                program,
                _(
                    "no label printer for --print-preview; connect xprinter or aclas "
                    "(CUPS cannot open a preview window)"
                ),
            )
        if generic:
            return _error(
                program,
                _(
                    "no printer available; connect xprinter or aclas, "
                    "or configure a CUPS queue"
                ),
            )
        return _error(
            program,
            _(
                "no label printer available; connect xprinter or aclas "
                "(use -g/--generic to allow CUPS)"
            ),
        )
    kind, label, base_cmd = backend

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".md",
            prefix="par2do-",
            delete=False,
        ) as tmp:
            tmp.write(markdown)
            tmp_path = tmp.name

        if kind in ("xprinter", "aclas"):
            cmd = list(base_cmd)
            if preview:
                # Opens the desktop PDF viewer via xdg-open (no paper).
                cmd.append("--preview")
            cmd.extend(["--scale", "fit", tmp_path])
            # Inherit stdout/stderr so preview: path / viewer errors are visible,
            # and so the child can launch a GUI viewer normally.
            run_kw: dict = {}
        else:
            cmd = list(base_cmd)
            cmd.append(tmp_path)
            # Capture only to surface CUPS errors in our message.
            run_kw = {"capture_output": True, "text": True}

        if verbose > 0:
            print(f"{program}: {' '.join(cmd)}", file=sys.stderr)
        proc = subprocess.run(cmd, check=False, **run_kw)
        if proc.returncode != 0:
            detail = ""
            if run_kw.get("capture_output"):
                detail = (proc.stderr or proc.stdout or "").strip()
            msg = _("print via {backend} failed with exit status {status}").format(
                backend=label,
                status=proc.returncode,
            )
            if detail:
                msg = f"{msg}: {detail}"
            return _error(program, msg)
    except OSError as e:
        return _error(program, str(e))
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return 0


def main(argv: list[str]) -> int:
    init_i18n(argv[0])
    program = os.path.basename(argv[0]) or "par2do"

    try:
        opts, files = getopt.gnu_getopt(
            argv[1:],
            "t:o:pPgxvqh",
            [
                "toc-offset=",
                "nested",
                "indented",
                "output=",
                "print",
                "print-preview",
                "generic",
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
    do_print = False
    print_preview = False
    generic = False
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
        elif opt in ("-p", "--print"):
            do_print = True
        elif opt in ("-P", "--print-preview"):
            do_print = True
            print_preview = True
        elif opt in ("-g", "--generic"):
            generic = True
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

    if do_print:
        # -p prints via xprinter; do not emit Markdown on stdout.
        if out_path is not None and out_path != "-":
            try:
                with open(out_path, "w", encoding="utf-8") as fh:
                    fh.write(result)
            except OSError as e:
                return _error(program, str(e))
        return _print_markdown(
            program, result, verbose, preview=print_preview, generic=generic
        )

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
