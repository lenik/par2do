#!/usr/bin/python3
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
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TextIO

from parlang import NestMode, convert

TEXT_DOMAIN = "par2do"

# Document body face forwarded to label tools / labelutils.DocFonts.body.
BodyFace = Literal["sans", "serif", "mono"]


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


def _read_version_file(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not text:
        return None
    return text.splitlines()[0].strip().lstrip("v")


def program_version() -> str:
    """Resolve version without reading unrelated ``bindir/VERSION`` files.

    ``/usr/bin/VERSION`` belongs to other packages (e.g. bind9-stats); never
    treat a sibling of the installed binary as ours.
    """
    env = os.environ.get("PAR2DO_VERSION")
    if env:
        return env.strip().lstrip("v")

    here = Path(__file__).resolve().parent
    # Dev layouts: src/par2do.py or build/par2do → repo-root VERSION.
    if here.name in ("src", "build"):
        ver = _read_version_file(here.parent / "VERSION")
        if ver:
            return ver

    # Packaged: $prefix/bin/par2do → $prefix/share/par2do/VERSION.
    if here.name == "bin":
        ver = _read_version_file(here.parent / "share" / "par2do" / "VERSION")
        if ver:
            return ver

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
    out.write(
        _("write Markdown to FILE; with -P write the preview PDF to FILE\n")
    )
    out.write("  -p, --print        ")
    out.write(
        _("print via xprinter/aclas, or -g CUPS after labelutils render\n")
    )
    out.write("  -P, --print-preview ")
    out.write(
        _(
            "PDF preview via label tool `--preview`, else labelutils + viewer\n"
        )
    )
    out.write("  -g, --generic      ")
    out.write(
        _("with -p, allow CUPS: render PDF via labelutils then lp(1)\n")
    )
    out.write("      --sans         ")
    out.write(_("document body uses the sans stack (default)\n"))
    out.write("  -T, --serif        ")
    out.write(_("document body uses the serif stack\n"))
    out.write("  -M, --monospace    ")
    out.write(_("document body uses the monospace stack\n"))
    out.write("  -m, --margin SPEC  ")
    out.write(
        _("CSS margin shorthand T[,R[,B[,L]]] (default unit mm)\n")
    )
    out.write("      --font-size SIZE")
    out.write(_("body font-size (CSS length; default unit pt, default 11)\n"))
    out.write("      --font-weight W ")
    out.write(
        _("body font-weight (light|regular|bold|… or 100..900)\n")
    )
    out.write("  -x, --checked      ")
    out.write(_("emit checked todos (- [x]) instead of unchecked (- [ ])\n"))
    out.write("  -v, --verbose      ")
    out.write(_("repeat for more verbose loggings\n"))
    out.write("  -q, --quiet        ")
    out.write(_("show less logging messages\n"))
    out.write("  -h, --help         ")
    out.write(_("display this help and exit\n"))
    out.write("  version, --version ")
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


@dataclass(frozen=True)
class PrintStyle:
    """Render knobs passed down to label tools / labelutils."""

    body: BodyFace = "sans"
    # Raw CLI strings; parsed when building DocFonts / forwarding flags.
    font_size: str | None = None
    font_weight: str | None = None
    # CSS margin shorthand T[,R[,B[,L]]] (default unit mm); label tools parse.
    margin: str | None = None


def _select_label_backend() -> tuple[str, str, list[str]] | None:
    """First available label tool: xprinter, then aclas."""
    for tool in ("xprinter", "aclas"):
        path = _label_tool_available(tool)
        if path:
            return tool, tool, [path, "print"]
    return None


def _select_cups_queue() -> tuple[str, list[str]] | None:
    """Enabled CUPS queue as ``(name, lp -d name)``."""
    lp = shutil.which("lp")
    queues = _cups_queues()
    if lp and queues:
        return queues[0], [lp, "-d", queues[0]]
    return None


def _doc_fonts(style: PrintStyle):
    """Build labelutils.DocFonts for *style* (import lazily)."""
    from labelutils import (
        DEFAULT_DOC_BODY_FONT_PT,
        DocFonts,
        parse_font_weight,
        parse_length_pt,
    )

    size_pt = parse_length_pt(
        style.font_size,
        default_unit="pt",
        default=DEFAULT_DOC_BODY_FONT_PT,
    )
    assert size_pt is not None
    weight = parse_font_weight(style.font_weight)
    return DocFonts(body=style.body, size_pt=size_pt, weight=weight).clamp()


def _markdown_to_pdf(
    markdown: str,
    work: Path,
    style: PrintStyle,
) -> Path:
    """Render todo Markdown to PDF via labelutils (WeasyPrint)."""
    from labelutils import document_to_pdf

    md_path = work / "job.md"
    md_path.write_text(markdown, encoding="utf-8")
    return document_to_pdf(md_path, work / "pdf", fonts=_doc_fonts(style))


def _print_via_label(
    program: str,
    markdown: str,
    verbose: int,
    *,
    preview: bool,
    style: PrintStyle,
    kind: str,
    label: str,
    base_cmd: list[str],
) -> int:
    """Hand Markdown + render flags to xprinter/aclas (they call labelutils)."""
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

        cmd = list(base_cmd)
        if preview:
            cmd.append("--preview")
        # Do not force --scale: label tools default to none for documents
        # (fit for images). Forcing fit on .md was shrinking/odd rasters vs
        # plain `aclas print file.md`.
        # Only forward non-default face flags (older tools may lack --sans).
        if style.body == "serif":
            cmd.append("--serif")
        elif style.body == "mono":
            cmd.append("--monospace")
        if style.font_size:
            cmd.extend(["--font-size", style.font_size])
        if style.font_weight:
            cmd.extend(["--font-weight", style.font_weight])
        if style.margin:
            cmd.extend(["--margin", style.margin])
        cmd.append(tmp_path)
        if verbose > 0:
            print(f"{program}: {' '.join(cmd)}", file=sys.stderr)
        # Inherit stdio so --preview can launch a GUI viewer.
        proc = subprocess.run(cmd, check=False)
        if proc.returncode != 0:
            return _error(
                program,
                _("print via {backend} failed with exit status {status}").format(
                    backend=label,
                    status=proc.returncode,
                ),
            )
    except OSError as e:
        return _error(program, str(e))
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return 0


def _print_via_cups(
    program: str,
    markdown: str,
    verbose: int,
    *,
    style: PrintStyle,
    queue: str,
    lp_cmd: list[str],
) -> int:
    """Render with labelutils, then send the PDF to a CUPS queue via ``lp``."""
    try:
        with tempfile.TemporaryDirectory(prefix="par2do-cups-") as td:
            work = Path(td)
            try:
                pdf = _markdown_to_pdf(markdown, work, style)
            except ImportError as e:
                return _error(
                    program,
                    _(
                        "generic print needs python3-labelutils and weasyprint "
                        "({detail})"
                    ).format(detail=e),
                )
            except Exception as e:
                return _error(
                    program,
                    _("labelutils render failed: {detail}").format(detail=e),
                )
            cmd = list(lp_cmd) + [str(pdf)]
            if verbose > 0:
                print(f"{program}: {' '.join(cmd)}", file=sys.stderr)
            proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or "").strip()
                msg = _("print via {backend} failed with exit status {status}").format(
                    backend=queue,
                    status=proc.returncode,
                )
                if detail:
                    msg = f"{msg}: {detail}"
                return _error(program, msg)
    except OSError as e:
        return _error(program, str(e))
    return 0


