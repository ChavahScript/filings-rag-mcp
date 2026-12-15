"""Helpers shared by the tests. No test is defined here.

SPEC is the source of the expected texts that it gives as blocks (the prompts, the
schema, config/eval.toml), so the tests read those blocks from docs/SPEC.md.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs" / "SPEC.md"
TESTING = ROOT / "docs" / "TESTING.md"

_FENCE = re.compile(r"^(?P<indent> *)```(?P<lang>\S*)\s*$")


def expect_error(fn: Callable, *args, **kwargs) -> Exception:
    """Calls fn and returns the exception it raises.

    For TESTING rows that say only "raises", without a type: any exception counts,
    except NotImplementedError, which is raised again so that a stub fails.
    """
    try:
        fn(*args, **kwargs)
    except NotImplementedError:
        raise
    except Exception as exc:
        return exc
    raise AssertionError(f"{getattr(fn, '__name__', fn)!s} did not raise")


def exit_status(main: Callable, argv: list[str]) -> int:
    """The status of a command: the value main returns, or the code of its SystemExit."""
    try:
        return main(argv)
    except SystemExit as exc:
        if exc.code is None:
            return 0
        if isinstance(exc.code, int):
            return exc.code
        return 1


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines(keepends=True)


def doc_section(path: Path, number: str) -> str:
    """The text of a numbered section of a document, heading included.

    "9" is the section "## 9. ..."; "11.1" is "### 11.1 ...". The section ends at the
    next heading of the same or a higher level outside a code block.
    """
    lines = _lines(path)
    if "." in number:
        start_re, level = re.compile(rf"^### {re.escape(number)} "), 3
    else:
        start_re, level = re.compile(rf"^## {re.escape(number)}\. "), 2
    starts = [i for i, line in enumerate(lines) if start_re.match(line)]
    if len(starts) != 1:
        raise LookupError(f"{path.name}: {len(starts)} headings for section {number}")
    start = starts[0]
    end = len(lines)
    in_fence = False
    for i in range(start + 1, len(lines)):
        if _FENCE.match(lines[i]):
            in_fence = not in_fence
            continue
        heading = re.match(r"^(#+) ", lines[i])
        if not in_fence and heading and len(heading.group(1)) <= level:
            end = i
            break
    return "".join(lines[start:end])


def spec_section(number: str) -> str:
    return doc_section(SPEC, number)


def code_blocks(text: str, lang: str | None = None) -> list[str]:
    """The fenced code blocks of `text`, in order, without their fences.

    Each block is its lines as written, each ending with a newline; the fence's
    indentation is removed from every line. With `lang`, only blocks of that language.
    """
    blocks: list[str] = []
    lines = text.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        opening = _FENCE.match(lines[i])
        if not opening or not opening.group("lang"):
            i += 1
            continue
        indent = opening.group("indent")
        body: list[str] = []
        i += 1
        while i < len(lines) and lines[i].rstrip("\n") != f"{indent}```":
            line = lines[i]
            body.append(line[len(indent) :] if line.startswith(indent) else line.lstrip(" "))
            i += 1
        if lang is None or opening.group("lang") == lang:
            blocks.append("".join(body))
        i += 1
    return blocks


def spec_block(number: str, lang: str, index: int = 0) -> str:
    """The index-th code block of language `lang` in SPEC section `number`."""
    blocks = code_blocks(spec_section(number), lang)
    if index >= len(blocks):
        raise LookupError(f"SPEC {number}: no {lang} block number {index}")
    return blocks[index]


@functools.cache
def shared_embedder(model_dir: Path):
    """One Embedder for every test that needs the model (SPEC 8: a shared Embedder)."""
    from filings.embed import Embedder

    return Embedder(model_dir)
