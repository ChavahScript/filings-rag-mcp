"""results/summary.json (SPEC 12, 13, 17, 23.1).

`python -m filings.summary` takes no argument. Behind the gate, it reads the questions and the
results files of SPEC 16, and writes every reported figure with its n. README and the
website export take their figures from this file and from nothing else. A figure not
measured is null.

`build_summary` computes the content from what `read_results` has read, without I/O.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from filings.backoff import utc_now
from filings.budget import ledger_total
from filings.chunk import parse_chunk_key
from filings.config import REPEAT_SUFFIX, load_eval, run_config
from filings.cost import gpu_per_1000, per_1000
from filings.files import read_json, read_jsonl, write_json
from filings.freeze import gate, load_test_questions
from filings.meta import run_meta
from filings.metrics import citation_correct, nearest_rank
from filings.questions import Question
from filings.stats import (
    FinalVerdict,
    agreement_difference,
    checker_labels,
    cohen_kappa,
    final_verdict,
    flips,
    impute,
    mcnemar_exact,
    paired_bootstrap,
    tango_interval,
    verdict,
    wilson,
)

log = logging.getLogger(__name__)

SCHEMA = "filings-rag-mcp/summary/1"
SUMMARY_REL = "results/summary.json"
# SPEC 17: the runs, in this order; a repeat (SPEC 13) comes right after its run.
RUN_ORDER = (
    ("single", "nemotron-off"),
    ("single", "nemotron-on"),
    ("single", "nemotron-off-2"),
    ("single", "haiku-1"),
    ("single", "haiku-2"),
    ("single", "sonnet"),
    ("shared", "nemotron-off"),
    ("shared", "haiku"),
)
RETRIEVAL_SETTINGS = ("single", "shared")
MAIN_SETTING, MAIN_A, MAIN_B = "single", "nemotron-off", "haiku-1"
# SPEC 13, "Other comparisons", in its order: (setting, a, b), then the main comparison
# within each document type and question type.
OTHER_COMPARISONS = (
    ("single", "nemotron-on", "haiku-1"),
    ("single", "sonnet", "haiku-1"),
    ("single", "nemotron-on", "nemotron-off"),
    ("single", "haiku-2", "haiku-1"),
    ("single", "nemotron-off-2", "nemotron-off"),
    ("shared", "nemotron-off", "haiku"),
)
# SPEC 13: nemotron-off-2 − nemotron-off pairs two runs of one server process. It always names
# these two runs, and it is not made once nemotron-off-repeat, from another process, stands in.
SAME_PROCESS_PAIR = ("nemotron-off-2", "nemotron-off")
# The comparisons that count flips (SPEC 13, 17).
FLIPS_PAIRS = (("haiku-2", "haiku-1"), SAME_PROCESS_PAIR)

STATUSES = ("answered", "refused", "no_answer", "error", "not_run")
LABELS = ("correct", "incorrect", "declined", "ungraded")
GRADED = ("correct", "incorrect", "declined")
# The requests that succeeded (SPEC 12.4, 12.6): sent, and not ended in error.
SUCCEEDED = ("answered", "refused", "no_answer")
RECALL_KS = ("1", "3", "5", "10")
RECALL_LISTS = ("fused", "vector", "fulltext")

# SPEC 17 and 18: fixed texts of the run entries.
LATENCY_WHERE = {
    "vllm": "on the GPU host over the loopback address, {concurrency} requests in flight",
    "claude": "from the Mac over the internet to the API, {concurrency} requests in flight",
}
CLAUDE_BASIS = "list price, from the usage of every attempt, including retried attempts"
GPU_BASIS = (
    "GPU wall-clock hours × ${price} per hour (AWS price list, read {date}), GPU assumed busy "
    "the whole time, at stock clocks"
)
GPU_CLOCKS = (
    "stock: every clock lock reset before the session; the SM clocks and clock event reasons "
    "sampled during the runs are in the run meta"
)

# SPEC 18: the two configurations of the main comparison.
A_LABEL = "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens"
B_LABEL = "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens"

# SPEC 13, "Wording". {m} is the margin and {n} the number of questions; bounds are written
# to one decimal.
A_TEXT = "Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens)"
B_TEXT = "Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens)"
WORDING = {
    "passes": (
        "Non-inferior within {m} points: on these {n} questions, " + A_TEXT + " on one L4 is "
        "at most {m} points less accurate than " + B_TEXT + ". 95 % intervals of the "
        "difference: [{Lb}, {Ub}] points (bootstrap), [{Lt}, {Ut}] points (Tango)."
    ),
    "inferior": (
        "Nemotron is worse by more than {m} points: on these {n} questions, " + A_TEXT + " on "
        "one L4 is less accurate than " + B_TEXT + " by more than the margin, also when every "
        "missing answer counts in Nemotron's favour. 95 % intervals of the difference: "
        "[{Lb}, {Ub}] points (bootstrap), [{Lt}, {Ut}] points (Tango); with missing answers in "
        "Nemotron's favour, [{Lb_f}, {Ub_f}] and [{Lt_f}, {Ut_f}] points."
    ),
    "inconclusive": (
        "Inconclusive: for " + A_TEXT + " on one L4 against " + B_TEXT + " on these {n} "
        "questions, the 95 % intervals of the difference, [{Lb}, {Ub}] points (bootstrap) and "
        "[{Lt}, {Ut}] points (Tango), do not both lie above −{m} or both below it."
    ),
    "inconclusive, primary inferior": (
        "Inconclusive: for " + A_TEXT + " on one L4 against " + B_TEXT + " on these {n} "
        "questions, the 95 % intervals of the difference lie below −{m} when missing answers "
        "count against Nemotron ([{Lb}, {Ub}] and [{Lt}, {Ut}] points), but not when they count "
        "in its favour ([{Lb_f}, {Ub_f}] and [{Lt_f}, {Ut_f}] points)."
    ),
    "inconclusive (grader)": (
        "Inconclusive (grader): the grader's agreement with {check} differs by {d} points "
        "between " + A_TEXT + " and " + B_TEXT + "; its 95 % interval, [{L}, {U}] points, "
        "excludes 0."
    ),
}
# `no verdict`: one clause per failed run, nemotron-off first, joined by "; ".
NO_VERDICT = "No verdict: {clauses}."
NO_VERDICT_CLAUSE = (
    "{run} has {k} rows that are errors, not run or ungraded, more than the {max_failed} "
    "allowed{repeat}"
)
REPEAT_FAILED_TOO = ", and so does its repeat"
PROVISIONAL = "Provisional: grader not validated on non-numeric questions. "
# Just before the full stop that ends the wording, once for each repeat in use (SPEC 13).
REPEAT_ENDING = " (from the repeat run {run})"
DISCLOSED = (
    " The grader's agreement with {check} differs by {d} points between the two "
    "configurations; its 95 % interval, [{L}, {U}] points, includes 0."
)
# The two checks of the grader rule, in their order (SPEC 13, 23.1).
CHECKS = ("numeric_checker", "blind")
CHECK_NAMES = {"numeric_checker": "the numeric checker", "blind": "the owner's labels"}


# --- What the results files hold ----------------------------------------------------------


@dataclass(frozen=True)
class Run:
    """One run of `results/answers/`, its rows in the order of the question list."""

    setting: str
    name: str
    engine: str
    rows: list[dict]
    labels: list[str | None]  # the grader's label of each answered row; None otherwise
    graded: bool  # every answered row has its grade in grader.jsonl
    wall_seconds: float | None  # a GPU run: `wall_seconds` of its collected meta (SPEC 12.6)


@dataclass(frozen=True)
class Results:
    runs: list[Run]
    grades: list[dict] | None  # results/grades/grader.jsonl
    numeric: list[dict] | None  # results/grades/numeric.jsonl
    blind: dict | None  # results/grades/blind-summary.json
    repeat_grades: list[dict] | None  # results/grades/grader-repeat.jsonl
    retrieval: dict[str, dict]  # setting → `overall` of results/retrieval/<setting>-summary.json
    passages: dict[str, dict[str, dict]]  # setting → id → pages of P1 … Pn, prompt_sha256
    spend_usd: float


def _rows_in_question_order(rows: list[dict], questions: list[Question], where: str) -> list:
    by_id: dict[str, dict] = {}
    for row in rows:
        if row["id"] in by_id:
            raise ValueError(f"{where}: more than one row for {row['id']}")
        by_id[row["id"]] = row
    for question in questions:
        if question.id not in by_id:
            raise ValueError(f"{where}: no row for {question.id}")
    extra = sorted(set(by_id) - {question.id for question in questions})
    if extra:
        raise ValueError(f"{where}: {extra[0]} is not a question of the question list")
    return [by_id[question.id] for question in questions]


def _wall_seconds(path: Path, where: str) -> float | None:
    """`wall_seconds` of a GPU run's collected meta, `results/answers/<setting>/<run>-meta.json`,
    where `collect` writes it (SPEC 12.6, 16); None, with a WARNING, while it is null or
    missing. Never read from the files of the GPU session under data/runs/."""
    wall = read_json(path).get("wall_seconds") if path.is_file() else None
    if wall is None:
        log.warning("%s gives no wall_seconds: the GPU cost of the run is null", where)
    return wall


def _optional_jsonl(path: Path) -> list[dict] | None:
    return read_jsonl(path) if path.is_file() else None


def _run_names(answers: Path, setting: str, name: str) -> list[str]:
    """The run and, right after it, its repeat, as far as their answer rows exist."""
    names = [name, name + REPEAT_SUFFIX]
    return [n for n in names if (answers / setting / f"{n}.jsonl").is_file()]


def read_results(repo: Path, cfg: dict, questions: list[Question]) -> Results:
    """Everything `build_summary` needs, from the committed files under `results/` only:
    nothing under `data/runs/` (SPEC 12.6, 23.1)."""
    grades_dir = repo / "results" / "grades"
    grades = _optional_jsonl(grades_dir / "grader.jsonl")
    # SPEC 17, Errors, check 1: one row per key (SPEC 16), checked as the file is read.
    by_key: dict[tuple[str, str, str], dict] = {}
    for grade in grades or []:
        key = (grade["setting"], grade["run"], grade["id"])
        if key in by_key:
            raise ValueError(f"results/grades/grader.jsonl: more than one row for {'/'.join(key)}")
        by_key[key] = grade

    runs = []
    answers = repo / "results" / "answers"
    for setting, base in RUN_ORDER:
        for name in _run_names(answers, setting, base):
            where = f"results/answers/{setting}/{name}.jsonl"
            rows = _rows_in_question_order(
                read_jsonl(answers / setting / f"{name}.jsonl"), questions, where
            )
            labels: list[str | None] = []
            for row in rows:
                grade = (
                    by_key.get((setting, name, row["id"])) if row["status"] == "answered" else None
                )
                labels.append(grade["label"] if grade else None)
            graded = all(
                label is not None
                for row, label in zip(rows, labels, strict=True)
                if row["status"] == "answered"
            )
            engine = run_config(cfg, name)["engine"]
            wall = None
            if engine == "vllm":
                meta_rel = f"results/answers/{setting}/{name}-meta.json"
                wall = _wall_seconds(repo / meta_rel, meta_rel)
            if not graded:
                log.warning("%s/%s is not graded yet: its labels are null", setting, name)
            runs.append(Run(setting, name, engine, rows, labels, graded, wall))

    retrieval: dict[str, dict] = {}
    passages: dict[str, dict[str, dict]] = {}
    for setting in RETRIEVAL_SETTINGS:
        summary_path = repo / "results" / "retrieval" / f"{setting}-summary.json"
        if summary_path.is_file():
            retrieval[setting] = read_json(summary_path)["overall"]
        rows_path = repo / "results" / "retrieval" / f"{setting}.jsonl"
        if rows_path.is_file():
            passages[setting] = {
                row["id"]: {
                    "pages": [parse_chunk_key(key)[:2] for key, _ in row["fused"]],
                    "prompt_sha256": row["prompt_sha256"],
                }
                for row in read_jsonl(rows_path)
            }

    blind_path = grades_dir / "blind-summary.json"
    return Results(
        runs=runs,
        grades=grades,
        numeric=_optional_jsonl(grades_dir / "numeric.jsonl"),
        blind=read_json(blind_path) if blind_path.is_file() else None,
        repeat_grades=_optional_jsonl(grades_dir / "grader-repeat.jsonl"),
        retrieval=retrieval,
        passages=passages,
        spend_usd=ledger_total(repo / "results" / "spend.jsonl"),
    )


# --- Small figures ----------------------------------------------------------------------


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _accuracy_cell(correct: int | None, n: int, z: float) -> dict:
    """`value`, `ci95` (Wilson), `correct` and `n` (SPEC 17); null figures when not graded."""
    if correct is None:
        return {"value": None, "ci95": [None, None], "correct": None, "n": n}
    return {"value": correct / n, "ci95": list(wilson(correct, n, z)), "correct": correct, "n": n}


def _share(hits: int | None, n: int | None) -> dict:
    """`value`, a fraction, and `n`, its denominator; value null when n is 0 or unknown."""
    if hits is None or n is None or n == 0:
        return {"value": None, "n": n}
    return {"value": hits / n, "n": n}


def _agreement_cell(agree: int, n: int, z: float) -> dict | None:
    if n == 0:
        return None
    return {"value": agree / n, "ci95": list(wilson(agree, n, z)), "agree": agree, "n": n}


def points(x: float) -> str:
    """A d or a bound in points, as the wording of SPEC 13 writes it: `format(x, ".1f")`,
    except that "-0.0" is written "0.0" (SPEC 13, 23.1)."""
    text = format(x, ".1f")
    return "0.0" if text == "-0.0" else text


def _types(questions: list[Question], attribute: str) -> list[str]:
    return sorted({getattr(question, attribute) for question in questions})


# --- The entry of a run (SPEC 12, 17) -----------------------------------------------------


def _citation_figures(run: Run, questions: list[Question], passages: dict | None) -> dict:
    """SPEC 12.3: over the answered rows whose final answer is not declined."""
    rows = [
        (row, label, question)
        for row, label, question in zip(run.rows, run.labels, questions, strict=True)
        if row["status"] == "answered" and not row["declined"]
    ]
    no_valid = _share(sum(1 for row, _, _ in rows if not row["citations"]), len(rows))
    if passages is None:
        return {
            "citation_correct": _share(None, None),
            "no_valid_citation": no_valid,
            "citation_correct_among_correct": _share(None, None),
        }
    # SPEC 17, Errors, check 3: each such row needs a retrieval row of its id with the same
    # prompt SHA-256, so that the pages are those of the passages the answer was given.
    where = f"results/retrieval/{run.setting}.jsonl"
    correct_flags = []
    for row, label, question in rows:
        found = passages.get(row["id"])
        if found is None:
            raise ValueError(
                f"{run.setting}/{run.name}, {row['id']}: no row in {where} for this answered row"
            )
        if found["prompt_sha256"] != row["prompt_sha256"]:
            raise ValueError(
                f"{run.setting}/{run.name}, {row['id']}: the prompt SHA-256 of the answer row "
                f"differs from that of its row in {where}"
            )
        hit = citation_correct(row["citations"], found["pages"], question.gold_pages)
        correct_flags.append((hit, label))
    among = [hit for hit, label in correct_flags if label == "correct"]
    return {
        "citation_correct": _share(sum(hit for hit, _ in correct_flags), len(correct_flags)),
        "no_valid_citation": no_valid,
        "citation_correct_among_correct": (
            _share(sum(among), len(among)) if run.graded else _share(None, None)
        ),
    }


def _latency(rows: list[dict]) -> dict:
    """SPEC 12.4: p50 and p90 by nearest rank over the requests that succeeded, with n."""
    times = [
        (row["ttfa"], row["total"])
        for row in rows
        if row["status"] in SUCCEEDED and row["ttfa"] is not None and row["total"] is not None
    ]
    if not times:
        keys = ("ttfa_p50", "ttfa_p90", "total_p50", "total_p90", "n")
        return dict.fromkeys(keys)
    ttfa = [t for t, _ in times]
    total = [t for _, t in times]
    return {
        "ttfa_p50": nearest_rank(ttfa, 50),
        "ttfa_p90": nearest_rank(ttfa, 90),
        "total_p50": nearest_rank(total, 50),
        "total_p90": nearest_rank(total, 90),
        "n": len(times),
    }


def _cost(run: Run, n_questions: int, cfg: dict) -> dict:
    """SPEC 12.6: Claude's from the cost of each request that succeeded, at list price;
    Nemotron's from the GPU hours of the run."""
    if run.engine == "claude":
        costs = [
            row["cost_usd"]
            for row in run.rows
            if row["status"] in SUCCEEDED and row["cost_usd"] is not None
        ]
        listed = per_1000(costs) if costs else None
        factor = float(cfg["prices"]["batch_factor"])
        return {
            "list": listed,
            "batch": factor * listed if listed is not None else None,
            "basis": CLAUDE_BASIS,
        }
    gpu = cfg["gpu"]
    listed = None
    if run.wall_seconds is not None:
        listed = gpu_per_1000(run.wall_seconds, n_questions, float(gpu["usd_per_hour"]))
    basis = GPU_BASIS.format(price=format(gpu["usd_per_hour"], "g"), date=gpu["price_date"])
    return {"list": listed, "batch": None, "basis": basis}


