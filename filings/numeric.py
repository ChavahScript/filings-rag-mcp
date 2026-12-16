"""The numeric checker (SPEC 11.2, 16, 23.1).

`python -m filings.numeric`, run from the repository root, labels every answer row of the
`single` and `shared` runs on the 52 single-number questions, next to the grader's label of
the same row.
"""

from __future__ import annotations

import argparse
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from filings.answer import final_answer, is_declined
from filings.backoff import utc_now
from filings.config import load_eval
from filings.files import read_jsonl, write_json, write_jsonl
from filings.freeze import gate, load_test_questions
from filings.meta import run_meta

log = logging.getLogger(__name__)

# SPEC 11.2: the reference answers, stripped, that pick the 52 questions.
NUMBER_ANSWER = re.compile(r"^\(?[-−]?\$?\d[\d,]*(?:\.\d+)?%?\)?$")
# The same pattern, with its parts named, for `fullmatch` on the stripped answer.
_GOLD = re.compile(
    r"(?P<open>\()?(?P<sign>[-−])?\$?(?P<digits>\d[\d,]*)(?P<frac>\.\d+)?(?P<percent>%)?"
    r"(?P<close>\))?"
)
_QUESTION_SCALE = re.compile(r"\bin\s+USD\s+(thousands?|millions?|billions?)\b", re.IGNORECASE)
_QUESTION_SCALES = {"thousand": 10**3, "million": 10**6, "billion": 10**9}
# SPEC 11.2: a word of F that is a number, with the parts it names (s1, s2, num, frac, suf),
# and the parentheses and the dollar sign named too.
_NUMBER = re.compile(
    r"(?P<open>\()?(?P<s1>[-−])?(?P<dollar>\$)?(?P<s2>[-−])?"
    r"(?P<num>\d{1,3}(?:,\d{3})+|\d+)(?P<frac>\.\d+)?(?P<suf>%|bn)?(?P<close>\))?",
    re.IGNORECASE,
)
# SPEC 11.2: stripped from both ends of a word, and also from its end.
_STRIP_BOTH = "\"'*_“”‘’"
_STRIP_END = ".,;:!?"
# SPEC 11.2: the scale words, as powers of ten, and the words that make a percent.
_SCALE_WORDS = {
    "thousand": 3,
    "thousands": 3,
    "million": 6,
    "millions": 6,
    "billion": 9,
    "billions": 9,
    "bn": 9,
    "trillion": 12,
    "trillions": 12,
}
_PERCENT_WORDS = ("%", "percent")
GRADED_LABELS = ("correct", "incorrect", "declined")
SETTINGS = ("single", "shared")
ANSWERS = Path("results/answers")
GRADER_FILE = Path("results/grades/grader.jsonl")
NUMERIC_FILE = Path("results/grades/numeric.jsonl")
NUMERIC_META = Path("results/grades/numeric-meta.json")


def is_number_answer(answer: str) -> bool:
    """True when the reference answer, stripped, is a single number (SPEC 11.2)."""
    return NUMBER_ANSWER.match(answer.strip()) is not None


@dataclass(frozen=True)
class GoldNumber:
    value: float
    decimals: int
    percent: bool
    negative: bool


def parse_gold(answer: str) -> GoldNumber | None:
    """The gold number of a reference answer, or None when it is not a single number.

    The sign is negative if the answer starts with - or −, or is in parentheses; % makes it
    a percent; the value is the digits without commas, signed and before the question's
    scale, and `decimals` the number of digits after the decimal point (SPEC 11.2).
    """
    text = answer.strip()
    match = _GOLD.fullmatch(text)
    if match is None:
        return None
    negative = text.startswith(("-", "−")) or (text.startswith("(") and text.endswith(")"))
    frac = match["frac"] or ""
    magnitude = float(match["digits"].replace(",", "") + frac)
    return GoldNumber(
        value=-magnitude if negative else magnitude,
        decimals=len(frac) - 1 if frac else 0,
        percent=match["percent"] is not None,
        negative=negative,
    )


def question_scale(question: str) -> int:
    """S: 10^3, 10^6 or 10^9 for `in USD thousands`, `millions` or `billions` (singular too,
    case ignored), else 1 (SPEC 11.2)."""
    match = _QUESTION_SCALE.search(question)
    if match is None:
        return 1
    return _QUESTION_SCALES[match.group(1).lower().removesuffix("s")]


@dataclass(frozen=True)
class CandidateNumber:
    value: float
    percent: bool
    scale_word: bool


def _strip_word(word: str) -> str:
    """A word of F without the quotes, *, _ at both ends and . , ; : ! ? at its end."""
    return word.lstrip(_STRIP_BOTH).rstrip(_STRIP_BOTH + _STRIP_END)


