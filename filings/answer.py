"""Reading an answer, for all engines (SPEC 10.1, 10.3, 23.1)."""

from __future__ import annotations

import re

from filings.textnorm import norm_text

_THINK_END = "</think>"
# SPEC 10.3: a line whose start, after spaces, *, _, #, > and backticks, is "final answer:".
_FINAL_LINE = re.compile(r"[\s*_#>`]*final answer:(.*)", re.IGNORECASE)
_FINAL_ENDS = re.compile(r"^[\s*_`]+|[\s*_`]+$")
# SPEC 10.3: a passage header of SPEC 9, the whole line.
_HEADER = re.compile(r"\[P([0-9]+)\] .+, .+, \S+, page [0-9]+")
# SPEC 10.3: a bracket group of one or more P<number>, separated by , or ; (spaces allowed).
_CITATION_GROUP = re.compile(r"\[(P[0-9]+(?: *[,;] *P[0-9]+)*)\]")
_CITED_NUMBER = re.compile(r"P([0-9]+)")


def visible_answer(completion: str, reasoning: bool) -> str | None:
    """The text after the last `</think>`, stripped (SPEC 10.1).

    With no `</think>` it is the whole completion, stripped, when reasoning is off, and None
    when it is on. A visible answer that is empty after stripping is None.
    """
    cut = completion.rfind(_THINK_END)
    if cut >= 0:
        text = completion[cut + len(_THINK_END) :].strip()
    elif reasoning:
        return None
    else:
        text = completion.strip()
    return text or None


def final_answer(text: str) -> str | None:
    """The rest of the last line that starts with `final answer:` (case ignored), once
    spaces, *, _, #, > and backticks are stripped from the line's start; the rest is
    stripped of spaces, *, _ and backticks at both ends. None if no line does (SPEC 10.3)."""
    found = None
    for line in text.splitlines():
        match = _FINAL_LINE.match(line)
        if match:
            found = match.group(1)
    if found is None:
        return None
    return _FINAL_ENDS.sub("", found)


def passage_count(prompt: str) -> int:
    """n, the number of passage headers of SPEC 9 in a prompt (SPEC 10.3).

    A header is a line, the prompt split at "\\n", that is whole in the form
    `[P<i>] <company>, <form>, <doc_id>, page <page>`. The k-th header must start with
    `[P<k>] `; otherwise ValueError names the first header out of order.
    """
    count = 0
    for line in prompt.split("\n"):
        if _HEADER.fullmatch(line):
            count += 1
            if not line.startswith(f"[P{count}] "):
                raise ValueError(f"passage header {count} is out of order: {line}")
    return count


def citations(text: str, n_passages: int) -> tuple[list[int], int]:
    """The sorted set of passages cited, 1 ... n, and the number of cited numbers outside
    1 ... n, each time one is cited (SPEC 10.3)."""
    cited: set[int] = set()
    bad = 0
    for group in _CITATION_GROUP.finditer(text):
        for number in _CITED_NUMBER.findall(group.group(1)):
            value = int(number)
            if 1 <= value <= n_passages:
                cited.add(value)
            else:
                bad += 1
    return sorted(cited), bad


def is_declined(final: str | None) -> bool:
    """True when the final answer's `norm_text` contains `cannot be determined` (SPEC 10.3)."""
    return final is not None and "cannot be determined" in norm_text(final)
