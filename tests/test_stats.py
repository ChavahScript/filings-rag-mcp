"""TESTING section 13: statistics and the decision rule (SPEC 13, 23.1).

Intervals of a difference are in points. Rows passed to `impute` and `failed_run` are
(status, label) pairs: the statuses of SPEC 10.3, and an `ungraded` row is an `answered`
row whose label is `ungraded` (SPEC 10.3, 11.1).
"""

from __future__ import annotations

import math

import numpy
import pytest

from filings.stats import (
    FinalVerdict,
    agreement_difference,
    checker_labels,
    failed_run,
    final_verdict,
    flips,
    impute,
    mcnemar_exact,
    paired_bootstrap,
    tango_interval,
    verdict,
    wilson,
)

Z = 1.959963984540054  # SPEC 13: the z of every 95 % interval


def assert_within(actual, expected, tolerance: float) -> None:
    actual = tuple(actual)
    assert len(actual) == len(expected), f"{actual!r} != {expected!r}"
    for got, want in zip(actual, expected, strict=True):
        assert abs(got - want) <= tolerance, f"{actual!r} != {expected!r} within {tolerance}"


# T13.1: wilson, tolerance 1e-12.
@pytest.mark.parametrize(
    ("k", "n", "expected"),
    [
        (120, 150, (0.7288586692020037, 0.8561591841771504)),
        (0, 150, (0.0, 0.0249702443680766)),
        (150, 150, (0.9750297556319235, 1.0)),
        (75, 150, (0.42099012028854144, 0.5790098797114586)),
        (9, 14, (0.38764423103907397, 0.8365526824644587)),
    ],
)
def test_t13_1_wilson(k, n, expected):
    assert_within(wilson(k, n), expected, 1e-12)


# T13.2: mcnemar_exact, exact.
@pytest.mark.parametrize(
    ("b", "c", "expected"),
    [
        (10, 3, 0.09228515625),  # 189/2048
        (0, 0, 1.0),
        (5, 5, 1.0),
        (0, 6, 0.03125),  # 1/32
        (1, 9, 0.021484375),  # 11/512
        (15, 10, 0.42435622215270996),  # 1779879/4194304
    ],
)
def test_t13_2_mcnemar_exact(b, c, expected):
    assert mcnemar_exact(b, c) == expected


# T13.3: the paired bootstrap. a has 115 ones then 35 zeros (d = 3.33 points).
A_ROWS = [1] * 100 + [1] * 15 + [0] * 10 + [0] * 25
B_ROWS = [1] * 100 + [0] * 15 + [1] * 10 + [0] * 25


def test_t13_3_paired_bootstrap():
    result = paired_bootstrap(A_ROWS, B_ROWS, B=20000, seed=20261215)
    assert_within(result, (-3.3333333333333335, 10.0), 1e-12)


def test_t13_3_paired_bootstrap_of_equal_runs():
    result = paired_bootstrap(A_ROWS, list(A_ROWS), B=20000, seed=20261215)
    assert_within(result, (0.0, 0.0), 1e-12)


def test_t13_3_numpy_stream():
    """The generator of SPEC 13 gives the first row that T13.3 states."""
    rng = numpy.random.Generator(numpy.random.PCG64(20261215))
    idx = rng.integers(0, 150, size=(20000, 150))
    assert idx[0, :5].tolist() == [52, 51, 77, 15, 128]


# T13.4: verdict(bootstrap, tango), margin 10 points.
@pytest.mark.parametrize(
    ("bootstrap", "tango", "expected"),
    [
        # the data of T13.3 and T13.8
        ((-3.3333333333333335, 10.0), (-3.38288931602496, 10.24695957241197), "passes"),
        ((-3.3, 10.0), (-3.3, 10.0), "passes"),
        ((-12.0, -10.5), (-12.0, -10.5), "inferior"),
        ((-10.0, 5.0), (-10.0, 5.0), "inconclusive"),  # L is not above -10
        ((-15.0, -10.0), (-15.0, -10.0), "inconclusive"),  # U is not below -10
        ((-9.99, 0.0), (-9.99, 0.0), "passes"),
        ((-9.0, 5.0), (-10.0, 5.0), "inconclusive"),  # Tango's L is not above -10
        ((-10.0, 5.0), (-9.0, 5.0), "inconclusive"),  # the bootstrap's L is not above -10
        ((-15.0, -10.5), (-15.0, -10.0), "inconclusive"),  # Tango's U is not below -10
        ((-15.0, -10.0), (-15.0, -10.5), "inconclusive"),  # the bootstrap's U is not below -10
    ],
)
def test_t13_4_verdict(bootstrap, tango, expected):
    assert verdict(bootstrap, tango) == expected


