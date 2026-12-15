from __future__ import annotations

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from par2do import main
from parlang import NestMode, convert, detect_mode, parse_parlang, to_markdown


INDENTED_SAMPLE = """\
Title

Frontend Team (@frontend-team)
    - Component library update
    - Responsive design fixes
    - Performance optimization

Backend Team (@backend-team)
    - API endpoint creation
    - Database schema updates
    - Security improvements

QA Team (@qa-team)
    1. Test plan creation
    1. Automated test updates
    1. User acceptance testing
"""

EXPECTED_INDENTED = """\
# Title

## Frontend Team (@frontend-team)
- [ ] Component library update
- [ ] Responsive design fixes
- [ ] Performance optimization

## Backend Team (@backend-team)
- [ ] API endpoint creation
- [ ] Database schema updates
- [ ] Security improvements

## QA Team (@qa-team)
- [ ] 1. Test plan creation
- [ ] 2. Automated test updates
- [ ] 3. User acceptance testing
"""

NESTED_SAMPLE = """\
Title


Frontend Team (@frontend-team)

Component library update
Responsive design fixes
Performance optimization


Backend Team (@backend-team)

API endpoint creation
Database schema updates
Security improvements
"""


class DetectModeTests(unittest.TestCase):
    def test_indented(self) -> None:
        self.assertEqual(detect_mode(INDENTED_SAMPLE), NestMode.INDENTED)

    def test_nested(self) -> None:
        self.assertEqual(detect_mode(NESTED_SAMPLE), NestMode.NESTED)


class ParseIndentedTests(unittest.TestCase):
    def test_user_example(self) -> None:
        sections = parse_parlang(INDENTED_SAMPLE, mode=NestMode.INDENTED)
        self.assertEqual(sections[0].text, "Title")
        self.assertEqual(sections[0].children, [])
        self.assertEqual(sections[1].text, "Frontend Team (@frontend-team)")
        self.assertEqual(
            sections[1].children,
            [
                "- Component library update",
                "- Responsive design fixes",
                "- Performance optimization",
            ],
        )
        self.assertEqual(len(sections[3].children), 3)


class ParseNestedTests(unittest.TestCase):
    def test_nested_groups(self) -> None:
        sections = parse_parlang(NESTED_SAMPLE, mode=NestMode.NESTED)
        self.assertEqual(sections[0].text, "Title")
        self.assertEqual(sections[0].children, [])
        self.assertEqual(sections[1].text, "Frontend Team (@frontend-team)")
        self.assertEqual(
            sections[1].children,
            [
                "Component library update",
                "Responsive design fixes",
                "Performance optimization",
            ],
        )
        self.assertEqual(sections[2].text, "Backend Team (@backend-team)")


class ConvertTests(unittest.TestCase):
    def test_indented_example(self) -> None:
        self.assertEqual(convert(INDENTED_SAMPLE), EXPECTED_INDENTED)

    def test_nested_example(self) -> None:
        md = convert(NESTED_SAMPLE, mode=NestMode.NESTED)
        self.assertIn("# Title\n", md)
        self.assertIn("## Frontend Team (@frontend-team)\n", md)
        self.assertIn("- [ ] Component library update\n", md)

    def test_toc_offset(self) -> None:
        md = convert(INDENTED_SAMPLE, toc_offset=2)
        self.assertTrue(md.startswith("## Title\n"))
        self.assertIn("### Frontend Team (@frontend-team)\n", md)

    def test_checked(self) -> None:
        md = convert(
            "Title\n\nTeam\n    task\n",
            checked=True,
        )
        self.assertIn("- [x] task\n", md)

    def test_plain_items_without_markers(self) -> None:
        md = convert(
            "Title\n\nTeam\n    bare item\n",
        )
        self.assertIn("- [ ] bare item\n", md)

    def test_no_title_all_sections(self) -> None:
        text = "Team A\n    a\n\nTeam B\n    b\n"
        md = convert(text)
        # First section has children, so it is not a title.
        self.assertTrue(md.startswith("## Team A\n"))
        self.assertIn("## Team B\n", md)


