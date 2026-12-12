#!/usr/bin/env python3
# Copyright (C) 2026 Lenik <par2md@bodz.net>
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Simple parlang (aka packup) outline parsing and markdown conversion."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class NestMode(Enum):
    AUTO = "auto"
    NESTED = "nested"
    INDENTED = "indented"


@dataclass
class Section:
    """A top-level paragraph, optionally with nested item paragraphs."""

    text: str
    children: list[str] = field(default_factory=list)


_BULLET_RE = re.compile(r"^([-*+])\s+(.*)$")
_NUMBER_RE = re.compile(r"^(\d+)\.\s+(.*)$")
_INDENT_RE = re.compile(r"^([ \t]+)(.*\S.*)$")


def _normalize_newlines(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


def _join_par_lines(lines: list[str]) -> str:
    return "\n".join(line.rstrip() for line in lines).strip()


def detect_mode(text: str) -> NestMode:
    """Prefer indented when any content line is indented; else nested."""
    for raw in _normalize_newlines(text).split("\n"):
        if _INDENT_RE.match(raw):
            return NestMode.INDENTED
    return NestMode.NESTED


def parse_parlang(text: str, mode: NestMode = NestMode.AUTO) -> list[Section]:
    text = _normalize_newlines(text).strip("\n")
    if not text.strip():
        return []

    if mode is NestMode.AUTO:
        mode = detect_mode(text)

    if mode is NestMode.INDENTED:
        return _parse_indented(text)
    return _parse_nested(text)


def _parse_indented(text: str) -> list[Section]:
    """Parents separated by blank lines; children are indented lines."""
    sections: list[Section] = []
    parent_lines: list[str] = []
    children: list[str] = []

    def flush() -> None:
        nonlocal parent_lines, children
        title = _join_par_lines(parent_lines)
        if title or children:
            sections.append(Section(text=title, children=list(children)))
        parent_lines = []
        children = []

    for raw in text.split("\n"):
        if not raw.strip():
            # Blank line ends a parent group only once we already have content.
            if parent_lines or children:
                flush()
            continue

        ind = _INDENT_RE.match(raw)
        if ind:
            children.append(ind.group(2).rstrip())
        else:
            if children:
                # New unindented line after children starts a new section.
                flush()
            parent_lines.append(raw.rstrip())

    flush()
    return sections


def _parse_nested(text: str) -> list[Section]:
    """Parent groups separated by 3+ newlines; children after parent + blank line."""
    # Split on 3+ newlines (two or more blank lines between parent groups).
    groups = re.split(r"\n{3,}", text.strip("\n"))
    sections: list[Section] = []

    for group in groups:
        group = group.strip("\n")
        if not group.strip():
            continue

        # Parent par ends at the first blank line; remaining non-empty lines are children.
        if "\n\n" in group:
            parent_part, _, rest = group.partition("\n\n")
            children = [ln.rstrip() for ln in rest.split("\n") if ln.strip()]
        else:
            parent_part = group
            children = []

        title = _join_par_lines(parent_part.split("\n"))
        if title or children:
            sections.append(Section(text=title, children=children))

    return sections


def _format_todo_items(items: list[str], checked: bool = False) -> list[str]:
    mark = "x" if checked else " "
    # Detect which items are numbered so we can renumber them in order.
    numbered_flags: list[bool] = []
    bodies: list[str] = []
    for item in items:
        text = item.strip()
        m_num = _NUMBER_RE.match(text)
        m_bul = _BULLET_RE.match(text)
        if m_num:
            numbered_flags.append(True)
            bodies.append(m_num.group(2).strip())
        elif m_bul:
            numbered_flags.append(False)
            bodies.append(m_bul.group(2).strip())
        else:
            numbered_flags.append(False)
            bodies.append(text)

    out: list[str] = []
    num = 0
    for is_num, body in zip(numbered_flags, bodies):
        if is_num:
            num += 1
            out.append(f"- [{mark}] {num}. {body}")
        else:
            out.append(f"- [{mark}] {body}")
    return out


def to_markdown(
    sections: list[Section],
    *,
    toc_offset: int = 1,
    checked: bool = False,
) -> str:
    """Convert parsed sections to markdown.

    The first childless section becomes the document title at heading level
    ``toc_offset``. Parent sections with children become ``toc_offset + 1``.
    Nested paragraphs become checkbox todo items.
    """
    if toc_offset < 1:
        raise ValueError("toc_offset must be >= 1")

    lines: list[str] = []
    title_used = False

    for sec in sections:
        title = sec.text.strip()
        kids = sec.children

        if not kids and not title_used and title:
            level = toc_offset
            lines.append(f"{'#' * level} {title}")
            lines.append("")
            title_used = True
            continue

        if title:
            level = toc_offset + 1
            lines.append(f"{'#' * level} {title}")
            if kids:
                lines.extend(_format_todo_items(kids, checked=checked))
            lines.append("")
        elif kids:
            lines.extend(_format_todo_items(kids, checked=checked))
            lines.append("")

    return "\n".join(lines).rstrip() + ("\n" if lines else "")


def convert(
    text: str,
    *,
    mode: NestMode = NestMode.AUTO,
    toc_offset: int = 1,
    checked: bool = False,
) -> str:
    return to_markdown(
        parse_parlang(text, mode=mode),
        toc_offset=toc_offset,
        checked=checked,
    )
