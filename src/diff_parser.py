"""Unified-diff (C / header) parser -> PRDiffPayload (I1)."""

from __future__ import annotations

import re

from src.schemas import DiffHunk, PRDiffPayload

_FILE_RE = re.compile(r"^\+\+\+ (?:b/)?(\S+)")
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@ ?(.*)$")
_FUNC_IN_CTX = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
_FUNC_DEF = re.compile(r"^[+\- ]\s*(?:static\s+|inline\s+)*[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\([^;{]*\)\s*\{?\s*$")
_KEYWORDS = {"if", "for", "while", "switch", "return", "sizeof"}


class DiffParseError(ValueError):
    """Raised for an empty or unparsable diff; the pipeline halts on it (I1 failure policy)."""


def _function_from_context(ctx: str) -> str | None:
    for m in _FUNC_IN_CTX.finditer(ctx):
        if m.group(1) not in _KEYWORDS:
            return m.group(1)
    return None


def parse_unified_diff(pr_id: str, diff_text: str, author_notes: str = "") -> PRDiffPayload:
    if not diff_text or not diff_text.strip():
        raise DiffParseError("diff is empty")
    files: list[str] = []
    hunks: list[DiffHunk] = []
    cur_file: str | None = None
    cur: DiffHunk | None = None
    for line in diff_text.splitlines():
        m = _FILE_RE.match(line)
        if m:
            cur_file = m.group(1)
            if cur_file not in files:
                files.append(cur_file)
            cur = None
            continue
        m = _HUNK_RE.match(line)
        if m:
            if cur_file is None:
                raise DiffParseError("hunk header before any '+++' file header")
            ctx = m.group(1).strip()
            cur = DiffHunk(file=cur_file, header=line, function=_function_from_context(ctx))
            hunks.append(cur)
            continue
        if cur is None or line.startswith(("--- ", "diff ", "index ")):
            continue
        if line.startswith("+"):
            cur.added.append(line[1:])
        elif line.startswith("-"):
            cur.removed.append(line[1:])
        # a definition line inside the hunk can name the function when the header had no context
        if cur.function is None:
            fm = _FUNC_DEF.match(line)
            if fm and fm.group(1) not in _KEYWORDS:
                cur.function = fm.group(1)
    if not files or not hunks:
        raise DiffParseError("no file or hunk headers found; not a unified diff")
    return PRDiffPayload(pr_id=pr_id, changed_files=files, diff_hunks=hunks, author_notes=author_notes)
