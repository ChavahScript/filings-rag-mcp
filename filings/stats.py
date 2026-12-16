"""Statistics and the decision rule (SPEC 13, 23.1).

Differences of accuracies and of agreements are in points: 100 times the difference of the
two fractions.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy

Z95 = 1.959963984540054

VERDICTS = ("passes", "inferior", "inconclusive")
IMPUTATION_RULES = ("primary", "favour_nemotron", "refusals_count")
GRADED_LABELS = ("correct", "incorrect", "declined")
STATUSES = ("answered", "refused", "no_answer", "error", "not_run")
# SPEC 13, "Failed main run": the kinds of row that count against a run.
FAILED_KINDS = ("error", "not_run", "ungraded")
# SPEC 13, the imputation table: the value of a row with no usable grade, by side, kind and
# rule. Side "a" is nemotron-off, side "b" haiku-1. Nemotron rows are never `refused`.
_IMPUTED = {
    "a": {
        kind: {"primary": 0, "favour_nemotron": 1, "refusals_count": 0}
        for kind in ("error", "no_answer", "not_run", "ungraded")
    },
    "b": {
        **{
            kind: {"primary": 1, "favour_nemotron": 0, "refusals_count": 1}
            for kind in ("error", "not_run", "ungraded")
        },
        **{
            kind: {"primary": 1, "favour_nemotron": 0, "refusals_count": 0}
            for kind in ("refused", "no_answer")
        },
    },
}
_BISECTION_TOLERANCE = 1e-12


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """The Wilson score interval of k successes in n, as fractions (SPEC 13)."""
    if n < 1 or not 0 <= k <= n:
        raise ValueError(f"no Wilson interval for {k} of {n}")
    p = k / n
    z2 = z * z
    denominator = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def mcnemar_exact(b: int, c: int) -> float:
    """p = min(1, 2 * sum_{i=0}^{min(b, c)} C(b + c, i) / 2^(b + c)), and 1 when b + c = 0
    (SPEC 13). The sum is exact; the one division rounds once."""
    if b < 0 or c < 0:
        raise ValueError(f"McNemar's counts cannot be negative: {b}, {c}")
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1))
    return min(1.0, 2 * tail / 2**n)


def _indicators(values: Sequence[int], name: str) -> numpy.ndarray:
    array = numpy.asarray(values, dtype=numpy.int64)
    if array.ndim != 1 or not numpy.isin(array, (0, 1)).all():
        raise ValueError(f"{name} must be a list of 0 and 1")
    return array


def paired_bootstrap(
    a: Sequence[int], b: Sequence[int], B: int = 100_000, seed: int = 20261215
) -> tuple[float, float]:
    """The paired bootstrap percentile interval of a - b, in points (SPEC 13).

    This is the code of SPEC 13, with 150 replaced by the number of pairs.
    """
    a = _indicators(a, "a")
    b = _indicators(b, "b")
    n = len(a)
    if n == 0 or len(b) != n:
        raise ValueError(f"the bootstrap needs two lists of one length, not {n} and {len(b)}")
    rng = numpy.random.Generator(numpy.random.PCG64(seed))
    idx = rng.integers(0, n, size=(B, n))  # one call, int64
    d_j = 100 * (a[idx].sum(axis=1) - b[idx].sum(axis=1)) / n
    low, high = numpy.quantile(d_j, [0.025, 0.975], method="linear")
    return float(low), float(high)


def _tango_score(delta: float, n10: int, n01: int, n: int) -> float:
    """Z(delta) of SPEC 13, with delta a fraction strictly between -1 and 1.

    Where rounding leaves no positive variance (next to -1 or 1), the score is taken as the
    infinity of its numerator's sign.
    """
    k2 = 2 * n
    k1 = -(n10 + n01) + delta * (2 * n - n10 + n01)
    k0 = -n01 * delta * (1 - delta)
    q = (math.sqrt(max(k1 * k1 - 4 * k2 * k0, 0.0)) - k1) / (2 * k2)
    numerator = n10 - n01 - n * delta
    variance = n * (2 * q + delta * (1 - delta))
    if variance <= 0:
        return math.copysign(math.inf, numerator) if numerator else 0.0
    return numerator / math.sqrt(variance)


def _bisect(score, target: float, low: float, high: float) -> float:
    """The delta in [low, high] where the falling `score` crosses `target`, to 1e-12.

    `score` is above `target` next to `low` and below it next to `high`; the ends themselves
    are never evaluated, since Z is not defined at -1 and 1.
    """
    while high - low > _BISECTION_TOLERANCE:
        middle = (low + high) / 2
        if score(middle) >= target:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def tango_interval(n10: int, n01: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Tango's score interval of a paired difference of proportions, in points (SPEC 13).

    n10: the pairs where only a is correct; n01: those where only b is. The interval is every
    delta with |Z(delta)| <= z; Z falls as delta rises, so the lower bound solves Z = z on
    [-1, delta_hat] and the upper Z = -z on [delta_hat, 1], each by bisection to 1e-12. A
    bound with no solution is -1 or 1. With no discordant pair it is +-z^2 / (n + z^2).
    """
    if n < 1 or n10 < 0 or n01 < 0 or n10 + n01 > n:
        raise ValueError(f"no Tango interval for n10 = {n10}, n01 = {n01}, n = {n}")
    if n10 == 0 and n01 == 0:
        bound = z * z / (n + z * z)
        return -100 * bound, 100 * bound
    delta_hat = (n10 - n01) / n

    def score(delta: float) -> float:
        return _tango_score(delta, n10, n01, n)

    lower = _bisect(score, z, -1.0, delta_hat) if delta_hat > -1 else -1.0
    upper = _bisect(score, -z, delta_hat, 1.0) if delta_hat < 1 else 1.0
    return 100 * lower, 100 * upper