def run_entry(run: Run, questions: list[Question], cfg: dict, results: Results) -> dict:
    """The entry of `runs` (SPEC 17)."""
    z = float(cfg["stats"]["z"])
    n = len(run.rows)
    label = cfg["runs"][run.name.removesuffix(REPEAT_SUFFIX)]["label"]
    status_counts = dict.fromkeys(STATUSES, 0)
    for row in run.rows:
        if row["status"] not in status_counts:
            raise ValueError(f"{run.setting}/{run.name}, {row['id']}: status {row['status']!r}")
        status_counts[row["status"]] += 1

    def correct_in(indexes: list[int]) -> int | None:
        if not run.graded:
            return None
        return sum(1 for i in indexes if run.labels[i] == "correct")

    def by(attribute: str) -> dict:
        cells = {}
        for name in _types(questions, attribute):
            indexes = [i for i, q in enumerate(questions) if getattr(q, attribute) == name]
            cells[name] = _accuracy_cell(correct_in(indexes), len(indexes), z)
        return cells

    label_counts = dict.fromkeys(LABELS)
    if run.graded:
        label_counts = {name: run.labels.count(name) for name in LABELS}
    succeeded = [row for row in run.rows if row["status"] in SUCCEEDED]
    concurrency = run_config(cfg, run.name)["concurrency"]
    entry = {
        "setting": run.setting,
        "run": run.name,
        "label": label,
        "status_counts": status_counts,
        "label_counts": label_counts,
        "accuracy": _accuracy_cell(correct_in(list(range(n))), n, z),
        "by_doc_type": by("doc_type"),
        "by_question_type": by("question_type"),
        "declined_rate": run.labels.count("declined") / n if run.graded else None,
        "refused_rate": status_counts["refused"] / n,
        **_citation_figures(run, questions, results.passages.get(run.setting)),
        "latency_s": _latency(run.rows),
        "tokens_mean": {
            "input": _mean([r["input_tokens"] for r in succeeded if r["input_tokens"] is not None]),
            "output": _mean(
                [r["output_tokens"] for r in succeeded if r["output_tokens"] is not None]
            ),
        },
        "cost_per_1000_usd": _cost(run, n, cfg),
        "latency_where": LATENCY_WHERE[run.engine].format(concurrency=concurrency),
    }
    if run.engine == "vllm":
        entry["gpu_clocks"] = GPU_CLOCKS
    return entry