class CliTests(unittest.TestCase):
    def test_stdin_to_stdout(self) -> None:
        buf = io.StringIO()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.par"
            path.write_text(INDENTED_SAMPLE, encoding="utf-8")
            with redirect_stdout(buf):
                rc = main(["par2do", str(path)])
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue(), EXPECTED_INDENTED)

    def test_output_file(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            outp = Path(tmp) / "out.md"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            rc = main(["par2do", "-o", str(outp), str(inp)])
            self.assertEqual(rc, 0)
            self.assertEqual(
                outp.read_text(encoding="utf-8"),
                "# Hi\n\n## Sec\n- [ ] one\n",
            )

    def test_force_indented(self) -> None:
        # Nested-looking text forced as indented still parses line-wise.
        text = "A\n\nB\n"
        sections = parse_parlang(text, mode=NestMode.INDENTED)
        self.assertEqual([s.text for s in sections], ["A", "B"])
        md = to_markdown(sections)
        self.assertEqual(md, "# A\n\n## B\n")

    @staticmethod
    def _which_map(mapping: dict[str, str | None]):
        def _which(name: str, mode: int | None = None, path: str | None = None) -> str | None:
            return mapping.get(name)

        return _which

    @staticmethod
    def _run_by_argv(handlers):
        def _run(cmd, check=False, **kwargs):
            argv = list(cmd)
            for prefix, result in handlers:
                if argv[: len(prefix)] == list(prefix):
                    # MagicMock is callable; only invoke real callables.
                    if callable(result) and not isinstance(result, MagicMock):
                        return result(argv, **kwargs)
                    return result
            # Default: success for unexpected probes
            return MagicMock(returncode=0, stdout="", stderr="")

        return _run

    def test_print_prefers_xprinter(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            buf = io.StringIO()
            ok = MagicMock(returncode=0, stdout="", stderr="")
            handlers = [
                (["/usr/bin/xprinter", "list"], ok),
                (["/usr/bin/xprinter", "status", "-q"], ok),
                (["/usr/bin/xprinter", "print"], ok),
            ]
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map(
                        {
                            "xprinter": "/usr/bin/xprinter",
                            "aclas": "/usr/bin/aclas",
                            "lp": "/usr/bin/lp",
                            "lpstat": "/usr/bin/lpstat",
                            "cancel": "/usr/bin/cancel",
                        }
                    ),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                redirect_stdout(buf),
            ):
                rc = main(["par2do", "-p", str(inp)])
            self.assertEqual(rc, 0)
            self.assertEqual(buf.getvalue(), "")
            print_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/xprinter", "print"]
            ]
            self.assertEqual(len(print_calls), 1)
            args = print_calls[0]
            self.assertEqual(args[2:4], ["--scale", "fit"])
            self.assertNotIn("--sans", args)
            self.assertTrue(args[4].endswith(".md"))


    def test_print_forwards_font_size_and_weight(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            ok = MagicMock(returncode=0, stdout="", stderr="")
            handlers = [
                (["/usr/bin/xprinter", "list"], ok),
                (["/usr/bin/xprinter", "status", "-q"], ok),
                (["/usr/bin/xprinter", "print"], ok),
            ]
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map({"xprinter": "/usr/bin/xprinter"}),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                redirect_stdout(io.StringIO()),
            ):
                rc = main(
                    [
                        "par2do",
                        "-p",
                        "--font-size",
                        "14pt",
                        "--font-weight",
                        "light",
                        str(inp),
                    ]
                )
            self.assertEqual(rc, 0)
            print_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/xprinter", "print"]
            ]
            self.assertEqual(len(print_calls), 1)
            args = print_calls[0]
            self.assertIn("--font-size", args)
            self.assertEqual(args[args.index("--font-size") + 1], "14pt")
            self.assertIn("--font-weight", args)
            self.assertEqual(args[args.index("--font-weight") + 1], "light")

    def test_print_forwards_serif_face(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            ok = MagicMock(returncode=0, stdout="", stderr="")
            handlers = [
                (["/usr/bin/xprinter", "list"], ok),
                (["/usr/bin/xprinter", "status", "-q"], ok),
                (["/usr/bin/xprinter", "print"], ok),
            ]
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map({"xprinter": "/usr/bin/xprinter"}),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                redirect_stdout(io.StringIO()),
            ):
                rc = main(["par2do", "-p", "-T", str(inp)])
            self.assertEqual(rc, 0)
            print_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/xprinter", "print"]
            ]
            self.assertEqual(
                print_calls[0][2:5],
                ["--scale", "fit", "--serif"],
            )

    def test_print_falls_back_to_aclas(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            buf = io.StringIO()
            ok = MagicMock(returncode=0, stdout="", stderr="")
            missing = MagicMock(returncode=1, stdout="", stderr="")
            handlers = [
                (["/usr/bin/xprinter", "list"], ok),
                (["/usr/bin/xprinter", "status", "-q"], missing),
                (["/usr/bin/aclas", "list"], ok),
                (["/usr/bin/aclas", "status", "-q"], ok),
                (["/usr/bin/aclas", "print"], ok),
            ]
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map(
                        {
                            "xprinter": "/usr/bin/xprinter",
                            "aclas": "/usr/bin/aclas",
                            "lp": "/usr/bin/lp",
                            "lpstat": "/usr/bin/lpstat",
                        }
                    ),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                redirect_stdout(buf),
            ):
                rc = main(["par2do", "-p", str(inp)])
            self.assertEqual(rc, 0)
            self.assertEqual(buf.getvalue(), "")
            print_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/aclas", "print"]
            ]
            self.assertEqual(len(print_calls), 1)
            self.assertEqual(print_calls[0][2:4], ["--scale", "fit"])
            self.assertNotIn("--sans", print_calls[0])

    def test_print_skips_cups_without_generic(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            missing = MagicMock(returncode=1, stdout="", stderr="")
            lpstat = MagicMock(
                returncode=0,
                stdout="printer EPSON is idle.  enabled since Tue\n",
                stderr="",
            )
            err = io.StringIO()
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map(
                        {
                            "xprinter": "/usr/bin/xprinter",
                            "aclas": "/usr/bin/aclas",
                            "lp": "/usr/bin/lp",
                            "lpstat": "/usr/bin/lpstat",
                        }
                    ),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(
                        [
                            (["/usr/bin/xprinter", "list"], missing),
                            (["/usr/bin/aclas", "list"], missing),
                            (["/usr/bin/lpstat", "-p"], lpstat),
                        ]
                    ),
                ),
                redirect_stdout(io.StringIO()),
                redirect_stderr(err),
            ):
                rc = main(["par2do", "-p", str(inp)])
            self.assertEqual(rc, 1)
            self.assertIn("--generic", err.getvalue())

    def test_print_generic_renders_pdf_then_lp(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            pdf_path = Path(tmp) / "out.pdf"
            pdf_path.write_bytes(b"%PDF-1.4")
            buf = io.StringIO()
            missing = MagicMock(returncode=1, stdout="", stderr="")
            ok = MagicMock(returncode=0, stdout="", stderr="")
            lpstat = MagicMock(
                returncode=0,
                stdout=(
                    "printer ACLAS_LPBCCFN is idle.  enabled since Tue\n"
                    "printer XP-T461E disabled since Sat\n"
                ),
                stderr="",
            )
            handlers = [
                (["/usr/bin/xprinter", "list"], missing),
                (["/usr/bin/aclas", "list"], missing),
                (["/usr/bin/lpstat", "-p"], lpstat),
                (["/usr/bin/lp", "-d", "ACLAS_LPBCCFN"], ok),
            ]

            def fake_md_to_pdf(markdown: str, work: Path, style: object) -> Path:
                dest = work / "pdf" / "job.pdf"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"%PDF-fake")
                return dest

            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map(
                        {
                            "xprinter": "/usr/bin/xprinter",
                            "aclas": "/usr/bin/aclas",
                            "lp": "/usr/bin/lp",
                            "lpstat": "/usr/bin/lpstat",
                        }
                    ),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                patch("par2do._markdown_to_pdf", side_effect=fake_md_to_pdf),
                redirect_stdout(buf),
            ):
                rc = main(["par2do", "-p", "-g", str(inp)])
            self.assertEqual(rc, 0)
            self.assertEqual(buf.getvalue(), "")
            lp_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:1] == ["/usr/bin/lp"]
            ]
            self.assertEqual(len(lp_calls), 1)
            self.assertEqual(lp_calls[0][:3], ["/usr/bin/lp", "-d", "ACLAS_LPBCCFN"])
            self.assertTrue(lp_calls[0][3].endswith(".pdf"))

    def test_print_preview_uses_preview_on_xprinter(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            buf = io.StringIO()
            ok = MagicMock(returncode=0, stdout="", stderr="")
            handlers = [
                (["/usr/bin/xprinter", "list"], ok),
                (["/usr/bin/xprinter", "status", "-q"], ok),
                (["/usr/bin/xprinter", "print"], ok),
            ]
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map({"xprinter": "/usr/bin/xprinter"}),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                redirect_stdout(buf),
            ):
                rc = main(["par2do", "-P", str(inp)])
            self.assertEqual(rc, 0)
            self.assertEqual(buf.getvalue(), "")
            print_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/xprinter", "print"]
            ]
            self.assertEqual(len(print_calls), 1)
            self.assertEqual(
                print_calls[0][:5],
                [
                    "/usr/bin/xprinter",
                    "print",
                    "--preview",
                    "--scale",
                    "fit",
                ],
            )
            self.assertTrue(print_calls[0][5].endswith(".md"))

    def test_print_preview_uses_preview_on_aclas(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            buf = io.StringIO()
            ok = MagicMock(returncode=0, stdout="", stderr="")
            missing = MagicMock(returncode=1, stdout="", stderr="")
            handlers = [
                (["/usr/bin/xprinter", "list"], missing),
                (["/usr/bin/aclas", "list"], ok),
                (["/usr/bin/aclas", "status", "-q"], ok),
                (["/usr/bin/aclas", "print"], ok),
            ]
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map(
                        {
                            "xprinter": "/usr/bin/xprinter",
                            "aclas": "/usr/bin/aclas",
                        }
                    ),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                redirect_stdout(buf),
            ):
                rc = main(["par2do", "--print-preview", str(inp)])
            self.assertEqual(rc, 0)
            print_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/aclas", "print"]
            ]
            self.assertEqual(len(print_calls), 1)
            self.assertEqual(
                print_calls[0][:5],
                [
                    "/usr/bin/aclas",
                    "print",
                    "--preview",
                    "--scale",
                    "fit",
                ],
            )
            # Preview must inherit stdio (no capture_output) so the viewer can
            # launch like a direct `aclas print --preview` invocation.
            preview_kwargs = [
                c.kwargs
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/aclas", "print"]
            ]
            self.assertEqual(len(preview_kwargs), 1)
            self.assertNotIn("capture_output", preview_kwargs[0])

    def test_print_preview_dash_o_writes_pdf(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            out = Path(tmp) / "preview-out.pdf"
            ok = MagicMock(returncode=0, stdout="", stderr="")
            # Label tool is available but -P -o must use labelutils for exact path.
            handlers = [
                (["/usr/bin/xprinter", "list"], ok),
                (["/usr/bin/xprinter", "status", "-q"], ok),
            ]

            def fake_md_to_pdf(markdown: str, work: Path, style: object) -> Path:
                dest = work / "pdf" / "job.pdf"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"%PDF-fake")
                return dest

            err = io.StringIO()
            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map({"xprinter": "/usr/bin/xprinter"}),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(handlers),
                ) as run,
                patch("par2do._markdown_to_pdf", side_effect=fake_md_to_pdf),
                redirect_stdout(io.StringIO()),
                redirect_stderr(err),
            ):
                rc = main(["par2do", "-P", "-o", str(out), str(inp)])
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            self.assertEqual(out.read_bytes(), b"%PDF-fake")
            self.assertIn("preview:", err.getvalue())
            # Must not have invoked label-tool print (exact -o path via labelutils).
            print_calls = [
                c.args[0]
                for c in run.call_args_list
                if c.args and c.args[0][:2] == ["/usr/bin/xprinter", "print"]
            ]
            self.assertEqual(print_calls, [])

    def test_print_preview_falls_back_to_labelutils(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            missing = MagicMock(returncode=1, stdout="", stderr="")
            err = io.StringIO()

            def fake_md_to_pdf(markdown: str, work: Path, style: object) -> Path:
                dest = work / "pdf" / "job.pdf"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"%PDF-fake")
                return dest

            with (
                patch(
                    "par2do.shutil.which",
                    side_effect=self._which_map(
                        {
                            "xprinter": "/usr/bin/xprinter",
                            "aclas": "/usr/bin/aclas",
                        }
                    ),
                ),
                patch(
                    "par2do.subprocess.run",
                    side_effect=self._run_by_argv(
                        [
                            (["/usr/bin/xprinter", "list"], missing),
                            (["/usr/bin/aclas", "list"], missing),
                        ]
                    ),
                ),
                patch("par2do._markdown_to_pdf", side_effect=fake_md_to_pdf),
                patch("labelutils.open_preview_file") as open_prev,
                redirect_stdout(io.StringIO()),
                redirect_stderr(err),
            ):
                rc = main(["par2do", "--print-preview", str(inp)])
            self.assertEqual(rc, 0)
            self.assertEqual(open_prev.call_count, 1)
            self.assertIn("preview:", err.getvalue())

if __name__ == "__main__":
    unittest.main()