def candidate_number(final: str) -> CandidateNumber | None:
    """The first number of F that is not a bare year, or None (SPEC 11.2).

    F is split at whitespace into words, each stripped. A number's scale is its suffix (%
    or bn) or, without one, the next word when that is `%`, `percent`, thousand(s),
    million(s), billion(s), bn or trillion(s). Its value is sign × num.frac × the scale's
    multiplier; % and percent make it a percent instead.
    """
    words = [_strip_word(word) for word in final.split()]
    for i, word in enumerate(words):
        match = _NUMBER.fullmatch(word)
        if match is None or (match["open"] is None) != (match["close"] is None):
            continue
        suffix = (match["suf"] or "").lower()
        following = words[i + 1].lower() if i + 1 < len(words) else ""
        scale = suffix or (
            following if following in _SCALE_WORDS or following in _PERCENT_WORDS else ""
        )
        num, frac = match["num"], match["frac"] or ""
        signed = match["s1"] is not None or match["s2"] is not None
        bare_year = (
            not frac
            and "," not in num
            and not signed
            and match["dollar"] is None
            and not scale
            and len(num.lstrip("0")) == 4  # no int() of a very long run of digits
            and 1900 <= int(num) <= 2100
        )
        if bare_year:
            continue
        percent = scale in _PERCENT_WORDS
        exponent = _SCALE_WORDS.get(scale, 0)
        magnitude = float(f"{num.replace(',', '')}{frac}e{exponent}")
        negative = signed or match["open"] is not None
        return CandidateNumber(
            value=-magnitude if negative else magnitude,
            percent=percent,
            scale_word=exponent > 0,
        )
    return None


def check(final: str | None, gold: GoldNumber, scale: int) -> str:
    """The checker's label of a final answer F: `correct`, `incorrect`, `declined` or
    `unparsed` (SPEC 11.2).

    G = the signed gold value × S, with S = `scale`, or 1 for a percent gold. The values
    tried are v with a scale word or as a percent, else v and v × S; and, when exactly one
    of gold and candidate is a percent, also 100 · x and x / 100 for each. F is correct if
    any is within max(0.5 × 10^(−d) × S, 0.01 × |G|) of G.
    """
    if final is None:
        return "unparsed"
    if is_declined(final):
        return "declined"
    candidate = candidate_number(final)
    if candidate is None:
        return "unparsed"
    s = 1 if gold.percent else scale
    g = gold.value * s
    if candidate.scale_word or candidate.percent:
        tried = [candidate.value]
    else:
        tried = [candidate.value, candidate.value * s]
    if candidate.percent != gold.percent:
        tried = [y for x in tried for y in (x, 100 * x, x / 100)]
    tolerance = max(0.5 * 10.0**-gold.decimals * s, 0.01 * abs(g))
    return "correct" if any(abs(x - g) <= tolerance for x in tried) else "incorrect"


def _grader_labels(path: Path) -> dict[tuple[str, str, str], str]:
    """The grader's label of each row of grader.jsonl, by (setting, run, id)."""
    return {(row["setting"], row["run"], row["id"]): row["label"] for row in read_jsonl(path)}


def _numeric_rows(
    setting: str,
    run: str,
    answers: list[dict],
    questions: dict,
    grader: dict[tuple[str, str, str], str],
) -> list[dict]:
    """The numeric rows of SPEC 16 of one run: one per answer row on a number question.

    `questions` maps the id of each number question to its `Question`.
    """
    rows = []
    seen: set[str] = set()
    for answer in answers:
        qid = answer["id"]
        if qid in seen:
            raise ValueError(f"{setting}/{run}: {qid} has two answer rows")
        seen.add(qid)
        question = questions.get(qid)
        if question is None:
            continue
        visible = answer["visible_answer"]
        final = final_answer(visible) if visible is not None else None
        label = check(final, parse_gold(question.answer), question_scale(question.question))
        candidate = candidate_number(final) if label in ("correct", "incorrect") else None
        grader_label = grader.get((setting, run, qid))
        both = label in GRADED_LABELS and grader_label in GRADED_LABELS
        rows.append(
            {
                "setting": setting,
                "run": run,
                "id": qid,
                "label": label,
                "candidate": candidate.value if candidate is not None else None,
                "percent": candidate.percent if candidate is not None else None,
                "grader_label": grader_label,
                "agree": label == grader_label if both else None,
            }
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    """`python -m filings.numeric`: no arguments (SPEC 11.2, 16, 23.1).

    It calls the gate first, before it opens any other file (SPEC 14), then loads the
    questions through `load_test_questions`, reads the answer rows of every run of `single`
    and `shared` and results/grades/grader.jsonl, and writes results/grades/numeric.jsonl,
    sorted by (setting, run, id), and numeric-meta.json.
    """
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.numeric",
        description="Label the answers to the single-number questions with the numeric "
        "checker (SPEC 11.2).",
    )
    parser.parse_args(argv)
    started = utc_now()
    repo = Path.cwd()
    gate(repo)
    dataset = repo / load_eval()["sources"]["dataset_file"]
    questions, gate_info = load_test_questions(repo, dataset)
    numbers = {q.id: q for q in questions if is_number_answer(q.answer)}
    log.info("%d of %d questions have a single-number answer", len(numbers), len(questions))
    grader = _grader_labels(repo / GRADER_FILE)
    rows: list[dict] = []
    for setting in SETTINGS:
        for path in sorted((repo / ANSWERS / setting).glob("*.jsonl")):
            run = path.stem
            run_rows = _numeric_rows(setting, run, read_jsonl(path), numbers, grader)
            correct = sum(1 for row in run_rows if row["label"] == "correct")
            log.info("%s/%s: %d rows checked, %d correct", setting, run, len(run_rows), correct)
            rows += run_rows
    rows.sort(key=lambda row: (row["setting"], row["run"], row["id"]))
    write_jsonl(repo / NUMERIC_FILE, rows)
    write_json(repo / NUMERIC_META, run_meta(["filings.numeric"], gate_info, started, utc_now()))
    log.info("wrote %s: %d rows", NUMERIC_FILE, len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