def _preview_via_labelutils(
    program: str,
    markdown: str,
    verbose: int,
    *,
    style: PrintStyle,
    output: str | None = None,
) -> int:
    """Render PDF with labelutils.

    * ``output`` set → write that PDF path (no viewer).
    * else → temp PDF + desktop viewer.
    """
    open_viewer = output is None
    if open_viewer:
        try:
            from labelutils import open_preview_file
        except ImportError as e:
            return _error(
                program,
                _(
                    "print-preview needs xprinter/aclas, or python3-labelutils "
                    "({detail})"
                ).format(detail=e),
            )
    try:
        td = tempfile.mkdtemp(prefix="par2do-preview-")
        work = Path(td)
        try:
            pdf = _markdown_to_pdf(markdown, work, style)
        except ImportError as e:
            shutil.rmtree(td, ignore_errors=True)
            return _error(
                program,
                _(
                    "print-preview needs python3-labelutils and weasyprint "
                    "({detail})"
                ).format(detail=e),
            )
        except Exception as e:
            shutil.rmtree(td, ignore_errors=True)
            return _error(
                program,
                _("labelutils render failed: {detail}").format(detail=e),
            )

        if output is not None and output != "-":
            final = Path(output)
            if final.suffix.lower() != ".pdf":
                final = Path(str(final) + ".pdf")
            final.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(pdf), str(final))
            shutil.rmtree(td, ignore_errors=True)
            if verbose > 0:
                print(f"{program}: wrote {final}", file=sys.stderr)
            else:
                print(f"preview: {final}", file=sys.stderr)
            return 0

        # Temp PDF for the viewer; keep the file after cleaning work intermediates.
        fd, final_name = tempfile.mkstemp(prefix="par2do-preview-", suffix=".pdf")
        os.close(fd)
        final = Path(final_name)
        shutil.move(str(pdf), str(final))
        shutil.rmtree(td, ignore_errors=True)
        if verbose > 0:
            print(f"{program}: preview {final}", file=sys.stderr)
        else:
            print(f"preview: {final}", file=sys.stderr)
        try:
            from labelutils import open_preview_file

            open_preview_file(final)
        except Exception as e:
            print(
                f"{program}: {_('could not open viewer ({detail})').format(detail=e)}",
                file=sys.stderr,
            )
    except OSError as e:
        return _error(program, str(e))
    return 0