# T13.5: impute, in the main comparison. Side "a" is nemotron-off, side "b" haiku-1.
RULES = ("primary", "favour_nemotron", "refusals_count")

SIDE_A = [("answered", "correct"), ("answered", "incorrect"), ("error", None), ("no_answer", None)]
SIDE_B = [("answered", "correct"), ("refused", None), ("not_run", None), ("answered", "declined")]


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        ("primary", [1, 0, 0, 0]),
        ("favour_nemotron", [1, 0, 1, 1]),
        ("refusals_count", [1, 0, 0, 0]),  # as primary for nemotron-off rows
    ],
)
def test_t13_5_impute_example_side_a(rule, expected):
    assert impute(SIDE_A, "a", rule) == (expected, {"error": 1, "no_answer": 1})


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        ("primary", [1, 1, 1, 0]),
        ("favour_nemotron", [1, 0, 0, 0]),
        ("refusals_count", [1, 0, 1, 0]),
    ],
)
def test_t13_5_impute_example_side_b(rule, expected):
    # The counts are the same under every rule.
    assert impute(SIDE_B, "b", rule) == (expected, {"refused": 1, "not_run": 1})


def test_t13_5_impute_default_rule_is_primary():
    for rows, side in ((SIDE_A, "a"), (SIDE_B, "b")):
        assert impute(rows, side) == impute(rows, side, "primary")


def test_t13_5_impute_an_ungraded_row():
    """The kind of an answered row labelled ungraded is "ungraded" (SPEC 23.1)."""
    assert impute([("answered", "ungraded")], "b") == ([1], {"ungraded": 1})


# Each row with no usable grade: (side, row, value under each rule of RULES, in order).
IMPUTED_ROWS = [
    ("a", ("error", None), (0, 1, 0)),
    ("a", ("no_answer", None), (0, 1, 0)),
    ("a", ("not_run", None), (0, 1, 0)),
    ("a", ("answered", "ungraded"), (0, 1, 0)),
    ("b", ("error", None), (1, 0, 1)),
    ("b", ("not_run", None), (1, 0, 1)),
    ("b", ("answered", "ungraded"), (1, 0, 1)),
    ("b", ("refused", None), (1, 0, 0)),
    ("b", ("no_answer", None), (1, 0, 0)),
]


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize(
    ("side", "row", "by_rule"),
    IMPUTED_ROWS,
    ids=[f"{side}-{row[0]}-{row[1]}" for side, row, _ in IMPUTED_ROWS],
)
def test_t13_5_impute_each_kind_of_row(side, row, by_rule, rule):
    # The kind is the row's status, or "ungraded" for an answered row labelled ungraded.
    kind = "ungraded" if row == ("answered", "ungraded") else row[0]
    assert impute([row], side, rule) == ([by_rule[RULES.index(rule)]], {kind: 1})


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("side", ["a", "b"])
def test_t13_5_impute_graded_rows(side, rule):
    # Graded rows are not imputed and not counted: three graded rows give {}.
    rows = [("answered", "correct"), ("answered", "incorrect"), ("answered", "declined")]
    assert impute(rows, side, rule) == ([1, 0, 0], {})


# Rows of nemotron-off with two of one kind: each kind maps to its number of rows, and only
# the kinds that occur are keys, under every rule (SPEC 23.1).
MIXED_A = [("error", None), ("error", None), ("answered", "ungraded"), ("answered", "correct")]


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        ("primary", [0, 0, 0, 1]),
        ("favour_nemotron", [1, 1, 1, 1]),
        ("refusals_count", [0, 0, 0, 1]),  # as primary for nemotron-off rows
    ],
)
def test_t13_5_impute_counts_each_kind(rule, expected):
    assert impute(MIXED_A, "a", rule) == (expected, {"error": 2, "ungraded": 1})