# --- Comparisons (SPEC 13) ---------------------------------------------------------------


@dataclass(frozen=True)
class Intervals:
    difference: float
    bootstrap: tuple[float, float]
    tango: tuple[float, float]
    n10: int
    n01: int


def _intervals(a: list[int], b: list[int], cfg: dict) -> Intervals:
    """The difference a − b in points, with its bootstrap and Tango intervals (SPEC 13)."""
    stats, seeds = cfg["stats"], cfg["seeds"]
    n = len(a)
    n10 = sum(1 for x, y in zip(a, b, strict=True) if x == 1 and y == 0)
    n01 = sum(1 for x, y in zip(a, b, strict=True) if x == 0 and y == 1)
    return Intervals(
        difference=100 * (sum(a) - sum(b)) / n,
        bootstrap=paired_bootstrap(a, b, int(stats["bootstrap_b"]), int(seeds["bootstrap"])),
        tango=tango_interval(n10, n01, n, float(stats["z"])),
        n10=n10,
        n01=n01,
    )


def _verdict_of(intervals: Intervals, cfg: dict) -> str:
    return verdict(intervals.bootstrap, intervals.tango, float(cfg["stats"]["margin_points"]))


def _sensitivity(own: str, favouring: str) -> str:
    """A sensitivity verdict is `inferior` only if the same labels under the imputation
    favouring Nemotron also give `inferior`, and `inconclusive` otherwise (SPEC 13)."""
    if own == "inferior" and favouring != "inferior":
        return "inconclusive"
    return own


