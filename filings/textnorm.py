"""Clean page text and normalisation for comparing texts (SPEC 3.2, 3.3, 23.1)."""

from __future__ import annotations

import re
import unicodedata

# SPEC 3.2, step 1: the line breaks that become "\n" once "\r\n" has.
_LINE_BREAKS = frozenset({"\r", "\N{LINE SEPARATOR}", "\N{PARAGRAPH SEPARATOR}"})
# SPEC 3.2, step 5: the categories removed (Cc except "\n", and all of Cf, Cs and Cn).
_REMOVED = frozenset({"Cc", "Cf", "Cs", "Cn"})
_SPACES_BEFORE_NEWLINE = re.compile(r" +\n")


class _CleanTable(dict):
    """The `str.translate` table of steps 1 to 5 of SPEC 3.2, filled in as characters come.

    Each step maps one character to at most one character, and no step changes what an
    earlier one produced ("\\n", "-" and " " are kept by every later step), so the five
    steps together are one map of characters, applied after "\\r\\n" has become "\\n".
    """

    def __missing__(self, code: int) -> str | None:
        char = chr(code)
        value: str | None
        if char == "\n":
            value = char
        elif char in _LINE_BREAKS:
            value = "\n"  # step 1
        elif char == "\x02":
            value = "-"  # step 2
        elif char == "\t":
            value = " "  # step 3
        else:
            category = unicodedata.category(char)
            if category in ("Zs", "Co"):
                value = " "  # steps 3 and 4
            elif category in _REMOVED:
                value = None  # step 5
            else:
                value = char
        self[code] = value
        return value


_CLEAN_TABLE = _CleanTable()


def clean_page_text(raw: str) -> str:
    """The clean text of a page, by the six steps of SPEC 3.2 in order."""
    text = raw.replace("\r\n", "\n").translate(_CLEAN_TABLE)
    text = _SPACES_BEFORE_NEWLINE.sub("\n", text)  # step 6
    return text.strip(" \n")


# SPEC 3.3: exactly the functions of docs/checks/evidence_pages.py, whose map has the same
# eleven characters written out.
_CHAR_MAP = str.maketrans(
    {
        "\N{LEFT SINGLE QUOTATION MARK}": "'",
        "\N{RIGHT SINGLE QUOTATION MARK}": "'",
        "\N{LEFT DOUBLE QUOTATION MARK}": '"',
        "\N{RIGHT DOUBLE QUOTATION MARK}": '"',
        "\N{HYPHEN}": "-",
        "\N{NON-BREAKING HYPHEN}": "-",
        "\N{FIGURE DASH}": "-",
        "\N{EN DASH}": "-",
        "\N{EM DASH}": "-",
        "\N{MINUS SIGN}": "-",
        "\N{SOFT HYPHEN}": None,
    }
)
_WORD = re.compile(r"[^\W_]+")
_SPACE = re.compile(r"\s+")
_SHINGLE = 3


def norm_text(s: str) -> str:
    """NFKC, case-fold, map quotes and dashes, collapse whitespace and strip (SPEC 3.3)."""
    s = unicodedata.normalize("NFKC", s).casefold().translate(_CHAR_MAP)
    return _SPACE.sub(" ", s).strip()


def alnum_stream(s: str) -> str:
    """The letters and digits of `norm_text(s)`, joined (SPEC 3.3)."""
    return "".join(ch for ch in norm_text(s) if ch.isalnum())


def shingles(s: str) -> set[tuple[str, ...]]:
    """The set of 3-word tuples of the `[^\\W_]+` words of `norm_text(s)` (SPEC 3.3)."""
    words = _WORD.findall(norm_text(s))
    return {tuple(words[i : i + _SHINGLE]) for i in range(len(words) - _SHINGLE + 1)}


def containment(part: set, whole: set) -> float:
    """|part & whole| / |part|, or 0 when `part` is empty (SPEC 3.3)."""
    return len(part & whole) / len(part) if part else 0.0