@pytest.mark.parametrize("rule", RULES)
def test_t13_5_impute_raises_for_a_refused_row_of_side_a(rule):
    # nemotron-off rows are never refused, so the table has no rule for one (SPEC 13).
    with pytest.raises(ValueError):
        impute([("refused", None)], "a", rule)


def test_t13_6_flips():
    assert flips([True, True, False, False], [True, False, True, False]) == 2


# T13.7: failed_run on 150 rows; more than 5 error, not_run or ungraded rows fail the run.
GOOD = ("answered", "correct")
ERROR = ("error", None)
NOT_RUN = ("not_run", None)
UNGRADED = ("answered", "ungraded")
FIVE_MIXED = [ERROR, ERROR, NOT_RUN, NOT_RUN, UNGRADED]


def run_of_150(*rows):
    return list(rows) + [GOOD] * (150 - len(rows))


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        (run_of_150(*FIVE_MIXED), False),
        (run_of_150(*FIVE_MIXED, ERROR), True),
        (run_of_150(*FIVE_MIXED, ("refused", None), ("no_answer", None)), False),
        (run_of_150(*[ERROR] * 5), False),
        (run_of_150(*[ERROR] * 6), True),
        (run_of_150(*[NOT_RUN] * 5), False),
        (run_of_150(*[NOT_RUN] * 6), True),
        (run_of_150(*[UNGRADED] * 5), False),
        (run_of_150(*[UNGRADED] * 6), True),
    ],
    ids=[
        "five-mixed",
        "six-mixed",
        "five-plus-refused-and-no-answer",
        "five-error",
        "six-error",
        "five-not-run",
        "six-not-run",
        "five-ungraded",
        "six-ungraded",
    ],
)
def test_t13_7_failed_run(rows, expected):
    assert len(rows) == 150
    assert failed_run(rows) is expected


# T13.8: tango_interval(n10, n01, n=150) in points, tolerance 1e-9.
TANGO = [
    (15, 10, (-3.38288931602496, 10.24695957241197)),
    (20, 35, (-19.59821995844900, -0.31683259632268)),
    (0, 0, (-2.49702443680766, 2.49702443680766)),
    (10, 25, (-17.89476096600437, -2.38257129762680)),
]


def tango_score(delta: float, n10: int, n01: int, n: int) -> float:
    """Z(delta) of SPEC 13, with delta a fraction."""
    k2 = 2 * n
    k1 = -(n10 + n01) + delta * (2 * n - n10 + n01)
    k0 = -n01 * delta * (1 - delta)
    q = (math.sqrt(k1 * k1 - 4 * k2 * k0) - k1) / (2 * k2)
    return (n10 - n01 - n * delta) / math.sqrt(n * (2 * q + delta * (1 - delta)))


@pytest.mark.parametrize(("n10", "n01", "expected"), TANGO)
def test_t13_8_tango_interval(n10, n01, expected):
    assert_within(tango_interval(n10, n01, n=150), expected, 1e-9)


def test_t13_8_tango_interval_without_discordant_pairs():
    bound = 100 * Z**2 / (150 + Z**2)  # +-100 z^2 / (150 + z^2)
    assert_within(tango_interval(0, 0, n=150), (-bound, bound), 1e-9)


@pytest.mark.parametrize(("n10", "n01", "expected"), TANGO)
def test_t13_8_score_at_each_bound(n10, n01, expected):
    low, high = tango_interval(n10, n01, n=150)
    assert abs(tango_score(low / 100, n10, n01, 150) - Z) <= 1e-9
    assert abs(tango_score(high / 100, n10, n01, 150) + Z) <= 1e-9


# T13.9: final_verdict. Each check's (d, L, U) in points comes from T13.11; None: no items.
CHECK_45_50 = (-8.03921568627451, -19.5135024757651, 2.03891061881234)
CHECK_40_47 = (-12.156862745098039, -26.0326455663488, 1.63587059816530)
CHECK_14_20 = (-28.5714285714286, -50.2217968009376, -4.46477505665562)
CHECK_20_14 = (28.5714285714286, 4.46477505665562, 50.2217968009376)
CHECK_17_19 = (-9.52380952380952, -31.5748727914623, 12.9593065633277)