def _status_labels(run: Run, labels: list[str | None] | None = None) -> list[tuple]:
    labels = run.labels if labels is None else labels
    return [(row["status"], label) for row, label in zip(run.rows, labels, strict=True)]


def _failed_count(run: Run) -> int:
    """The rows that are `error`, `not_run` or `ungraded` (SPEC 13, "Failed main run")."""
    return sum(
        1
        for row, label in zip(run.rows, run.labels, strict=True)
        if row["status"] in ("error", "not_run") or label == "ungraded"
    )


def _correct(run: Run, indexes: list[int] | None = None) -> list[int]:
    """The correct indicators of SPEC 12.1: 1 for a row labelled `correct`, else 0."""
    indexes = range(len(run.rows)) if indexes is None else indexes
    return [1 if run.labels[i] == "correct" else 0 for i in indexes]


def _in_use(runs: dict[tuple[str, str], Run], setting: str, name: str) -> Run | None:
    """The run that the comparisons use (SPEC 13): its repeat once the repeat stands in,
    that is once every answered row of the repeat has a grade in grader.jsonl; until then
    the run itself, None when it is not made."""
    repeat = runs.get((setting, name + REPEAT_SUFFIX))
    if repeat is not None and repeat.graded:
        return repeat
    return runs.get((setting, name))


