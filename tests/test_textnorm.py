"""TESTING section 3, T3.1 to T3.4: clean page text and normalisation (SPEC 3.2, 3.3).

Every character outside ASCII is written as a \\u escape, as TESTING writes it.
"""

from __future__ import annotations

import pytest

from filings.textnorm import alnum_stream, clean_page_text, containment, norm_text, shingles


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("a\r\nb\rc\n", "a\nb\nc"),
        ("forward\x02looking", "forward-looking"),
        ("1 000\tx y", "1 000 x y"),
        ("x\n item", "x\n  item"),
        ("a­b​c﻿d", "abcd"),
        ("end   \nnext  \n\n", "end\nnext"),
        ("\x00a\x07b\x1bc", "abc"),
        ("  \n  lead", "lead"),
        ("", ""),
        ("\x9f", ""),
        ("Total revenue", "Total revenue"),
        ("a \r\nb", "a\nb"),
        ("p1 p2", "p1\np2"),
    ],
)
def test_t3_1_clean_page_text(raw, clean):
    """T3.1: clean_page_text (SPEC 3.2)."""
    assert clean_page_text(raw) == clean


@pytest.mark.parametrize(
    ("text", "normal"),
    [
        (
            "  The ‘Company’—“Net” Sales  2022  ",
            "the 'company'-\"net\" sales 2022",
        ),
        ("Straße", "strasse"),
        ("ﬁnance", "finance"),
        ("１２３", "123"),
        ("−5–6", "-5-6"),
        ("co­operate", "cooperate"),
        ("Line1\r\n\tLine2", "line1 line2"),
        ("", ""),
    ],
)
def test_t3_2_norm_text(text, normal):
    """T3.2: norm_text (SPEC 3.3)."""
    assert norm_text(text) == normal


@pytest.mark.parametrize(
    ("text", "stream"),
    [
        ("Net sales: $1,234.5 (2022)", "netsales123452022"),
        ("‘Q4’ – 10-K", "q410k"),
        ("  ", ""),
    ],
)
def test_t3_3_alnum_stream(text, stream):
    """T3.3: alnum_stream (SPEC 3.3)."""
    assert alnum_stream(text) == stream


def test_t3_4_shingles_and_containment():
    """T3.4: shingles and containment (SPEC 3.3)."""
    assert shingles("A b, c d") == {("a", "b", "c"), ("b", "c", "d")}
    x, y = ("a", "b", "c"), ("b", "c", "d")
    assert containment({x}, {x, y}) == 1.0
    assert containment({x, y}, {x}) == 0.5
    assert containment(set(), {x}) == 0.0