FINAL_VERDICTS = [
    ("passes", "passes", (5, 0), (CHECK_45_50, CHECK_17_19), True, ("passes", False, ())),
    ("passes", "passes", (6, 0), (CHECK_45_50, CHECK_17_19), True, ("no verdict", False, ())),
    # nothing is disclosed with no verdict
    ("passes", "passes", (0, 6), (CHECK_40_47, None), False, ("no verdict", False, ())),
    # |d| is more than 10 points, but the interval includes 0
    (
        "passes",
        "passes",
        (0, 0),
        (CHECK_40_47, None),
        False,
        ("passes", True, ("numeric_checker",)),
    ),
    (
        "passes",
        "passes",
        (0, 0),
        (CHECK_45_50, CHECK_14_20),
        True,
        ("inconclusive (grader)", False, ()),
    ),
    (
        "passes",
        "passes",
        (0, 0),
        (CHECK_40_47, CHECK_14_20),
        True,
        ("inconclusive (grader)", False, ("numeric_checker",)),
    ),
    # never provisional
    (
        "passes",
        "passes",
        (0, 0),
        (CHECK_20_14, None),
        False,
        ("inconclusive (grader)", False, ()),
    ),
    # an interval that ends at 0 includes it
    (
        "passes",
        "passes",
        (0, 0),
        ((-15.0, -30.0, 0.0), (15.0, 0.0, 30.0)),
        True,
        ("passes", False, ("numeric_checker", "blind")),
    ),
    ("inferior", "inferior", (0, 0), (CHECK_45_50, None), False, ("inferior", True, ())),
    ("inferior", "inconclusive", (0, 0), (CHECK_45_50, None), False, ("inconclusive", True, ())),
    (
        "inferior",
        "inconclusive",
        (0, 0),
        (CHECK_45_50, CHECK_17_19),
        True,
        ("inconclusive", False, ()),
    ),
    ("inferior", "passes", (0, 0), (CHECK_45_50, CHECK_17_19), True, ("inconclusive", False, ())),
    # only the primary verdict can give passes
    (
        "inconclusive",
        "passes",
        (0, 0),
        (CHECK_45_50, CHECK_17_19),
        True,
        ("inconclusive", False, ()),
    ),
    # this rule comes first
    ("passes", "passes", (6, 0), (CHECK_20_14, None), False, ("no verdict", False, ())),
]


@pytest.mark.parametrize(
    ("primary", "favouring", "failed", "agreement", "blind_labels", "expected"),
    FINAL_VERDICTS,
    ids=[f"row{i}" for i in range(1, len(FINAL_VERDICTS) + 1)],
)
def test_t13_9_final_verdict(primary, favouring, failed, agreement, blind_labels, expected):
    result = final_verdict(
        primary=primary,
        favouring_nemotron=favouring,
        failed=failed,
        agreement=agreement,
        blind_labels=blind_labels,
    )
    assert result == FinalVerdict(*expected)


def test_t13_10_checker_labels():
    grader = {"q1": "correct", "q2": "incorrect", "q3": "correct", "q4": "declined"}
    checker = {"q1": "incorrect", "q2": "unparsed", "q3": "correct"}
    assert checker_labels(grader, checker) == {
        "q1": "incorrect",
        "q2": "incorrect",
        "q3": "correct",
        "q4": "declined",
    }


# T13.11: agreement_difference(k_a, n_a, k_b, n_b), the grader rule, tolerance 1e-9.
AGREEMENT = [
    (45, 50, 50, 51, CHECK_45_50, False),
    (40, 50, 47, 51, CHECK_40_47, False),  # includes 0, though |d| is more than 10
    (14, 21, 20, 21, CHECK_14_20, True),
    (20, 21, 14, 21, CHECK_20_14, True),
    (17, 21, 19, 21, CHECK_17_19, False),
]