def _numeric_agreement(numeric: list[dict], run: Run) -> tuple[int, int]:
    """k and n of the grader rule's numeric check on one run: its rows of the single-number
    questions where both the checker and the grader gave a label (SPEC 13)."""
    rows = [
        row
        for row in numeric
        if row["setting"] == run.setting and row["run"] == run.name and row["agree"] is not None
    ]
    return sum(1 for row in rows if row["agree"]), len(rows)


def _checker_run_labels(run: Run, numeric: list[dict]) -> list[str | None]:
    """The run's labels with the checker's in place of the grader's wherever the checker
    gave `correct`, `incorrect` or `declined` (SPEC 13, sensitivity "numeric checker")."""
    grader = {
        row["id"]: label
        for row, label in zip(run.rows, run.labels, strict=True)
        if row["status"] == "answered"
    }
    checker = {
        row["id"]: row["label"]
        for row in numeric
        if row["setting"] == run.setting and row["run"] == run.name
    }
    replaced = checker_labels(grader, checker)
    return [replaced.get(row["id"]) for row in run.rows]


def _null_main_comparison(margin: object) -> dict:
    return {
        "a": MAIN_A,
        "b": MAIN_B,
        "a_label": A_LABEL,
        "b_label": B_LABEL,
        "difference_points": None,
        "ci95_bootstrap_points": [None, None],
        "ci95_tango_points": [None, None],
        "margin_points": margin,
        "verdict": None,
        "provisional": None,
        "from_repeat": None,
        "verdict_text": None,
        "favouring_nemotron": {
            "difference_points": None,
            "ci95_bootstrap_points": [None, None],
            "ci95_tango_points": [None, None],
            "verdict": None,
        },
        "grader_agreement": {
            name: {
                "difference_points": None,
                "ci95_points": [None, None],
                "n_a": None,
                "n_b": None,
                "disclosed": None,
            }
            for name in ("numeric_checker", "blind")
        },
        "sensitivity": {"refusals_count": None, "numeric_checker": None},
        "mcnemar_p": None,
        "imputed_rows": {
            rule: {"a": None, "b": None}
            for rule in ("primary", "favouring_nemotron", "refusals_count")
        },
    }


def _agreement_entry(check: tuple[float, float, float] | None, n_a, n_b, disclosed) -> dict:
    return {
        "difference_points": check[0] if check else None,
        "ci95_points": [check[1], check[2]] if check else [None, None],
        "n_a": n_a,
        "n_b": n_b,
        "disclosed": disclosed if check else None,
    }


def verdict_text(
    final: FinalVerdict,
    primary_verdict: str,
    primary: tuple[tuple[float, float], tuple[float, float]],
    favouring_nemotron: tuple[tuple[float, float], tuple[float, float]],
    agreement: tuple[tuple[float, float, float] | None, tuple[float, float, float] | None],
    failed: Sequence[tuple[str, int, bool]] = (),
    repeats: Sequence[str] = (),
    n: int = 150,
    margin: float = 10.0,
    max_failed: int = 5,
) -> str:
    """`main_comparison.verdict_text` (SPEC 13, 17, 23.1).

    The provisional prefix when `final.provisional`; the wording of `final.verdict`, or for
    `inconclusive` after a primary `inferior` that of its own row, with the repeat ending of
    each name of `repeats`, in order, before its full stop, except in `no verdict`, which has
    none; then the sentence of each check of `final.disclose`, in order.

    `primary` and `favouring_nemotron` are the (bootstrap, Tango) intervals under the two
    imputations, each (L, U) in points; `agreement` is the (d, L, U) of the numeric checker
    and of the blind labels, None for a check with no items; `failed` holds, for `no
    verdict`, each failed run as (its name, its rows `error`, `not_run` or `ungraded`,
    whether its repeat is in use and failed too), nemotron-off first. Every bound and d is
    written by `points`, and the margin by `format(margin, "g")`.
    """
    checks = dict(zip(CHECKS, agreement, strict=True))
    if final.verdict == "no verdict":
        if not failed:
            raise ValueError("verdict_text: no verdict needs the failed runs")
        clauses = [
            NO_VERDICT_CLAUSE.format(
                run=run, k=k, max_failed=max_failed, repeat=REPEAT_FAILED_TOO if too else ""
            )
            for run, k, too in failed
        ]
        return NO_VERDICT.format(clauses="; ".join(clauses))
    if final.verdict == "inconclusive (grader)":
        # The check whose interval excludes 0, the numeric checker if both do.
        excluding = [
            name
            for name in CHECKS
            if checks[name] is not None and (checks[name][1] > 0 or checks[name][2] < 0)
        ]
        if not excluding:
            raise ValueError("verdict_text: inconclusive (grader) needs a check that excludes 0")
        d, low, high = checks[excluding[0]]
        text = WORDING["inconclusive (grader)"].format(
            check=CHECK_NAMES[excluding[0]], d=points(d), L=points(low), U=points(high)
        )
    else:
        (bootstrap, tango), (bootstrap_f, tango_f) = primary, favouring_nemotron
        key = final.verdict
        if key == "inconclusive" and primary_verdict == "inferior":
            key = "inconclusive, primary inferior"
        text = WORDING[key].format(
            m=format(margin, "g"),
            n=n,
            Lb=points(bootstrap[0]),
            Ub=points(bootstrap[1]),
            Lt=points(tango[0]),
            Ut=points(tango[1]),
            Lb_f=points(bootstrap_f[0]),
            Ub_f=points(bootstrap_f[1]),
            Lt_f=points(tango_f[0]),
            Ut_f=points(tango_f[1]),
        )
    endings = "".join(REPEAT_ENDING.format(run=run) for run in repeats)
    text = text.removesuffix(".") + endings + "."
    if final.provisional:
        text = PROVISIONAL + text
    for name in final.disclose:
        d, low, high = checks[name]
        text += DISCLOSED.format(
            check=CHECK_NAMES[name], d=points(d), L=points(low), U=points(high)
        )
    return text


