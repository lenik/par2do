from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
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

    def test_print_invokes_xprinter(self) -> None:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.par"
            inp.write_text("Hi\n\nSec\n    one\n", encoding="utf-8")
            buf = io.StringIO()
            fake = MagicMock(returncode=0)
            with (
                patch("par2do.shutil.which", return_value="/usr/bin/xprinter"),
                patch("par2do.subprocess.run", return_value=fake) as run,
                redirect_stdout(buf),
            ):
                rc = main(["par2do", "-p", str(inp)])
            self.assertEqual(rc, 0)
            self.assertEqual(buf.getvalue(), "")
            run.assert_called_once()
            args = run.call_args[0][0]
            self.assertEqual(args[0], "/usr/bin/xprinter")
            self.assertEqual(args[1], "print")
            self.assertEqual(args[2:4], ["--scale", "fit"])
            self.assertTrue(args[4].endswith(".md"))


if __name__ == "__main__":
    unittest.main()