@pytest.mark.parametrize(("k_a", "n_a", "k_b", "n_b", "expected", "excludes_zero"), AGREEMENT)
def test_t13_11_agreement_difference(k_a, n_a, k_b, n_b, expected, excludes_zero):
    d, low, high = agreement_difference(k_a, n_a, k_b, n_b)
    assert_within((d, low, high), expected, 1e-9)
    assert abs(d - 100 * (k_a / n_a - k_b / n_b)) <= 1e-9
    assert (low > 0 or high < 0) is excludes_zero


# T13.12 and T13.13: points and verdict_text of filings.summary (SPEC 13, Wording; 23.1).
# Each test imports them itself, so that a missing name or another signature fails these
# tests alone, not the module.


@pytest.mark.parametrize(
    ("x", "expected"),
    [
        (-0.04, "0.0"),
        (-0.0, "0.0"),
        (0.04, "0.0"),
        (-0.06, "-0.1"),
        (-3.38288931602496, "-3.4"),
        (10.24695957241197, "10.2"),
    ],
    ids=["-0.04", "-0.0", "0.04", "-0.06", "-3.38288931602496", "10.24695957241197"],
)
def test_t13_12_points(x, expected):
    from filings.summary import points

    # format(x, ".1f"), except that what it writes as -0.0 is written 0.0, never -0.0.
    assert points(x) == expected


# T13.13: the arguments of the cases. Each interval argument is a (bootstrap, Tango) pair of
# (L, U) in points.
PAIR_P = ((-3.3333333333333335, 10.0), (-3.38288931602496, 10.24695957241197))  # passes
# T17.6's pairings of the numeric checker under the primary imputation (I), of the primary
# imputation (J) and of the one favouring Nemotron (K): I and J inferior, K inconclusive.
PAIR_I = ((-32.666666666666664, -15.333333333333334), (-32.71965434237537, -15.35281805379686))
PAIR_J = ((-27.333333333333332, -11.333333333333334), (-27.76168740115337, -11.13632035639141))
PAIR_K = ((-22.666666666666668, -7.333333333333333), (-22.70280605089480, -6.98053345128975))
PAIR_M = ((-12.0, -0.04), (-12.3, 0.04))  # inconclusive; its upper bounds are written 0.0

# Each check is (d, L, U) in points: C1 to C5 are the rows of T13.11, in its order; C6 and C7
# end at 0, and so include it (T13.9); C8 is T17.6's numeric check.
C1, C2, C3, C4, C5 = CHECK_45_50, CHECK_40_47, CHECK_14_20, CHECK_20_14, CHECK_17_19
C6 = (-15.0, -30.0, 0.0)
C7 = (15.0, 0.0, 30.0)
C8 = (-15.0, -38.02896402439600, 9.39194868226772)