def main_comparison(runs: dict[tuple[str, str], Run], results: Results, cfg: dict) -> dict:
    """The object of comparison.json (SPEC 13, 18): `single/nemotron-off` minus
    `single/haiku-1`, paired by question, with the repeat of a failed run in its place once
    the repeat stands in (SPEC 13)."""
    stats = cfg["stats"]
    null = _null_main_comparison(stats["margin_points"])
    run_a = _in_use(runs, MAIN_SETTING, MAIN_A)
    run_b = _in_use(runs, MAIN_SETTING, MAIN_B)
    if run_a is None or run_b is None or not run_a.graded or not run_b.graded:
        return null
    if results.numeric is None:
        log.warning(
            "results/grades/numeric.jsonl does not exist: no verdict is written before the "
            "numeric check of the grader rule (SPEC 13); run python -m filings.numeric"
        )
        return null

    imputed = {}
    intervals = {}
    for rule in ("primary", "favour_nemotron", "refusals_count"):
        a, counts_a = impute(_status_labels(run_a), "a", rule)
        b, counts_b = impute(_status_labels(run_b), "b", rule)
        imputed[rule] = {"a": counts_a, "b": counts_b}
        intervals[rule] = _intervals(a, b, cfg)
    primary = _verdict_of(intervals["primary"], cfg)
    favouring = _verdict_of(intervals["favour_nemotron"], cfg)
    refusals = _sensitivity(_verdict_of(intervals["refusals_count"], cfg), favouring)

    labels_a = _checker_run_labels(run_a, results.numeric)
    labels_b = _checker_run_labels(run_b, results.numeric)
    by_checker = {}
    for rule in ("primary", "favour_nemotron"):
        a, _ = impute(_status_labels(run_a, labels_a), "a", rule)
        b, _ = impute(_status_labels(run_b, labels_b), "b", rule)
        by_checker[rule] = _verdict_of(_intervals(a, b, cfg), cfg)
    numeric_sensitivity = _sensitivity(by_checker["primary"], by_checker["favour_nemotron"])

    z = float(stats["z"])
    k_a, n_a = _numeric_agreement(results.numeric, run_a)
    k_b, n_b = _numeric_agreement(results.numeric, run_b)
    checks: dict[str, tuple[float, float, float] | None] = {"numeric_checker": None, "blind": None}
    sizes: dict[str, tuple[int | None, int | None]] = {"numeric_checker": (n_a, n_b)}
    if n_a and n_b:
        checks["numeric_checker"] = agreement_difference(k_a, n_a, k_b, n_b, z)
    blind_a = blind_b = None
    if results.blind is not None:
        blind_runs = results.blind["runs"]
        blind_a = (blind_runs.get(MAIN_A) or {}).get("all")
        blind_b = (blind_runs.get(MAIN_B) or {}).get("all")
    sizes["blind"] = (blind_a["n"] if blind_a else None, blind_b["n"] if blind_b else None)
    if blind_a and blind_b and blind_a["n"] and blind_b["n"]:
        checks["blind"] = agreement_difference(
            blind_a["agree"], blind_a["n"], blind_b["agree"], blind_b["n"], z
        )

    failed_a, failed_b = _failed_count(run_a), _failed_count(run_b)
    final = final_verdict(
        primary,
        favouring,
        (failed_a, failed_b),
        (checks["numeric_checker"], checks["blind"]),
        results.blind is not None,
        int(stats["max_failed_rows"]),
        float(stats["disclose_agreement_difference_points"]),
    )
    max_failed = int(stats["max_failed_rows"])
    # SPEC 13: `no verdict` names each failed run, never its repeat, with its own count,
    # and says when the repeat in use failed too.
    failed = []
    for run, count in ((run_a, failed_a), (run_b, failed_b)):
        if count > max_failed:
            name = run.name.removesuffix(REPEAT_SUFFIX)
            original = runs.get((run.setting, name), run)
            failed.append((name, _failed_count(original), run.name != name))
    repeats = [run.name for run in (run_a, run_b) if run.name.endswith(REPEAT_SUFFIX)]
    text = verdict_text(
        final,
        primary,
        (intervals["primary"].bootstrap, intervals["primary"].tango),
        (intervals["favour_nemotron"].bootstrap, intervals["favour_nemotron"].tango),
        (checks["numeric_checker"], checks["blind"]),
        failed,
        repeats,
        n=len(run_a.rows),
        margin=float(stats["margin_points"]),
        max_failed=max_failed,
    )

    def interval_fields(found: Intervals) -> dict:
        return {
            "difference_points": found.difference,
            "ci95_bootstrap_points": list(found.bootstrap),
            "ci95_tango_points": list(found.tango),
        }

    return {
        "a": MAIN_A,
        "b": MAIN_B,
        "a_label": A_LABEL,
        "b_label": B_LABEL,
        **interval_fields(intervals["primary"]),
        "margin_points": stats["margin_points"],
        "verdict": final.verdict,
        "provisional": final.provisional,
        "from_repeat": bool(repeats),
        "verdict_text": text,
        "favouring_nemotron": {
            **interval_fields(intervals["favour_nemotron"]),
            "verdict": favouring,
        },
        "grader_agreement": {
            name: _agreement_entry(checks[name], *sizes[name], name in final.disclose)
            for name in ("numeric_checker", "blind")
        },
        "sensitivity": {"refusals_count": refusals, "numeric_checker": numeric_sensitivity},
        "mcnemar_p": mcnemar_exact(intervals["primary"].n10, intervals["primary"].n01),
        "imputed_rows": {
            "primary": imputed["primary"],
            "favouring_nemotron": imputed["favour_nemotron"],
            "refusals_count": imputed["refusals_count"],
        },
    }