def _print_markdown(
    program: str,
    markdown: str,
    verbose: int,
    *,
    preview: bool = False,
    generic: bool = False,
    style: PrintStyle | None = None,
    output: str | None = None,
) -> int:
    """Convert is done; pass Markdown + style to a print/preview backend.

    Label tools (xprinter/aclas) receive the ``.md`` and render via labelutils
    themselves. Generic CUPS uses labelutils here, then ``lp`` on the PDF.
    ``-P -o FILE`` always renders a PDF to *FILE* via labelutils (no viewer).
    Preview without ``-o`` prefers label-tool ``--preview``, else labelutils.
    """
    style = style or PrintStyle()

    # -P -o FILE: exact PDF path via labelutils (label tools use prefix_N.pdf).
    if preview and output is not None and output != "-":
        return _preview_via_labelutils(
            program, markdown, verbose, style=style, output=output
        )

    label = _select_label_backend()
    if label is not None:
        kind, name, base_cmd = label
        return _print_via_label(
            program,
            markdown,
            verbose,
            preview=preview,
            style=style,
            kind=kind,
            label=name,
            base_cmd=base_cmd,
        )

    if preview:
        return _preview_via_labelutils(
            program, markdown, verbose, style=style, output=None
        )

    if not generic:
        return _error(
            program,
            _(
                "no label printer available; connect xprinter or aclas "
                "(use -g/--generic to allow CUPS)"
            ),
        )

    cups = _select_cups_queue()
    if cups is None:
        return _error(
            program,
            _(
                "no printer available; connect xprinter or aclas, "
                "or configure a CUPS queue"
            ),
        )
    queue, lp_cmd = cups
    return _print_via_cups(
        program,
        markdown,
        verbose,
        style=style,
        queue=queue,
        lp_cmd=lp_cmd,
    )


def main(argv: list[str]) -> int:
    init_i18n(argv[0])
    program = os.path.basename(argv[0]) or "par2do"

    # Bare `version` (like xprinter/aclas), before getopt treats it as a FILE.
    if argv[1:] == ["version"]:
        version(sys.stdout)
        return 0

    try:
        opts, files = getopt.gnu_getopt(
            argv[1:],
            "t:o:pPgTMm:xvqh",
            [
                "toc-offset=",
                "nested",
                "indented",
                "output=",
                "print",
                "print-preview",
                "generic",
                "sans",
                "serif",
                "monospace",
                "margin=",
                "font-size=",
                "font-weight=",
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
    body_face: BodyFace | None = None
    font_size: str | None = None
    font_weight: str | None = None
    margin: str | None = None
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
        elif opt == "--sans":
            if body_face is not None and body_face != "sans":
                return _error(
                    program,
                    _("cannot combine --sans, -T/--serif, and -M/--monospace"),
                )
            body_face = "sans"
        elif opt in ("-T", "--serif"):
            if body_face is not None and body_face != "serif":
                return _error(
                    program,
                    _("cannot combine --sans, -T/--serif, and -M/--monospace"),
                )
            body_face = "serif"
        elif opt in ("-M", "--monospace"):
            if body_face is not None and body_face != "mono":
                return _error(
                    program,
                    _("cannot combine --sans, -T/--serif, and -M/--monospace"),
                )
            body_face = "mono"
        elif opt in ("-m", "--margin"):
            margin = arg
        elif opt == "--font-size":
            font_size = arg
        elif opt == "--font-weight":
            font_weight = arg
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
        # Print/preview: no Markdown on stdout.
        # -P -o FILE → PDF at FILE (handled inside _print_markdown).
        # -p -o FILE → keep a Markdown copy alongside printing.
        if (
            not print_preview
            and out_path is not None
            and out_path != "-"
        ):
            try:
                with open(out_path, "w", encoding="utf-8") as fh:
                    fh.write(result)
            except OSError as e:
                return _error(program, str(e))
        style = PrintStyle(
            body=body_face or "sans",
            font_size=font_size,
            font_weight=font_weight,
            margin=margin,
        )
        if style.font_size is not None or style.font_weight is not None:
            # Validate early (same parsers labelutils uses).
            try:
                _doc_fonts(style)
            except (ImportError, ValueError) as e:
                return _error(program, str(e))
        return _print_markdown(
            program,
            result,
            verbose,
            preview=print_preview,
            generic=generic,
            style=style,
            output=out_path,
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