def verdict(
    bootstrap: tuple[float, float], tango: tuple[float, float], margin: float = 10.0
) -> str:
    """The verdict of the two intervals (SPEC 13): `passes` if both lower bounds are above
    -margin, `inferior` if both upper bounds are below it, else `inconclusive`."""
    (low_b, high_b), (low_t, high_t) = bootstrap, tango
    if low_b > -margin and low_t > -margin:
        return "passes"
    if high_b < -margin and high_t < -margin:
        return "inferior"
    return "inconclusive"


def _kind(row: tuple[str, str | None]) -> str | None:
    """The kind of a row with no usable grade (its status, or "ungraded"), or None for a
    graded row."""
    status, label = row
    if status == "answered":
        if label in GRADED_LABELS:
            return None
        if label == "ungraded":
            return "ungraded"
        raise ValueError(f"an answered row has the label {label!r}")
    if status not in STATUSES:
        raise ValueError(f"unknown row status {status!r}")
    if label is not None:
        raise ValueError(f"a {status} row has the label {label!r}, but it is not graded")
    return status


def impute(
    rows: Sequence[tuple[str, str | None]], side: str, rule: str = "primary"
) -> tuple[list[int], dict[str, int]]:
    """The 0 or 1 of each (status, label) row of one side of the main comparison, and the
    number of rows imputed of each kind that occurs (SPEC 13, 23.1)."""
    if side not in _IMPUTED:
        raise ValueError(f"side is 'a' (nemotron-off) or 'b' (haiku-1), not {side!r}")
    if rule not in IMPUTATION_RULES:
        raise ValueError(f"rule is one of {', '.join(IMPUTATION_RULES)}, not {rule!r}")
    values: list[int] = []
    counts: dict[str, int] = {}
    for row in rows:
        kind = _kind(row)
        if kind is None:
            values.append(1 if row[1] == "correct" else 0)
            continue
        if kind not in _IMPUTED[side]:
            raise ValueError(f"side {side} has no rule for a row that is {kind}")
        values.append(_IMPUTED[side][kind][rule])
        counts[kind] = counts.get(kind, 0) + 1
    return values, counts


def failed_run(rows: Sequence[tuple[str, str | None]], max_failed: int = 5) -> bool:
    """True if more than `max_failed` rows are `error`, `not_run` or `ungraded` (SPEC 13)."""
    return sum(1 for row in rows if _kind(row) in FAILED_KINDS) > max_failed


def agreement_difference(
    agree_a: int, n_a: int, agree_b: int, n_b: int, z: float = Z95
) -> tuple[float, float, float]:
    """d, L and U in points: the Newcombe hybrid score interval (method 10) of the difference
    of two agreements, p_a - p_b, from their Wilson intervals (SPEC 13)."""
    p_a, p_b = agree_a / n_a, agree_b / n_b
    low_a, high_a = wilson(agree_a, n_a, z)
    low_b, high_b = wilson(agree_b, n_b, z)
    d = p_a - p_b
    low = d - math.sqrt((p_a - low_a) ** 2 + (high_b - p_b) ** 2)
    high = d + math.sqrt((high_a - p_a) ** 2 + (p_b - low_b) ** 2)
    return 100 * d, 100 * low, 100 * high