def _comparison(setting: str, a: Run | None, b: Run | None, names, subset, indexes, cfg) -> dict:
    entry = {
        "setting": setting,
        "a": a.name if a else names[0],
        "b": b.name if b else names[1],
        "subset": subset,
        "difference_points": None,
        "ci95_bootstrap_points": [None, None],
        "flips": None,
    }
    if a is None or b is None or not a.graded or not b.graded:
        return entry
    x, y = _correct(a, indexes), _correct(b, indexes)
    found = _intervals(x, y, cfg)
    entry["difference_points"] = found.difference
    entry["ci95_bootstrap_points"] = list(found.bootstrap)
    if names in FLIPS_PAIRS and subset is None:
        entry["flips"] = flips([v == 1 for v in x], [v == 1 for v in y])
    return entry


def _compared_runs(
    runs: dict[tuple[str, str], Run], setting: str, a: str, b: str
) -> tuple[Run | None, Run | None]:
    """The two runs that a comparison of SPEC 13 pairs: each one's run in use. The exception
    is nemotron-off-2 − nemotron-off, which pairs the two runs as made, a failed nemotron-off
    included, and is not made, (None, None), once nemotron-off-repeat stands in."""
    if (a, b) == SAME_PROCESS_PAIR:
        made = runs.get((setting, b))
        if _in_use(runs, setting, b) is not made:
            return None, None
        return runs.get((setting, a)), made
    return _in_use(runs, setting, a), _in_use(runs, setting, b)


def other_comparisons(
    runs: dict[tuple[str, str], Run], questions: list[Question], cfg: dict
) -> list[dict]:
    """The comparisons of SPEC 13 with an interval by the same bootstrap and no verdict, on
    the correct indicators of SPEC 12.1, in its order: all thirteen, each in its place, with
    null figures where SPEC 13 does not make one (SPEC 17)."""
    entries = [
        _comparison(setting, *_compared_runs(runs, setting, a, b), (a, b), None, None, cfg)
        for setting, a, b in OTHER_COMPARISONS
    ]
    run_a = _in_use(runs, MAIN_SETTING, MAIN_A)
    run_b = _in_use(runs, MAIN_SETTING, MAIN_B)
    for attribute in ("doc_type", "question_type"):
        for subset in _types(questions, attribute):
            indexes = [i for i, q in enumerate(questions) if getattr(q, attribute) == subset]
            entries.append(
                _comparison(MAIN_SETTING, run_a, run_b, (MAIN_A, MAIN_B), subset, indexes, cfg)
            )
    return entries


# --- The grader (SPEC 11, 12.6, 17) ------------------------------------------------------


def _numeric_agreement_by_run(numeric: list[dict], runs: list[Run], z: float) -> list[dict]:
    """`numeric_agreement_by_run` (SPEC 11.2, 17): one entry for each run that has rows in
    numeric.jsonl, in the order of `runs`. `n` counts its rows whose `agree` is not null and
    `agree` those whose `agree` is true; `unparsed` and `ungraded` count the rows left out,
    by the checker's label and by the grader's, so a row can count in both."""
    entries = []
    for run in runs:
        rows = [row for row in numeric if (row["setting"], row["run"]) == (run.setting, run.name)]
        if not rows:
            continue
        compared = [row for row in rows if row["agree"] is not None]
        agree = sum(1 for row in compared if row["agree"])
        n = len(compared)
        entries.append(
            {
                "setting": run.setting,
                "run": run.name,
                "value": agree / n if n else None,
                "ci95": list(wilson(agree, n, z)) if n else [None, None],
                "agree": agree,
                "n": n,
                "unparsed": sum(1 for row in rows if row["label"] == "unparsed"),
                "ungraded": sum(1 for row in rows if row["grader_label"] == "ungraded"),
            }
        )
    return entries


