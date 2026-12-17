"""TESTING 11: the numeric checker, Cohen's kappa and the trace selection (SPEC 11.2, 18).

The values of T11.5 (b), (d) and (e) are synthetic. The `data` tests read the FinanceBench
file at run time and assert on ids and counts only, so that no question or answer text is
printed (TESTING, harness).
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter

import pytest

from filings.numeric import candidate_number, check, is_number_answer, parse_gold, question_scale
from filings.stats import cohen_kappa

# T11.5 (a): the 52 ids, in file order (financebench_id_ + the number).
NUMBER_IDS = [
    f"financebench_id_{n}"
    for n in (  # noqa: SIM905
        "03029 04672 02987 07966 04735 07507 03856 01319 10420 06655 08135 08286 03882 "
        "03069 05718 04254 02608 04417 04660 03838 07661 10285 03473 09724 06272 10130 "
        "02981 04209 05915 04103 03471 04854 10136 10499 04412 03031 03718 04171 03849 "
        "04700 04458 03282 04302 03531 04080 04980 03620 04481 00283 06247 04784 06741"
    ).split()
]


def financebench_rows(path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


# --- T11.5 (a) ---------------------------------------------------------------------------


@pytest.mark.data
def test_t11_5a_the_pattern_picks_the_52_ids(financebench_file):
    assert len(NUMBER_IDS) == 52
    rows = financebench_rows(financebench_file)
    picked = [row for row in rows if is_number_answer(row["answer"])]
    picked_ids = [row["financebench_id"] for row in picked]
    assert picked_ids == NUMBER_IDS
    types = Counter(row["question_type"] for row in picked)
    assert types == {"metrics-generated": 50, "domain-relevant": 1, "novel-generated": 1}
    by_type = {row["question_type"]: row["financebench_id"] for row in picked}
    assert by_type["domain-relevant"] == "financebench_id_01319"
    assert by_type["novel-generated"] == "financebench_id_00283"
    assert Counter(row["doc_type"] for row in picked) == {"10k": 51, "10q": 1}


# --- T11.5 (b) ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "value", "decimals", "percent", "negative"),
    [
        ("$2468.00", 2468.00, 2, False, False),
        ("-0.04", -0.04, 2, False, True),
        ("58.3%", 58.3, 1, True, False),
        ("0", 0.0, 0, False, False),
        ("1,234", 1234.0, 0, False, False),
        ("(4.6)", -4.6, 1, False, True),
    ],
)
def test_t11_5b_parse_gold(answer, value, decimals, percent, negative):
    gold = parse_gold(answer)
    assert gold is not None
    # SPEC 23.1: value: float, decimals: int, percent: bool, negative: bool.
    assert isinstance(gold.value, float)
    assert gold.value == value
    assert isinstance(gold.decimals, int)
    assert gold.decimals == decimals
    assert gold.percent is percent
    assert gold.negative is negative


def test_t11_5b_parse_gold_of_words_is_none():
    assert parse_gold("Yes") is None


# --- T11.5 (c) ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("question", "scale"),
    [
        ("What was the operating income of the year (in USD millions)?", 10**6),
        ("What was the operating income of the year in USD billions?", 10**9),
        ("What was the operating income of the year, in USD million?", 10**6),
        ("What was the operating income of the year in usd thousands?", 10**3),
        ("What was the operating income of the year?", 1),
    ],
)
def test_t11_5c_question_scale(question, scale):
    assert question_scale(question) == scale


# --- T11.5 (d) ---------------------------------------------------------------------------
#
# value: a float equal (==) to the number shown; percent and scale_word: True where the
# table says "percent" or "scale word", else False (TESTING T11.5 (d), SPEC 23.1).


@pytest.mark.parametrize(
    ("final", "value", "percent", "scale_word"),
    [
        ("$2,468 million", 2468e6, False, True),
        ("In FY2022, the ratio was 31.42.", 31.42, False, False),
        ("Q4 2022: 7.5%", 7.5, True, False),
        ("(4.6)", -4.6, False, False),
        ("-$582 million", -582e6, False, True),
        ("$6.2bn", 6.2e9, False, True),
        ("7.5 %", 7.5, True, False),
        ("$2022", 2022.0, False, False),
        ("1,900", 1900.0, False, False),
        ("**$3,141 million**", 3141e6, False, True),
        ("a decrease of 0.04", 0.04, False, False),
        ("$-582", -582.0, False, False),
        ("31,415", 31415.0, False, False),
        ("5% million", 5.0, True, False),  # the suffix % takes no scale word
        ("5bn million", 5e9, False, True),  # the suffix bn is the scale; the next word unread
        ("(2,022)", -2022.0, False, False),  # not a bare year: parentheses and a comma
        ("(2022) million", -2022e6, False, True),
        ("($2022)", -2022.0, False, False),
    ],
)
def test_t11_5d_candidate_number(final, value, percent, scale_word):
    candidate = candidate_number(final)
    assert candidate is not None
    assert isinstance(candidate.value, float)
    assert candidate.value == value
    assert candidate.percent is percent
    assert candidate.scale_word is scale_word


@pytest.mark.parametrize(
    "final",
    [
        "9X's capex was $2,468M",
        "2022",
        "3,14",
        "(2022)",  # a bare year: parentheses alone do not stop one
        "$(2022)",  # not a number: the pattern puts ( before $
    ],
)
def test_t11_5d_no_candidate_number(final):
    assert candidate_number(final) is None


# --- T11.5 (e) ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("gold", "scale", "final", "label"),
    [
        ("$2468.00", 10**6, "$2,468 million", "correct"),
        ("$2468.00", 10**6, "2468", "correct"),
        ("$2468.00", 10**6, "$2.47 billion", "correct"),
        ("$2468.00", 10**6, "$2,500 million", "incorrect"),
        ("58.3%", 1, "58.3%", "correct"),
        ("58.3%", 1, "0.583", "correct"),
        ("58.3%", 1, "57%", "incorrect"),
        ("58.3%", 1, "58%", "correct"),
        ("-0.04", 1, "-0.04", "correct"),
        ("-0.04", 1, "0.04", "incorrect"),
        ("0", 1, "0.4", "correct"),
        ("0", 1, "0.6", "incorrect"),
        ("$6.20", 10**9, "$6,200 million", "correct"),
        ("43.21", 10**6, "$43.2 million", "correct"),
        ("$31415.00", 10**6, "31,415", "correct"),
        ("31.42", 1, "31.2", "correct"),
        ("31.42", 1, "30.9", "incorrect"),
        ("31.42", 1, "cannot be determined from the passages", "declined"),
        ("31.42", 1, None, "unparsed"),
        ("31.42", 1, "N/A", "unparsed"),
    ],
)
def test_t11_5e_check(gold, scale, final, label):
    assert check(final, parse_gold(gold), scale) == label


# --- T11.6 -------------------------------------------------------------------------------


KAPPA_LABELS = ["correct", "incorrect", "declined"]


def _rows_of(table: list[list[int]]) -> tuple[list[str], list[str]]:
    """The two lists of labels of a table whose rows are the grader's labels and whose
    columns are the other labels, in the order of KAPPA_LABELS."""
    grader: list[str] = []
    other: list[str] = []
    for i, row in enumerate(table):
        for j, count in enumerate(row):
            grader += [KAPPA_LABELS[i]] * count
            other += [KAPPA_LABELS[j]] * count
    return grader, other


def test_t11_6_cohen_kappa():
    labels = ["correct", "incorrect", "declined"]
    table = [[40, 4, 1], [3, 9, 0], [0, 1, 2]]  # rows: the grader; columns: the other labels
    grader: list[str] = []
    other: list[str] = []
    for i, row in enumerate(table):
        for j, count in enumerate(row):
            grader += [labels[i]] * count
            other += [labels[j]] * count
    assert abs(cohen_kappa(grader, other, labels) - 0.6370967741935484) <= 1e-15


def test_t11_6_kappa_is_undefined_when_p_e_is_1():
    """T11.6 (SPEC 11.2): both give `correct` to all three rows, so p_o = p_e = 1 and kappa
    is undefined: ValueError."""
    grader, other = _rows_of([[3, 0, 0], [0, 0, 0], [0, 0, 0]])
    assert grader == other == ["correct"] * 3
    with pytest.raises(ValueError):
        cohen_kappa(grader, other, KAPPA_LABELS)


def test_t11_6_kappa_is_0_when_p_e_is_0():
    """T11.6 (SPEC 11.2): the grader gives `correct` and the other `incorrect` to all three
    rows, so p_o = p_e = 0 and kappa = 0.0."""
    grader, other = _rows_of([[0, 3, 0], [0, 0, 0], [0, 0, 0]])
    assert (grader, other) == (["correct"] * 3, ["incorrect"] * 3)
    assert cohen_kappa(grader, other, KAPPA_LABELS) == 0.0


# --- T11.8 -------------------------------------------------------------------------------


@pytest.mark.data
def test_t11_8_the_trace_selection_of_spec_18(financebench_file):
    """SPEC 18: rng = random.Random(20261215); for each question type in sorted order,
    the id at index floor(rng.random() * count) of that type's ids in file order."""
    ids_by_type: dict[str, list[str]] = {}
    for row in financebench_rows(financebench_file):
        ids_by_type.setdefault(row["question_type"], []).append(row["financebench_id"])
    rng = random.Random(20261215)
    picked = [ids[math.floor(rng.random() * len(ids))] for _, ids in sorted(ids_by_type.items())]
    assert picked == [
        "financebench_id_01028",
        "financebench_id_10130",
        "financebench_id_00299",
    ]