def checker_labels(grader: dict[str, str], checker: dict[str, str]) -> dict[str, str]:
    """The grader's labels, with the checker's in their place wherever the checker gave
    `correct`, `incorrect` or `declined`; an `unparsed` row keeps the grader's (SPEC 13)."""
    return {
        qid: checker[qid] if checker.get(qid) in GRADED_LABELS else label
        for qid, label in grader.items()
    }


@dataclass(frozen=True)
class FinalVerdict:
    verdict: str
    provisional: bool
    disclose: tuple[str, ...]


def _excludes_zero(check: tuple[float, float, float]) -> bool:
    _, low, high = check
    return low > 0 or high < 0


def final_verdict(
    primary: str,
    favouring_nemotron: str,
    failed: tuple[int, int],
    agreement: tuple[tuple[float, float, float] | None, tuple[float, float, float] | None],
    blind_labels: bool,
    max_failed: int = 5,
    disclose_points: float = 10.0,
) -> FinalVerdict:
    """The verdict reported, decided in the order of SPEC 13.

    1. `no verdict` if a run of the main comparison has more than `max_failed` failed rows;
    2. `inconclusive (grader)` if the interval of either check excludes 0;
    3. `passes` if the primary verdict passes, `inferior` if both verdicts are inferior,
       else `inconclusive`; provisional when the owner's blind labels do not exist.

    `disclose` names the checks (numeric checker, then blind labels) whose |d| is more than
    `disclose_points` while their interval includes 0; nothing with `no verdict`.
    """
    for name, value in (("primary", primary), ("favouring_nemotron", favouring_nemotron)):
        if value not in VERDICTS:
            raise ValueError(f"{name} is one of {', '.join(VERDICTS)}, not {value!r}")
    if any(count > max_failed for count in failed):
        return FinalVerdict("no verdict", False, ())
    checks = [
        (name, check)
        for name, check in zip(("numeric_checker", "blind"), agreement, strict=True)
        if check is not None
    ]
    disclose = tuple(
        name
        for name, check in checks
        if abs(check[0]) > disclose_points and not _excludes_zero(check)
    )
    if any(_excludes_zero(check) for _, check in checks):
        return FinalVerdict("inconclusive (grader)", False, disclose)
    if primary == "passes":
        result = "passes"
    elif primary == "inferior" and favouring_nemotron == "inferior":
        result = "inferior"
    else:
        result = "inconclusive"
    return FinalVerdict(result, not blind_labels, disclose)


def cohen_kappa(x: list[str], y: list[str], labels: list[str]) -> float:
    """Cohen's kappa of two raters over `labels` (SPEC 11.2).

    With n rows, a agreements and s the sum over labels of (rows x gives it) * (rows y gives
    it), kappa = (p_o - p_e) / (1 - p_e) = (n * a - s) / (n^2 - s), computed in integers and
    divided once. It is undefined, and raises ValueError, when p_e is 1.
    """
    if len(x) != len(y) or not x:
        raise ValueError(f"kappa needs two lists of one length, not {len(x)} and {len(y)}")
    index = {label: i for i, label in enumerate(labels)}
    rows = [0] * len(labels)
    columns = [0] * len(labels)
    agree = 0
    for left, right in zip(x, y, strict=True):
        for label in (left, right):
            if label not in index:
                raise ValueError(f"the label {label!r} is not one of {', '.join(labels)}")
        rows[index[left]] += 1
        columns[index[right]] += 1
        agree += left == right
    n = len(x)
    expected = sum(r * c for r, c in zip(rows, columns, strict=True))
    if expected == n * n:
        raise ValueError("kappa is undefined: both raters give every row the same one label")
    return (n * agree - expected) / (n * n - expected)


def flips(x: list[bool], y: list[bool]) -> int:
    """The number of questions whose correct or not-correct status differs (SPEC 13)."""
    if len(x) != len(y):
        raise ValueError(f"flips needs two lists of one length, not {len(x)} and {len(y)}")
    return sum(1 for left, right in zip(x, y, strict=True) if bool(left) != bool(right))