def grader_checks(results: Results, cfg: dict) -> dict:
    z = float(cfg["stats"]["z"])
    numeric_agreement = None
    numeric_by_run = None
    numeric_kappa = None
    if results.numeric is not None:
        rows = [row for row in results.numeric if row["agree"] is not None]
        numeric_agreement = _agreement_cell(sum(1 for r in rows if r["agree"]), len(rows), z)
        numeric_by_run = _numeric_agreement_by_run(results.numeric, results.runs, z)
        graders = [row["grader_label"] for row in rows]
        checkers = [row["label"] for row in rows]
        if rows and len(set(graders) | set(checkers)) > 1:
            numeric_kappa = cohen_kappa(graders, checkers, list(GRADED))
    blind_agreement = None
    if results.blind is not None:
        pooled = results.blind["pooled"]["all"]
        if pooled is not None:
            blind_agreement = {key: pooled[key] for key in ("value", "ci95", "agree", "n")}
    repeat_changes = None
    if results.repeat_grades is not None:
        # SPEC 17, Errors, check 4: a key twice, over the whole file, then the first grades.
        seen: set[tuple[str, str, str]] = set()
        for row in results.repeat_grades:
            key = (row["setting"], row["run"], row["id"])
            if key in seen:
                raise ValueError(
                    f"results/grades/grader-repeat.jsonl: more than one row for {'/'.join(key)}"
                )
            seen.add(key)
        first = {(g["setting"], g["run"], g["id"]): g["label"] for g in results.grades or []}
        changed = 0
        for row in results.repeat_grades:
            key = (row["setting"], row["run"], row["id"])
            if key not in first:
                raise ValueError(
                    f"results/grades/grader-repeat.jsonl: {'/'.join(key)} has no first grade "
                    "in results/grades/grader.jsonl"
                )
            changed += row["label"] != first[key]
        repeat_changes = {"changed": changed, "n": len(results.repeat_grades)}
    return {
        "numeric_agreement": numeric_agreement,
        "numeric_agreement_by_run": numeric_by_run,
        "numeric_kappa": numeric_kappa,
        "blind_agreement": blind_agreement,
        "grader_repeat_changes": repeat_changes,
    }


def grader_figures(results: Results) -> dict:
    """The grades of grader.jsonl and their cost at the batch price paid (SPEC 11.1, 12.6)."""
    grades = results.grades
    if grades is None:
        return dict.fromkeys(("grades", "ungraded", "max_tokens_ungraded", "usd", "usd_per_grade"))
    ungraded = [g for g in grades if g["label"] == "ungraded"]
    usd = sum(g["usd"] for g in grades)
    return {
        "grades": len(grades),
        "ungraded": len(ungraded),
        "max_tokens_ungraded": sum(1 for g in ungraded if "max_tokens" in g["failures"]),
        "usd": usd,
        "usd_per_grade": usd / len(grades) if grades else None,
    }


def prices(runs: list[Run], results: Results, cfg: dict) -> list[dict]:
    """Each price used, with its date (SPEC 1, 17)."""
    table = cfg["prices"]
    date = table["date"]

    def claude(model: str) -> dict:
        card = table[model]
        price = f"${card['input']:.2f} / ${card['output']:.2f} per million input / output tokens"
        return {"item": model, "price": price, "date": date}

    used = []
    for run in runs:
        if run.engine == "claude":
            model = run_config(cfg, run.name)["model"]
            if model not in [entry["item"] for entry in used]:
                used.append(claude(model))
    if results.grades:
        used.append(claude(cfg["grader"]["model"]))
        factor = format(100 * float(table["batch_factor"]), "g")
        used.append(
            {
                "item": "Message Batches API",
                "price": f"{factor} % of the list price, for the grader",
                "date": date,
            }
        )
    if any(run.engine == "vllm" for run in runs):
        gpu = cfg["gpu"]
        used.append(
            {
                "item": f"{gpu['instance']}, {gpu['region']}, on-demand",
                "price": f"${format(gpu['usd_per_hour'], 'g')} per hour",
                "date": gpu["price_date"],
            }
        )
    return used


# --- The file -----------------------------------------------------------------------------


def _retrieval_entry(overall: dict) -> dict:
    return {
        "recall_at_10": overall["recall_at_10"],
        "mrr_at_10": overall["mrr_at_10"],
        "recall_at": {
            name: {k: overall["recall_at"][name][k] for k in RECALL_KS} for name in RECALL_LISTS
        },
        "n": overall["n"],
    }


def build_summary(questions: list[Question], cfg: dict, results: Results, meta: dict) -> dict:
    """The content of results/summary.json (SPEC 17), in its order of keys."""
    runs = {(run.setting, run.name): run for run in results.runs}
    return {
        "schema": SCHEMA,
        "meta": meta,
        "questions": len(questions),
        "runs": [run_entry(run, questions, cfg, results) for run in results.runs],
        "retrieval": {
            setting: _retrieval_entry(results.retrieval[setting])
            for setting in RETRIEVAL_SETTINGS
            if setting in results.retrieval
        },
        "main_comparison": main_comparison(runs, results, cfg),
        "other_comparisons": other_comparisons(runs, questions, cfg),
        "grader_checks": grader_checks(results, cfg),
        "grader": grader_figures(results),
        "spend_usd": results.spend_usd,
        "prices": prices(results.runs, results, cfg),
    }


def main(argv: list[str] | None = None) -> int:
    """`python -m filings.summary`, from the repository root (SPEC 17)."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.summary",
        description="Write results/summary.json from the results files (SPEC 17).",
    )
    parser.parse_args(argv)
    repo = Path.cwd()
    started = utc_now()
    gate(repo)  # SPEC 14: the gate comes before any other file is opened
    cfg = load_eval(repo / "config/eval.toml")
    questions, info = load_test_questions(repo, repo / cfg["sources"]["dataset_file"])
    results = read_results(repo, cfg, questions)
    # The meta's ended_utc is taken once every figure is computed: build first, then fill in.
    summary = build_summary(questions, cfg, results, meta={})
    summary["meta"] = run_meta(["filings.summary"], info, started, utc_now())
    write_json(repo / SUMMARY_REL, summary)
    verdict_found = summary["main_comparison"]["verdict"]
    log.info(
        "wrote %s: %d runs, main comparison %s",
        SUMMARY_REL,
        len(summary["runs"]),
        verdict_found if verdict_found is not None else "not decided yet",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
