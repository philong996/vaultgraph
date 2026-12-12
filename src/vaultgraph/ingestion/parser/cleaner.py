"""Strip rules that work on raw text or on single lines.

Section-level rules (dropping `# Activities`, `# Dashboard`, ...) live in
`sections.py`, since they need the heading structure.
"""

from __future__ import annotations

import re

TEMPLATER_RE = re.compile(r"<%[\s\S]*?%>")
# `= dateformat(...)` and `$= dv.view(...)` inline queries.
INLINE_QUERY_RE = re.compile(r"`\$?=[^`]*`")
# A line that is only a Created:/Updated: label once the query is gone.
# Allows stray text before the label, e.g. "kiếnCreated:".
DATE_LABEL_LINE_RE = re.compile(r"^.*?(Created|Updated):\s*$")
TASK_LINE_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[.\](?:\s|$)")
# [area:: Mind], [effort:: background]; no nested brackets, so [x:: [[Y]]] is left alone.
BRACKET_FIELD_RE = re.compile(r"\s*\[(?!\[)[^\[\]:]+::[^\[\]]*\]")
BLOCK_ID_RE = re.compile(r"(^|\s)\^[A-Za-z0-9-]+\s*$")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


def strip_templater(text: str) -> str:
    """Remove Templater blocks, keeping the line count so line maps stay valid."""
    return TEMPLATER_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def clean_line(line: str) -> str | None:
    """Clean one line of prose. Returns None when the whole line is dropped."""
    if TASK_LINE_RE.match(line):
        return None
    had_query = bool(INLINE_QUERY_RE.search(line))
    line = INLINE_QUERY_RE.sub("", line)
    if had_query and DATE_LABEL_LINE_RE.match(line):
        return None
    line = BRACKET_FIELD_RE.sub("", line)
    line = BLOCK_ID_RE.sub(r"\1", line)
    return line.rstrip()


def mask_inline_code(line: str) -> str:
    """Blank out inline code so links and fields inside it are not extracted."""
    return INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)