# The texts as TESTING writes them: the bounds and d with the ASCII "-", the "−10" of the
# wording with U+2212 ("−"), and the apostrophes U+0027.
VERDICT_TEXT_CASES = [
    pytest.param(
        FinalVerdict("passes", False, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C1, C5),
        (),
        (),
        "Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, "
        "reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less "
        "accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 "
        "output tokens). 95 % intervals of the difference: [-3.3, 10.0] points (bootstrap), "
        "[-3.4, 10.2] points (Tango).",
        id="case1",
    ),
    pytest.param(
        FinalVerdict("passes", True, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C1, None),
        (),
        (),
        "Provisional: grader not validated on non-numeric questions. Non-inferior within 10 "
        "points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 "
        "output tokens) on one L4 is at most 10 points less accurate than Claude Haiku 5.5 "
        "(adaptive thinking at effort medium, at most 16,384 output tokens). 95 % intervals of "
        "the difference: [-3.3, 10.0] points (bootstrap), [-3.4, 10.2] points (Tango).",
        id="case2",
    ),
    pytest.param(
        FinalVerdict("passes", False, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C1, C5),
        (),
        ("nemotron-off-repeat", "haiku-1-repeat"),
        "Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, "
        "reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less "
        "accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 "
        "output tokens). 95 % intervals of the difference: [-3.3, 10.0] points (bootstrap), "
        "[-3.4, 10.2] points (Tango) (from the repeat run nemotron-off-repeat) (from the repeat "
        "run haiku-1-repeat).",
        id="case3",
    ),
    pytest.param(
        FinalVerdict("passes", False, ("numeric_checker", "blind")),
        "passes",
        PAIR_P,
        PAIR_P,
        (C6, C7),
        (),
        (),
        "Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, "
        "reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less "
        "accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 "
        "output tokens). 95 % intervals of the difference: [-3.3, 10.0] points (bootstrap), "
        "[-3.4, 10.2] points (Tango). The grader's agreement with the numeric checker differs by "
        "-15.0 points between the two configurations; its 95 % interval, [-30.0, 0.0] points, "
        "includes 0. The grader's agreement with the owner's labels differs by 15.0 points "
        "between the two configurations; its 95 % interval, [0.0, 30.0] points, includes 0.",
        id="case4",
    ),
    pytest.param(
        FinalVerdict("inferior", False, ()),
        "inferior",
        PAIR_I,
        PAIR_J,
        (C1, C5),
        (),
        (),
        "Nemotron is worse by more than 10 points: on these 150 questions, Nemotron Nano 9B v2 "
        "(FP8, reasoning off, at most 2,048 output tokens) on one L4 is less accurate than "
        "Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) by "
        "more than the margin, also when every missing answer counts in Nemotron's favour. 95 % "
        "intervals of the difference: [-32.7, -15.3] points (bootstrap), [-32.7, -15.4] points "
        "(Tango); with missing answers in Nemotron's favour, [-27.3, -11.3] and [-27.8, -11.1] "
        "points.",
        id="case5",
    ),
    pytest.param(
        FinalVerdict("inferior", True, ()),
        "inferior",
        PAIR_I,
        PAIR_J,
        (C1, None),
        (),
        ("haiku-1-repeat",),
        "Provisional: grader not validated on non-numeric questions. Nemotron is worse by more "
        "than 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at "
        "most 2,048 output tokens) on one L4 is less accurate than Claude Haiku 5.5 (adaptive "
        "thinking at effort medium, at most 16,384 output tokens) by more than the margin, also "
        "when every missing answer counts in Nemotron's favour. 95 % intervals of the "
        "difference: [-32.7, -15.3] points (bootstrap), [-32.7, -15.4] points (Tango); with "
        "missing answers in Nemotron's favour, [-27.3, -11.3] and [-27.8, -11.1] points (from "
        "the repeat run haiku-1-repeat).",
        id="case6",
    ),
    pytest.param(
        FinalVerdict("inconclusive", False, ()),
        "inconclusive",
        PAIR_M,
        PAIR_P,
        (C1, C5),
        (),
        (),
        "Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) "
        "on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 "
        "output tokens) on these 150 questions, the 95 % intervals of the difference, [-12.0, "
        "0.0] points (bootstrap) and [-12.3, 0.0] points (Tango), do not both lie above −10 "
        "or both below it.",
        id="case7",
    ),
    pytest.param(
        FinalVerdict("inconclusive", True, ("numeric_checker",)),
        "inconclusive",
        PAIR_M,
        PAIR_P,
        (C2, None),
        (),
        ("nemotron-off-repeat",),
        "Provisional: grader not validated on non-numeric questions. Inconclusive: for Nemotron "
        "Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude "
        "Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these "
        "150 questions, the 95 % intervals of the difference, [-12.0, 0.0] points (bootstrap) "
        "and [-12.3, 0.0] points (Tango), do not both lie above −10 or both below it (from "
        "the repeat run nemotron-off-repeat). The grader's agreement with the numeric checker "
        "differs by -12.2 points between the two configurations; its 95 % interval, [-26.0, 1.6] "
        "points, includes 0.",
        id="case8",
    ),
    pytest.param(
        FinalVerdict("inconclusive", False, ()),
        "inferior",
        PAIR_J,
        PAIR_K,
        (C1, C5),
        (),
        (),
        "Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) "
        "on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 "
        "output tokens) on these 150 questions, the 95 % intervals of the difference lie below "
        "−10 when missing answers count against Nemotron ([-27.3, -11.3] and [-27.8, -11.1] "
        "points), but not when they count in its favour ([-22.7, -7.3] and [-22.7, -7.0] points).",
        id="case9",
    ),
    pytest.param(
        FinalVerdict("inconclusive", True, ("numeric_checker",)),
        "inferior",
        PAIR_J,
        PAIR_K,
        (C8, None),
        (),
        ("haiku-1-repeat",),
        "Provisional: grader not validated on non-numeric questions. Inconclusive: for Nemotron "
        "Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude "
        "Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these "
        "150 questions, the 95 % intervals of the difference lie below −10 when missing "
        "answers count against Nemotron ([-27.3, -11.3] and [-27.8, -11.1] points), but not when "
        "they count in its favour ([-22.7, -7.3] and [-22.7, -7.0] points) (from the repeat run "
        "haiku-1-repeat). The grader's agreement with the numeric checker differs by -15.0 "
        "points between the two configurations; its 95 % interval, [-38.0, 9.4] points, includes "
        "0.",
        id="case10",
    ),
    pytest.param(
        FinalVerdict("inconclusive (grader)", False, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C1, C3),
        (),
        (),
        "Inconclusive (grader): the grader's agreement with the owner's labels differs by -28.6 "
        "points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) "
        "and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output "
        "tokens); its 95 % interval, [-50.2, -4.5] points, excludes 0.",
        id="case11",
    ),
    pytest.param(
        FinalVerdict("inconclusive (grader)", False, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C4, C3),
        (),
        (),
        "Inconclusive (grader): the grader's agreement with the numeric checker differs by 28.6 "
        "points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) "
        "and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output "
        "tokens); its 95 % interval, [4.5, 50.2] points, excludes 0.",
        id="case12",
    ),
    pytest.param(
        FinalVerdict("inconclusive (grader)", False, ("numeric_checker",)),
        "passes",
        PAIR_P,
        PAIR_P,
        (C2, C3),
        (),
        ("haiku-1-repeat",),
        "Inconclusive (grader): the grader's agreement with the owner's labels differs by -28.6 "
        "points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) "
        "and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output "
        "tokens); its 95 % interval, [-50.2, -4.5] points, excludes 0 (from the repeat run "
        "haiku-1-repeat). The grader's agreement with the numeric checker differs by -12.2 "
        "points between the two configurations; its 95 % interval, [-26.0, 1.6] points, includes "
        "0.",
        id="case13",
    ),
    pytest.param(
        FinalVerdict("no verdict", False, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C3, None),
        (("haiku-1", 6, False),),
        (),
        "No verdict: haiku-1 has 6 rows that are errors, not run or ungraded, more than the 5 "
        "allowed.",
        id="case14",
    ),
    pytest.param(
        FinalVerdict("no verdict", False, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C1, None),
        (("nemotron-off", 9, True),),
        ("nemotron-off-repeat",),
        "No verdict: nemotron-off has 9 rows that are errors, not run or ungraded, more than the "
        "5 allowed, and so does its repeat.",
        id="case15",
    ),
    pytest.param(
        FinalVerdict("no verdict", False, ()),
        "passes",
        PAIR_P,
        PAIR_P,
        (C1, C5),
        (("nemotron-off", 6, False), ("haiku-1", 7, True)),
        ("haiku-1-repeat",),
        "No verdict: nemotron-off has 6 rows that are errors, not run or ungraded, more than the "
        "5 allowed; haiku-1 has 7 rows that are errors, not run or ungraded, more than the 5 "
        "allowed, and so does its repeat.",
        id="case16",
    ),
]


@pytest.mark.parametrize(
    (
        "final",
        "primary_verdict",
        "primary",
        "favouring_nemotron",
        "agreement",
        "failed",
        "repeats",
        "text",
    ),
    VERDICT_TEXT_CASES,
)
def test_t13_13_verdict_text(
    final, primary_verdict, primary, favouring_nemotron, agreement, failed, repeats, text
):
    from filings.summary import verdict_text

    # The signature of SPEC 23.1, with n, margin and max_failed left at 150, 10.0 and 5.
    result = verdict_text(
        final=final,
        primary_verdict=primary_verdict,
        primary=primary,
        favouring_nemotron=favouring_nemotron,
        agreement=agreement,
        failed=failed,
        repeats=repeats,
    )
    assert result == text
