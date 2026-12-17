"""TESTING section 10: reading an answer, for all engines (SPEC 10.1, 10.3)."""

from __future__ import annotations

import pytest

from filings.answer import citations, final_answer, is_declined, passage_count, visible_answer


@pytest.mark.parametrize(
    ("completion", "reasoning", "expected"),
    [
        ("abc</think>\n\nAnswer", True, "Answer"),
        ("x</think>y</think> z", True, "z"),
        ("no tag", True, None),
        ("plain answer ", False, "plain answer"),
        ("a</think>b", False, "b"),
        ("abc</think>  \n", True, None),
        ("   ", False, None),
    ],
)
def test_t10_8_visible_answer(completion, reasoning, expected):
    """T10.8: the text after the last </think>, stripped (SPEC 10.1)."""
    assert visible_answer(completion, reasoning) == expected


@pytest.mark.parametrize(
    ("text", "final", "declined"),
    [
        ("Some text\nFinal answer: $2,468 million", "$2,468 million", False),
        ("**Final answer:** 31.42", "31.42", False),
        ("final answer: Yes.", "Yes.", False),
        ("Final answer: 1\nmore\nFinal answer: 2", "2", False),
        ("No final line", None, False),
        (
            "> Final Answer: cannot be determined from the passages",
            "cannot be determined from the passages",
            True,
        ),
        ("`Final answer:` `7.5%`", "7.5%", False),
        # str.splitlines() ends a line at "\r\n" and at U+2028; the whitespace stripped is
        # whatever Python's \s matches: the tab, U+3000 and the no-break space U+00A0.
        ("Total 5\r\nFinal answer:\t1,234\t", "1,234", False),
        ("Final answer: 1\N{LINE SEPARATOR}Final answer: 2", "2", False),
        ("\N{IDEOGRAPHIC SPACE}Final answer:\N{NO-BREAK SPACE}7\N{NO-BREAK SPACE}", "7", False),
    ],
)
def test_t10_9_final_answer_and_declined(text, final, declined):
    """T10.9: final_answer, and is_declined on its result (SPEC 10.3). Synthetic numbers."""
    result = final_answer(text)
    assert result == final
    assert is_declined(result) is declined


@pytest.mark.parametrize(
    ("text", "n", "expected"),
    [
        ("See [P1] and [P3][P12].", 10, ([1, 3], 1)),
        ("[P2, P5] and [P5]", 10, ([2, 5], 0)),
        ("[P1;P3]", 3, ([1, 3], 0)),
        ("[p1] [P 1] [1]", 5, ([], 0)),
        ("[P7][P7]", 5, ([], 2)),  # a bad citation counts each time it is cited
    ],
)
def test_t10_10_citations(text, n, expected):
    """T10.10: cited passage numbers, sorted, and the count of bad ones (SPEC 10.3)."""
    cited, bad = citations(text, n)
    assert (list(cited), bad) == expected


# T16.2's prompt (TESTING 16), used again by T10.20.
T16_2_PROMPT = (
    "[P1] Apple, Form 10-K, APPLE_2022_10K, page 3\nTotal 1,234\n\n"
    "[P2] Apple, Form 10-K, APPLE_2022_10K, page 4\nTotal 5,678\n\n"
    "Question: What is the total?"
)


def test_t10_20_passage_count_counts_only_whole_headers():
    """T10.20: a chunk line that starts with "[P2] " is not a header (SPEC 10.3)."""
    prompt = (
        "[P1] Apple, Form 10-K, APPLE_2022_10K, page 3\nTotal 1,234\n"
        "[P2] see the note below\n\n"
        "[P2] Apple, Form 10-K, APPLE_2022_10K, page 4\nTotal 5,678"
    )
    assert passage_count(prompt) == 2
    assert passage_count(T16_2_PROMPT) == 2


def test_t10_20_passage_count_header_out_of_order():
    """T10.20: headers not numbered 1 ... n in order raise ValueError naming the first one."""
    renumbered = T16_2_PROMPT.replace(
        "[P2] Apple, Form 10-K, APPLE_2022_10K, page 4",
        "[P3] Apple, Form 10-K, APPLE_2022_10K, page 4",
    )
    assert renumbered != T16_2_PROMPT
    with pytest.raises(ValueError) as caught:
        passage_count(renumbered)
    assert "[P3] Apple, Form 10-K, APPLE_2022_10K, page 4" in str(caught.value)

    swapped = (
        T16_2_PROMPT.replace("[P1] Apple", "[PX] Apple")
        .replace("[P2] Apple", "[P1] Apple")
        .replace("[PX] Apple", "[P2] Apple")
    )
    assert swapped.startswith("[P2] Apple, Form 10-K, APPLE_2022_10K, page 3\n")
    assert "\n[P1] Apple, Form 10-K, APPLE_2022_10K, page 4\n" in swapped
    with pytest.raises(ValueError) as caught:
        passage_count(swapped)
    assert "[P2] Apple, Form 10-K, APPLE_2022_10K, page 3" in str(caught.value)
