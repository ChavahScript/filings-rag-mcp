"""TESTING 17, T17.6 to T17.10: results/summary.json, written by `filings.summary.main`
(SPEC 11, 12, 13, 15, 16, 17, 18, 23.1).

Each test runs `filings.summary.main([])` end to end, from a temporary git repository made
with the local git command under pytest's temporary folders, with no global or system git
configuration; nothing is fetched or pushed. Each repository is built as T11.14's is: the
ten files of mac_files, with config/eval.toml as SPEC gives it, and a freeze commit F whose
config/freeze.json pins 150 questions. The results files are then written outside the
frozen paths and not committed, so that HEAD is F. Every question, answer, grade and figure
in them is made up for the test, by the rules of TESTING 17, in the formats of SPEC 1 and 16.

T17.6, its two copies, T17.7, the three copies of T17.9, and T17.10 and its copy are each
built and run once, with the records that the logger `filings.summary` handles meanwhile
kept, and their checks are split into groups, so that a wrong value fails its own group
only. The expected values are those of TESTING 17, with its tolerances; the verdict texts
are read from TESTING 17, where they are given.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import re
import shutil
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import pytest
from test_grade import (
    ANSWER_ROW_KEYS,
    DATASET_REL,
    GIT_ENV,
    GIT_UNSET,
    GRADE_ROW_KEYS,
    MAC_FILES,
    META_KEYS,
    commit_all,
    git,
    jsonl,
    sha256_file,
    write,
)
from testsupport import ROOT, TESTING, doc_section, spec_block

import filings.summary

CONFIG = tomllib.loads(spec_block("23.3", "toml"))  # config/eval.toml, as SPEC gives it
SUMMARY = "results/summary.json"
GRADER = "results/grades/grader.jsonl"
NUMERIC = "results/grades/numeric.jsonl"
GRADER_REPEAT = "results/grades/grader-repeat.jsonl"
BLIND_SUMMARY = "results/grades/blind-summary.json"
LEDGER = "results/spend.jsonl"
RETRIEVAL_SINGLE = "results/retrieval/single.jsonl"

QUESTIONS = range(1, 151)
# TESTING 17: the documents, each with the last question on it (112, 15, 9 and 14 questions).
DOCUMENTS = (
    ("10k", "ACME_2022_10K", 112),
    ("10q", "ACME_2022Q3_10Q", 127),
    ("8k", "ACME_2022_8K", 136),
    ("Earnings", "ACME_2022Q4_EARNINGS", 150),
)
DOC_TYPES = {"10k": 112, "10q": 15, "8k": 9, "Earnings": 14}
QUESTION_TYPES = ("domain-relevant", "metrics-generated", "novel-generated")
DECLINED_ANSWER = "cannot be determined from the passages"
NUMERIC_QUESTIONS = tuple(2 + 7 * k for k in range(20))  # 2, 9, 16, ..., 135

T17_6_RUN_KEYS = (("single", "nemotron-off"), ("single", "haiku-1"), ("single", "haiku-1-repeat"))
T17_7_NEW_RUN_KEYS = (("single", "haiku-2"), ("shared", "nemotron-off"), ("shared", "haiku"))
T17_7_RUN_KEYS = T17_6_RUN_KEYS + T17_7_NEW_RUN_KEYS


def qid(i: int) -> str:
    """The id of question i: financebench_id_9 followed by i in four digits."""
    return f"financebench_id_9{i:04d}"


def answer_of(i: int) -> str:
    """The reference answer of question i: i × 1,000, with a thousands comma."""
    return f"{i * 1000:,}"


def document_of(i: int) -> tuple[str, str]:
    """The doc_type and doc_name of question i."""
    for doc_type, doc_name, last in DOCUMENTS:
        if i <= last:
            return doc_type, doc_name
    raise ValueError(f"no question {i}")


def question_type_of(i: int) -> str:
    """domain-relevant when i mod 3 is 1, metrics-generated when 2, novel-generated when 0."""
    return QUESTION_TYPES[(i - 1) % 3]


def dataset_row(i: int) -> dict:
    """Line i of the FinanceBench file, in the row format of SPEC 1 (TESTING 17)."""
    doc_type, doc_name = document_of(i)
    answer = answer_of(i)
    return {
        "financebench_id": qid(i),
        "company": "Acme",
        "doc_name": doc_name,
        "question_type": question_type_of(i),
        "question_reasoning": None,
        "domain_question_num": None,
        "question": f"What is the synthetic figure of question {i}?",
        "answer": answer,
        "justification": None,
        "dataset_subset_label": "sample",
        "evidence": [
            {
                "evidence_text": f"The figure is {answer}.",
                "doc_name": doc_name,
                "evidence_page_num": i,
                "evidence_text_full_page": f"The figure is {answer}. Nothing else.",
            }
        ],
        "gics_sector": "Industrials",
        "doc_type": doc_type,
        "doc_period": 2022,
        "doc_link": f"https://example.com/{doc_name.lower()}.pdf",
    }


# --- The runs of TESTING 17: (status, grade) of question i; the grade is None for a row that
# is not answered, and "declined" for an answered row that declines. ----------------------


def single_nemotron_off(i: int) -> tuple[str, str | None]:
    if i in (7, 88):
        return "error", None
    if i == 124:
        return "no_answer", None
    if i == 133:
        return "answered", "ungraded"
    if i in (1, 26, 51, 76, 101, 126):
        return "answered", "declined"
    return "answered", "correct" if i % 5 in (2, 3, 4) else "incorrect"


def single_haiku_1(i: int) -> tuple[str, str | None]:
    if 141 <= i <= 146:
        return "error", None
    return "answered", "correct" if i % 5 else "incorrect"


def single_haiku_1_repeat(i: int) -> tuple[str, str | None]:
    if i == 20:
        return "error", None
    if i == 70:
        return "refused", None
    if i == 140:
        return "no_answer", None
    if i in (10, 60, 110):
        return "answered", "declined"
    if i in (12, 33, 54, 77, 98, 119, 132, 144):
        return "answered", "incorrect"
    return "answered", "correct" if i % 5 else "incorrect"


def shared_nemotron_off(i: int) -> tuple[str, str | None]:
    if i == 23:
        return "error", None
    if i == 30:
        return "answered", "incorrect"
    if i in (37, 44):
        return "answered", "ungraded"
    return "answered", "correct" if i % 4 else "incorrect"


def shared_haiku(i: int) -> tuple[str, str | None]:
    return "answered", "correct" if i % 10 else "incorrect"


# T17.10's table: question i -> (its status and grade in nemotron-off, those in nemotron-off-2,
# whether it is a flip).
T17_10_TABLE: dict[int, tuple[tuple[str, str | None], tuple[str, str | None], bool]] = {
    1: (("answered", "declined"), ("answered", "incorrect"), False),
    4: (("answered", "correct"), ("answered", "incorrect"), True),
    7: (("error", None), ("answered", "correct"), True),
    10: (("answered", "incorrect"), ("answered", "correct"), True),
    13: (("answered", "correct"), ("error", None), True),
    16: (("answered", "incorrect"), ("answered", "declined"), False),
    26: (("answered", "declined"), ("answered", "correct"), True),
    29: (("answered", "correct"), ("answered", "declined"), True),
}


def single_nemotron_off_2(i: int) -> tuple[str, str | None]:
    """T17.10: nemotron-off's status and grade, except at the eight questions of its table."""
    if i in T17_10_TABLE:
        return T17_10_TABLE[i][1]
    return single_nemotron_off(i)


# (setting, run) -> (whether the engine is Claude, the run's statuses and grades)
PLANS: dict[tuple[str, str], tuple[bool, Callable[[int], tuple[str, str | None]]]] = {
    ("single", "nemotron-off"): (False, single_nemotron_off),
    ("single", "haiku-1"): (True, single_haiku_1),
    ("single", "haiku-1-repeat"): (True, single_haiku_1_repeat),
    ("single", "haiku-2"): (True, single_haiku_1),  # as haiku-1.jsonl
    ("shared", "nemotron-off"): (False, shared_nemotron_off),
    ("shared", "haiku"): (True, shared_haiku),
    ("single", "nemotron-off-2"): (False, single_nemotron_off_2),  # T17.10
    ("single", "nemotron-off-repeat"): (False, single_nemotron_off),  # T17.10's copy
}


def status_and_grade(setting: str, run: str, i: int) -> tuple[str, str | None]:
    return PLANS[(setting, run)][1](i)


def prompt_sha256(setting: str, i: int) -> str:
    """The prompt SHA-256 of question i's answer rows: that of T11.14's rows in single, and
    of "A synthetic shared prompt for <id>." in shared."""
    shared = "shared " if setting == "shared" else ""
    return hashlib.sha256(f"A synthetic {shared}prompt for {qid(i)}.".encode()).hexdigest()


def answers_path(setting: str, run: str) -> str:
    return f"results/answers/{setting}/{run}.jsonl"


def answer_row(setting: str, run: str, i: int) -> dict:
    """Question i's row of <setting>/<run>, with the values of TESTING 17's table by kind
    and keys that the summary does not read set as SPEC 16 allows."""
    claude, _ = PLANS[(setting, run)]
    status, grade = status_and_grade(setting, run, i)
    row = {
        "id": qid(i),
        "prompt_sha256": prompt_sha256(setting, i),
        "status": status,
        "reason": None,
        "attempts": 1,
        "visible_answer": None,
        "final_answer": None,
        "citations": [],
        "bad_citations": 0,
        "declined": False,
        "flags": [],
        "stop_reason": "end_turn" if claude else "stop",
        "refusal_category": None,
        "model": "claude-haiku-5-5" if claude else "nemotron-fp8",
        "response_id": f"msg_synthetic_{qid(i)}" if claude else None,
        "input_tokens": 5000 if claude else 6000,
        "output_tokens": 800 if claude else 250,
        "cache_write_5m": 0,
        "cache_write_1h": 0,
        "cache_read": 0,
        "ttfa": 2.0 if claude else 0.5,
        "total": 6.0 if claude else 3.0,
        "cost_usd": 0.0009 if claude else None,
    }
    if status == "answered":
        declined = grade == "declined"
        if declined:
            final = DECLINED_ANSWER
        elif (setting, run) == ("shared", "nemotron-off") and i in (30, 37):
            final = "none"
        else:
            final = answer_of(i)
        uncited = declined or ((setting, run) == ("shared", "haiku") and i % 25 == 0)
        row |= {
            "visible_answer": f"Final answer: {final}",
            "final_answer": final,
            "citations": [] if uncited else [1],
            "declined": declined,
        }
    elif status == "no_answer":
        row["ttfa"] = None
        if claude:
            row |= {
                "flags": ["truncated"],
                "stop_reason": "max_tokens",
                "output_tokens": 16384,
                "total": 60.0,
                "cost_usd": 0.008692,
            }
    elif status == "refused":
        row |= {
            "stop_reason": "refusal",
            "refusal_category": "cyber",
            "output_tokens": 20,
            "ttfa": None,
            "total": 1.5,
            "cost_usd": 0.00051,
        }
    else:
        assert status == "error", status
        row |= {
            "stop_reason": None,
            "model": None,
            "response_id": None,
            "ttfa": None,
            "total": None,
        }
        if claude:
            row |= {
                "reason": "OverloadedError 529",
                "attempts": 6,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
            }
        else:
            row |= {
                "reason": "HTTPError 500",
                "attempts": 3,
                "input_tokens": None,
                "output_tokens": None,
            }
    assert set(row) == ANSWER_ROW_KEYS
    return row


def by_key(row: dict) -> tuple[str, str, str]:
    return row["setting"], row["run"], row["id"]


def grade_row(setting: str, run: str, i: int) -> dict:
    """The row of grader.jsonl of question i of <setting>/<run>, which is answered."""
    status, label = status_and_grade(setting, run, i)
    assert status == "answered", (setting, run, i)
    row = {
        "setting": setting,
        "run": run,
        "id": qid(i),
        "custom_id": f"{setting}__{run}__{qid(i)}",
        "label": label,
        "reason": "A synthetic reason.",
        "attempts": 1,
        "failures": [],
        "input_tokens": 1000,
        "output_tokens": 100,
        "usd": 0.003,
    }
    if label == "ungraded":
        row |= {"reason": None, "attempts": 2}
        if (setting, run, i) == ("shared", "nemotron-off", 44):
            row |= {
                "failures": ["errored", "errored"],
                "input_tokens": 0,
                "output_tokens": 0,
                "usd": 0.0,
            }
        else:
            row |= {
                "failures": ["max_tokens", "max_tokens"],
                "input_tokens": 2000,
                "output_tokens": 16384,
                "usd": 0.16784,
            }
    assert set(row) == GRADE_ROW_KEYS
    return row


def grader_rows(runs: Iterable[tuple[str, str]]) -> list[dict]:
    """One grade row per answered row of the runs, sorted by (setting, run, id)."""
    rows = [
        grade_row(setting, run, i)
        for setting, run in runs
        for i in QUESTIONS
        if status_and_grade(setting, run, i)[0] == "answered"
    ]
    return sorted(rows, key=by_key)


# The checker's labels where they differ from the grader's (TESTING 17).
CHECKER_LABELS = {
    ("single", "nemotron-off"): dict.fromkeys((2, 9, 23, 37, 44), "incorrect"),
    ("single", "haiku-1-repeat"): dict.fromkeys((30, 65), "correct"),
    ("shared", "nemotron-off"): {
        23: "unparsed",
        30: "unparsed",
        37: "unparsed",
        44: "correct",
        51: "incorrect",
    },
    ("shared", "haiku"): {100: "correct"},
}
GRADED = ("correct", "incorrect", "declined")


def numeric_row(setting: str, run: str, i: int) -> dict:
    """The row of numeric.jsonl of question i of <setting>/<run> (SPEC 16, TESTING 17)."""
    grader_label = status_and_grade(setting, run, i)[1]
    label = CHECKER_LABELS.get((setting, run), {}).get(i, grader_label)
    number = label not in ("declined", "unparsed")
    both = label in GRADED and grader_label in GRADED
    return {
        "setting": setting,
        "run": run,
        "id": qid(i),
        "label": label,
        "candidate": i * 1000.0 if number else None,
        "percent": False if number else None,
        "grader_label": grader_label,
        "agree": label == grader_label if both else None,
    }


def numeric_rows(runs: Iterable[tuple[str, str]]) -> list[dict]:
    rows = [numeric_row(setting, run, i) for setting, run in runs for i in NUMERIC_QUESTIONS]
    return sorted(rows, key=by_key)


def synthetic_meta(command: list[str]) -> dict:
    """A meta with the keys of SPEC 16's first table and made-up values, which the summary
    does not read."""
    return {
        "command": command,
        "freeze_commit": "f" * 40,
        "head": "f" * 40,
        "freeze_sha256": "e" * 64,
        "amendments": [],
        "started_utc": "2027-01-05T00:00:00Z",
        "ended_utc": "2027-01-05T00:00:00Z",
        "python": "3.13.0",
        "packages": {},
        "machine": {"system": "Linux", "release": "6.0", "machine": "x86_64", "cpus": 4},
    }


def retrieval_row(setting: str, i: int) -> dict:
    """Question i's retrieval row (TESTING 17): P1 on the gold page and P2 elsewhere, or the
    two swapped, so that a citation [1] is correct when i mod 3 is not 0 in single, and when
    i is even in shared."""
    doc_name = document_of(i)[1]
    gold = [doc_name, i + 1]
    if setting == "single":
        other, gold_first = [doc_name, i + 2], i % 3 != 0
    else:
        other_doc = "ACME_2022Q3_10Q" if doc_name == "ACME_2022_10K" else "ACME_2022_10K"
        other, gold_first = [other_doc, i + 1], i % 2 == 0
    pages = (gold, other) if gold_first else (other, gold)
    p1, p2 = (f"{doc}:p{page}:c0" for doc, page in pages)
    return {
        "id": qid(i),
        "gold_pages": [gold],
        "vector": [[p1, 0.2], [p2, 0.3]],
        "fulltext": [[p1, 0.09], [p2, 0.06]],
        "fused": [[p1, 2 / 61], [p2, 2 / 62]],
        "prompt_sha256": prompt_sha256(setting, i),
    }


def recall(
    at_10: float, mrr: float, fused: tuple, vector: tuple, fulltext: tuple
) -> dict[str, object]:
    """An entry of retrieval (SPEC 17), with recall_at for "1", "3", "5" and "10"."""
    ks = ("1", "3", "5", "10")
    return {
        "recall_at_10": at_10,
        "mrr_at_10": mrr,
        "recall_at": {
            "fused": dict(zip(ks, fused, strict=True)),
            "vector": dict(zip(ks, vector, strict=True)),
            "fulltext": dict(zip(ks, fulltext, strict=True)),
        },
        "n": 150,
    }


# TESTING 17: the made-up figures of the two retrieval summaries, which the summary copies.
RETRIEVAL = {
    "single": recall(
        0.9, 0.7712, (0.68, 0.82, 0.86, 0.9), (0.62, 0.78, 0.84, 0.88), (0.56, 0.7, 0.74, 0.8)
    ),
    "shared": recall(
        0.82, 0.6371, (0.54, 0.7, 0.76, 0.82), (0.46, 0.64, 0.72, 0.78), (0.4, 0.58, 0.66, 0.74)
    ),
}


def retrieval_summary(setting: str) -> dict:
    """results/retrieval/<setting>-summary.json in the layout of SPEC 23.1: overall, and
    each entry of the two maps, is the setting's object of RETRIEVAL."""
    figures = RETRIEVAL[setting]
    return {
        "meta": synthetic_meta(["filings.retrieve", "--setting", setting]),
        "setting": setting,
        "overall": figures,
        "by_question_type": dict.fromkeys(QUESTION_TYPES, figures),
        "by_doc_type": dict.fromkeys(DOC_TYPES, figures),
    }


# T17.7: the 48 items of blind-summary.json and grader-repeat.jsonl.
DISCORDANT_QUESTIONS = (1, 6, 11, 12, 16, 21, 26, 31, 33, 36, 41, 46, 51, 54, 56)
STRATIFIED_QUESTIONS = (
    ("nemotron-off", (4, 10, 2, 5, 3, 9)),
    ("haiku-1", (4, 7, 2, 5, 3, 9)),
    ("haiku-2", (1, 4, 2, 5, 3, 6)),
)
OWNER_DIFFERS = frozenset({1, 3, 5, 7, 9, 31, 32, 37, 43})
REPEAT_LABELS = {33: "incorrect", 8: "correct", 47: "incorrect"}


def blind_items() -> list[tuple[int, str, str, int]]:
    """The items in item order, each (item, part, run, question)."""
    drawn = [
        ("discordant", run, i) for i in DISCORDANT_QUESTIONS for run in ("nemotron-off", "haiku-1")
    ]
    drawn += [("stratified", run, i) for run, questions in STRATIFIED_QUESTIONS for i in questions]
    return [(k, *item) for k, item in enumerate(drawn, start=1)]


def graded_run(run: str) -> str:
    """The run as grader.jsonl names it: haiku-1's repeat stands in for it (SPEC 11.1, 11.3)."""
    return "haiku-1-repeat" if run == "haiku-1" else run


def blind_cell(agree: int, n: int, ci95: list[float], kappa: float) -> dict:
    return {"value": agree / n, "ci95": ci95, "agree": agree, "n": n, "kappa": kappa}


def blind_summary() -> dict:
    """blind-summary.json (SPEC 11.3), with the cells of TESTING 17's table."""
    items = blind_items()
    grader = {k: status_and_grade("single", graded_run(run), i)[1] for k, _, run, i in items}
    owner = {
        k: ("correct" if label == "incorrect" else "incorrect") if k in OWNER_DIFFERS else label
        for k, label in grader.items()
    }
    haiku_stratified = blind_cell(5, 6, [0.4364971778135298, 0.9699466302516934], 4 / 7)
    summary = {
        "meta": synthetic_meta(["filings.blind", "score"]),
        "runs": {
            "nemotron-off": {
                "discordant": blind_cell(
                    10, 15, [0.4171354773851978, 0.8482367556028527], 0.4318181818181818
                ),
                "stratified": blind_cell(4, 6, [0.29999331513839206, 0.9032285888942195], 0.25),
                "all": blind_cell(
                    14, 21, [0.45373451974255247, 0.8280524739491653], 0.4389312977099237
                ),
            },
            "haiku-1": {
                "discordant": blind_cell(15, 15, [0.7961166989641514, 1.0], 1.0),
                "stratified": haiku_stratified,
                "all": blind_cell(
                    20, 21, [0.7733063992587744, 0.9915440121901736], 0.8590604026845637
                ),
            },
            "haiku-2": {
                "discordant": None,
                "stratified": haiku_stratified,
                "all": haiku_stratified,
            },
        },
        "pooled": {
            "discordant": blind_cell(
                25, 30, [0.6643564949358397, 0.9266345762815145], 0.7041420118343196
            ),
            "stratified": blind_cell(
                14, 18, [0.5478541568378738, 0.9099907189139831], 0.45454545454545453
            ),
            "all": blind_cell(39, 48, [0.680601328507153, 0.8980860904515235], 0.6354430379746835),
        },
        "disagreements": [
            {
                "item": k,
                "part": part,
                "run": run,
                "id": qid(i),
                "grader": grader[k],
                "owner": owner[k],
            }
            for k, part, run, i in items
            if owner[k] != grader[k]
        ],
    }
    # The items, as TESTING 17 builds them, agree with the cells of its table.
    assert len(summary["disagreements"]) == 9
    for run, cells in [*summary["runs"].items(), (None, summary["pooled"])]:
        for part, cell in cells.items():
            if cell is not None:
                chosen = [k for k, p, r, _ in items if run in (None, r) and part in ("all", p)]
                agree = sum(owner[k] == grader[k] for k in chosen)
                assert (cell["agree"], cell["n"]) == (agree, len(chosen)), (run, part)
    return summary


def grader_repeat_rows() -> list[dict]:
    """grader-repeat.jsonl: one row per item, three of whose labels differ from the first."""
    rows = []
    for k, _, run, i in blind_items():
        first = grade_row("single", graded_run(run), i)
        label = REPEAT_LABELS.get(k, first["label"])
        rows.append(first | {"custom_id": f"r__{first['custom_id']}", "label": label})
    return sorted(rows, key=by_key)


# The first ledger of T15.2, in its order: (key, kind, usd).
LEDGER_LINES = (
    ("a#1", "reserve", 1.00),
    ("a#1", "settle", 1.00),
    ("b#1", "reserve", 2.50),
    ("b#1", "settle", 2.50),
    ("c#1", "reserve", 0.30),
    ("c#1", "settle", 0.20),
    ("d#1", "reserve", 0.40),
)


# --- The fixtures' files: relative path -> rows (.jsonl) or object (.json) -------------------

T17_6_VARIANTS = ("fixture", "numeric-39-rows", "repeat-not-graded")


def t17_6_files(variant: str = "fixture") -> dict[str, list | dict]:
    """The results files of T17.6, or of one of its two copies, and the decoy rows.jsonl."""
    files: dict[str, list | dict] = {
        answers_path(setting, run): [answer_row(setting, run, i) for i in QUESTIONS]
        for setting, run in T17_6_RUN_KEYS
    }
    files["results/answers/single/nemotron-off-meta.json"] = {"wall_seconds": 2700.0}
    files["data/runs/single/nemotron-off/rows.jsonl"] = [
        {"id": qid(1), "sent": 100.0, "t_end": 1000.0},
        {"id": qid(2), "sent": 200.0, "t_end": 1900.0},
    ]
    files[GRADER] = grader_rows(T17_6_RUN_KEYS)
    files[NUMERIC] = numeric_rows(T17_6_RUN_KEYS)
    assert (len(files[GRADER]), len(files[NUMERIC])) == (438, 60)
    if variant == "numeric-39-rows":
        kept = [
            row
            for row in files[NUMERIC]
            if row["label"] == "correct" and row["grader_label"] == "correct"
        ]
        assert [sum(row["run"] == run for row in kept) for _, run in T17_6_RUN_KEYS] == [7, 16, 16]
        files[NUMERIC] = kept
    elif variant == "repeat-not-graded":
        files[GRADER] = [row for row in files[GRADER] if row["run"] != "haiku-1-repeat"]
        assert len(files[GRADER]) == 291
        for row in files[NUMERIC]:
            if row["run"] == "haiku-1-repeat":
                row |= {"grader_label": None, "agree": None}
    else:
        assert variant == "fixture", variant
    return files


def t17_7_files() -> dict[str, list | dict]:
    """T17.6's files with those of T17.7 added."""
    files = t17_6_files()
    for setting, run in T17_7_NEW_RUN_KEYS:
        files[answers_path(setting, run)] = [answer_row(setting, run, i) for i in QUESTIONS]
    files["results/answers/shared/nemotron-off-meta.json"] = {"wall_seconds": 1800.0}
    files[GRADER] = grader_rows(T17_7_RUN_KEYS)
    files[NUMERIC] = numeric_rows(T17_7_RUN_KEYS)
    assert (len(files[GRADER]), len(files[NUMERIC])) == (881, 120)
    for setting in ("single", "shared"):
        files[f"results/retrieval/{setting}.jsonl"] = [retrieval_row(setting, i) for i in QUESTIONS]
        files[f"results/retrieval/{setting}-summary.json"] = retrieval_summary(setting)
    files[BLIND_SUMMARY] = blind_summary()
    files[GRADER_REPEAT] = grader_repeat_rows()
    files[LEDGER] = [
        {
            "time": "2027-01-05T00:00:00Z",
            "command": "filings.grade",
            "key": k,
            "kind": kind,
            "usd": usd,
        }
        for k, kind, usd in LEDGER_LINES
    ]
    return files


def make_repo(path: Path, files: dict[str, list | dict]) -> str:
    """The repository of T11.14, whose gate passes (SPEC 14): the ten files of mac_files,
    with config/eval.toml as SPEC gives it, and the freeze commit F, whose freeze.json pins
    the 150 questions. The dataset is untracked, under data/, which .gitignore leaves out as
    the project's does. Then the given files, written after F and not committed. Returns F."""
    dataset = path / DATASET_REL
    write(dataset, jsonl([dataset_row(i) for i in QUESTIONS]))
    ids = [qid(i) for i in QUESTIONS]
    frozen = {
        ".gitignore": "data/\n",
        "config/eval.toml": spec_block("23.3", "toml"),
        "dev/questions.jsonl": jsonl([json.loads(spec_block("21", "json", 1))]),
        "pins/bge-base-en-v1.5.sha256": f"{'1' * 64}  models/bge-base-en-v1.5/onnx/model.onnx\n",
        "pins/dev.sha256": f"{'2' * 64}  data/dev/pdfs/APPLE_2022_10K.pdf\n",
        "pins/financebench.sha256": f"{sha256_file(dataset)}  {DATASET_REL}\n",
        "pins/nemotron-nano-9b-v2-fp8.sha256": f"{'4' * 64}  config.json\n",
        "prompts/answer.txt": "A synthetic answer prompt.\n",
        "prompts/grader.txt": spec_block("11.1", "text"),
        "uv.lock": "version = 1\n",
        "docs/SPEC.md": "# A synthetic specification\n",
        "LOG.md": "# A synthetic log\n",
    }
    for rel, text in frozen.items():
        write(path / rel, text)
    shutil.copyfile(ROOT / "pyproject.toml", path / "pyproject.toml")
    assert all((path / rel).is_file() for rel in MAC_FILES)
    git(path, "init", "-q", "-b", "main")
    commit_all(path, "Add the synthetic repository")

    # SPEC 14's config/freeze.json: the sources and pins of config/eval.toml, the dataset's
    # hashes, and the hashes of the ten files.
    sources, embed, vllm = CONFIG["sources"], CONFIG["embed"], CONFIG["vllm"]
    pip_freeze = f"vllm=={vllm['version']}\n".encode()
    freeze = {
        "schema": "filings-rag-mcp/freeze/1",
        "frozen_utc": "2027-01-04T15:00:00Z",
        "dataset": {
            "repo": sources["dataset_repo"],
            "revision": sources["dataset_revision"],
            "file": DATASET_REL,
            "sha256": sha256_file(dataset),
            "question_list_sha256": hashlib.sha256(
                ("\n".join(ids) + "\n").encode("utf-8")
            ).hexdigest(),
        },
        "pdfs": {"repo": sources["pdfs_repo"], "commit": sources["pdfs_commit"]},
        "embedding": {"repo": embed["model"], "revision": embed["revision"]},
        "mac_files": {rel: sha256_file(path / rel) for rel in MAC_FILES},
        "host": {
            "model": {
                "repo": vllm["model_repo"],
                "revision": vllm["model_revision"],
                "dir": vllm["model_dir"],
                "pins": vllm["model_pins"],
            },
            "vllm": {
                "version": vllm["version"],
                "env": vllm["env"],
                "pip_freeze_sha256": hashlib.sha256(pip_freeze).hexdigest(),
            },
        },
    }
    write(path / "config/freeze.json", json.dumps(freeze, indent=2) + "\n")
    write(path / "docs/amendments.json", "[]\n")
    freeze_commit = commit_all(path, "Freeze")

    for rel, content in files.items():
        text = jsonl(content) if rel.endswith(".jsonl") else json.dumps(content, indent=2) + "\n"
        write(path / rel, text)
    return freeze_commit


def enter(mp: pytest.MonkeyPatch, repo: Path) -> None:
    """From here on, run from repo, with git seeing no global or system configuration."""
    for name, value in GIT_ENV.items():
        mp.setenv(name, value)
    for name in GIT_UNSET:
        mp.delenv(name, raising=False)
    mp.chdir(repo)


@dataclass(frozen=True)
class Ran:
    """A repository of T17.6, T17.7, T17.9 or T17.10 after one run of filings.summary.main([])."""

    repo: Path
    freeze_commit: str
    returned: object  # the value that main returned, or the exception that it raised
    summary: dict | None  # results/summary.json, if main wrote it
    expected: dict  # TESTING's values, all but meta
    logged: tuple[tuple[str, int, str], ...]  # (logger, level, message) of each record


class Kept(logging.Handler):
    """Keeps every record that it handles."""

    def __init__(self) -> None:
        super().__init__(logging.NOTSET)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def run_once(repo: Path, files: dict[str, list | dict], expected: dict) -> Ran:
    freeze_commit = make_repo(repo, files)
    logger = logging.getLogger("filings.summary")
    kept, level = Kept(), logger.level
    logger.addHandler(kept)
    logger.setLevel(logging.DEBUG)  # whatever the logging configuration around the test
    try:
        with pytest.MonkeyPatch.context() as mp:
            enter(mp, repo)
            try:
                returned: object = filings.summary.main([])
            except Exception as exc:  # reported by every test that reads the summary
                returned = exc
    finally:
        logger.removeHandler(kept)
        logger.setLevel(level)
    logged = tuple((r.name, r.levelno, r.getMessage()) for r in kept.records)
    written = repo / SUMMARY
    summary = json.loads(written.read_text(encoding="utf-8")) if written.exists() else None
    return Ran(repo, freeze_commit, returned, summary, expected, logged)


def warnings_of(ran: Ran) -> list[str]:
    """The messages of the WARNING records of the logger filings.summary, in order."""
    return [
        message
        for name, level, message in ran.logged
        if name == "filings.summary" and level == logging.WARNING
    ]


def summary_of(ran: Ran) -> dict:
    """The summary that main wrote; fails when main raised or wrote none."""
    if isinstance(ran.returned, Exception):
        pytest.fail(f"filings.summary.main([]) raised {ran.returned!r}")
    if ran.summary is None:
        pytest.fail(f"filings.summary.main([]) returned {ran.returned!r} and wrote no {SUMMARY}")
    return ran.summary


# --- Comparison, with the tolerances of T17.6 ----------------------------------------------


def tolerance(path: str) -> float:
    """T17.6: kappa to 1e-15; the Tango bounds and the Newcombe d and bounds (those of
    grader_agreement) to 1e-9; fractions, and every other float, to 1e-12."""
    if path.endswith("numeric_kappa"):
        return 1e-15
    if "ci95_tango_points" in path or "grader_agreement" in path:
        return 1e-9
    return 1e-12


def differences(actual: object, expected: object, path: str) -> list[str]:
    """Every place where actual differs from expected. An object must have exactly the
    expected keys, and a list the expected length; floats are compared with the tolerance of
    their path, and ints, strings, booleans and null exactly, type included."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [f"{path}: {actual!r} is not an object"]
        found = []
        if set(actual) != set(expected):
            found.append(f"{path}: keys {sorted(actual)}, expected {sorted(expected)}")
        for key, value in expected.items():
            if key in actual:
                found += differences(actual[key], value, f"{path}.{key}")
        return found
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return [f"{path}: {actual!r}, expected {expected!r}"]
        found = []
        for index, (got, want) in enumerate(zip(actual, expected, strict=True)):
            found += differences(got, want, f"{path}[{index}]")
        return found
    if isinstance(expected, float):
        limit = tolerance(path)
        number = isinstance(actual, int | float) and not isinstance(actual, bool)
        if number and abs(actual - expected) <= limit:
            return []
        return [f"{path}: {actual!r}, expected {expected!r} (tolerance {limit:g})"]
    if type(actual) is not type(expected) or actual != expected:
        return [f"{path}: {actual!r}, expected {expected!r}"]
    return []


def assert_values(actual: object, expected: object, path: str) -> None:
    found = differences(actual, expected, path)
    assert not found, "\n".join(found)


def assert_object(
    actual: object,
    expected: dict,
    path: str,
    *,
    only: Iterable[str] | None = None,
    without: Iterable[str] = (),
) -> None:
    """actual against expected, on the keys `only`, or on every key but `without`, in which
    case the object's keys must also be exactly those expected."""
    if not isinstance(actual, dict):
        pytest.fail(f"{path}: {actual!r} is not an object")
    names = [name for name in (expected if only is None else only) if name not in without]
    found = []
    if only is None and set(actual) != set(expected):
        found.append(f"{path}: keys {sorted(actual)}, expected {sorted(expected)}")
    picked = {name: actual[name] for name in names if name in actual}
    found += differences(picked, {name: expected[name] for name in names}, path)
    assert not found, "\n".join(found)


def run_entries(runs: object, key: tuple[str, str]) -> dict:
    """The one entry of runs for <setting>/<run>."""
    assert isinstance(runs, list), runs
    found = [entry for entry in runs if (entry.get("setting"), entry.get("run")) == key]
    assert len(found) == 1, f"{len(found)} entries of runs for {key[0]}/{key[1]}"
    return found[0]


def assert_run(
    ran: Ran,
    key: tuple[str, str],
    *,
    only: Iterable[str] | None = None,
    without: Iterable[str] = (),
) -> None:
    actual = run_entries(summary_of(ran).get("runs"), key)
    expected = run_entries(ran.expected["runs"], key)
    assert_object(actual, expected, f"runs[{key[0]}/{key[1]}]", only=only, without=without)


def assert_top(
    ran: Ran, name: str, *, only: Iterable[str] | None = None, without: Iterable[str] = ()
) -> None:
    summary = summary_of(ran)
    assert name in summary, f"no {name} in {SUMMARY}"
    assert_object(summary[name], ran.expected[name], name, only=only, without=without)


# --- Expected values of TESTING 17 ---------------------------------------------------------

SECTION_17 = doc_section(TESTING, "17")


def code_span(start: str) -> str:
    """The one code span of TESTING 17 that begins with start, without its backticks."""
    spans = re.findall("`(" + re.escape(start) + "[^`]*)`", SECTION_17)
    assert len(spans) == 1, f"{len(spans)} code spans of TESTING 17 begin with {start!r}"
    return spans[0]


VERDICT_TEXT = code_span("Provisional: grader not validated on non-numeric questions. ")
REPEAT_ENDING = "(from the repeat run haiku-1-repeat)."
# The copy with 39 rows: the text above without its last sentence.
VERDICT_TEXT_39 = VERDICT_TEXT[: VERDICT_TEXT.index(REPEAT_ENDING) + len(REPEAT_ENDING)]
NO_VERDICT_TEXT = code_span("No verdict: ")
VERDICT_TEXT_T17_7 = code_span("Inconclusive (grader): ")

LABELS = {name: run["label"] for name, run in CONFIG["runs"].items()}
A_LABEL = "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens"
B_LABEL = "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens"
CLAUDE_BASIS = "list price, from the usage of every attempt, including retried attempts"
GPU_BASIS = (
    "GPU wall-clock hours × $0.8048 per hour (AWS price list, read 2026-12-15), "
    "GPU assumed busy the whole time, at stock clocks"
)
NEMOTRON_WHERE = "on the GPU host over the loopback address, 8 requests in flight"
CLAUDE_WHERE = "from the Mac over the internet to the API, 8 requests in flight"
GPU_CLOCKS = (
    "stock: every clock lock reset before the session; the SM clocks and clock event "
    "reasons sampled during the runs are in the run meta"
)
PRICES = [
    {
        "item": "claude-haiku-5-5",
        "price": "$0.10 / $0.50 per million input / output tokens",
        "date": "2026-11-03",
    },
    {
        "item": "claude-opus-5-5",
        "price": "$4.00 / $20.00 per million input / output tokens",
        "date": "2026-11-03",
    },
    {
        "item": "Message Batches API",
        "price": "50 % of the list price, for the grader",
        "date": "2026-11-03",
    },
    {"item": "g6.xlarge, us-east-1, on-demand", "price": "$0.8048 per hour", "date": "2026-12-15"},
]
SUMMARY_KEYS = {
    "schema",
    "meta",
    "questions",
    "runs",
    "retrieval",
    "main_comparison",
    "other_comparisons",
    "grader_checks",
    "grader",
    "spend_usd",
    "prices",
}
GRADER_CHECK_KEYS = {
    "numeric_agreement",
    "numeric_agreement_by_run",
    "numeric_kappa",
    "blind_agreement",
    "grader_repeat_changes",
}
IMPUTATION_RULES = ("primary", "favouring_nemotron", "refusals_count")
CITATION_KEYS = ("citation_correct", "citation_correct_among_correct", "no_valid_citation")

# wilson(k, n) of T13.1, from the tables of T17.6 and T17.7.
WILSON = {
    (86, 150): [0.4933252687249978, 0.6496790954343509],
    (115, 150): [0.6928421847843321, 0.827173684886027],
    (112, 150): [0.6715059067359274, 0.8095087727091548],
    (65, 112): [0.48778518470055554, 0.6675995988065427],
    (90, 112): [0.7204588948082169, 0.8665502873297101],
    (85, 112): [0.6719789337053856, 0.8287053687063756],
    (8, 15): [0.30116980025498397, 0.7519046463426261],
    (12, 15): [0.5481455128483065, 0.9295245065301844],
    (11, 15): [0.4804956594401944, 0.8910254667430763],
    (4, 9): [0.1887785210976646, 0.733348706504507],
    (7, 9): [0.4525889691069889, 0.9367748928821533],
    (6, 9): [0.35420213558039626, 0.8794161816130891],
    (9, 14): [0.38764423103907397, 0.8365526824644587],
    (6, 14): [0.2138079890447412, 0.6740935542034925],
    (10, 14): [0.4535091567010682, 0.8827862135542308],
    (26, 50): [0.38511744890044614, 0.6520286471342195],
    (30, 50): [0.46181437747589366, 0.7239161026974346],
    (39, 50): [0.6475845041874633, 0.8724608402978559],
    (38, 50): [0.6258731624205708, 0.8570260860300827],
    (40, 50): [0.6696289406777459, 0.8875624998422389],
    (37, 50): [0.6044684273515116, 0.8412847250644762],
    (35, 50): [0.562496495355466, 0.8089644649911906],
    (53, 60): [0.7782121197582914, 0.9423227935994397],
    (15, 20): [0.531299122381256, 0.8881382985923343],
    (20, 20): [0.8388748419471806, 1.0],
    (18, 20): [0.6989663547715127, 0.9721335187862318],
    (39, 39): [0.9103331462924286, 1.0],
    (7, 7): [0.6456695649333126, 1.0],
    (16, 16): [0.8063923194655636, 1.0],
    (110, 150): [0.657385499510917, 0.7976283864506474],
    (135, 150): [0.8415651883318528, 0.9384586161736859],
    (81, 112): [0.6340021985730062, 0.7976222000578225],
    (101, 112): [0.8326536744357278, 0.9442702430997637],
    (14, 15): [0.7018347012621998, 0.9881331045067314],
    (8, 9): [0.565000294423344, 0.980109112361455],
    (11, 14): [0.524107694133997, 0.9242861328730682],
    (12, 14): [0.6005862050302965, 0.9599060787285351],
    (36, 50): [0.5833487630404344, 0.8252582933408877],
    (45, 50): [0.7863976856252034, 0.9565242350681096],
    (15, 16): [0.7167126242970107, 0.9888806552353575],
    (19, 20): [0.763868806553258, 0.9911185511992046],
    (107, 116): [0.8591003375006443, 0.9586467173531092],
}

# The figures of each run of T17.6 and the shared runs of T17.7, by TESTING's tables.
RUN_FIGURES = {
    ("single", "nemotron-off"): {
        "status": (147, 0, 1, 2, 0),
        "labels": (86, 54, 6, 1),
        "accuracy": 86,
        "by_doc_type": (65, 8, 4, 9),
        "by_question_type": (26, 30, 30),
        "rates": (0.04, 0.0),
        "no_valid": (0.0, 141),
        "latency": (0.5, 0.5, 3.0, 3.0, 147),
        "tokens": (6000.0, 250.0),
        "cost": (4.024, None),
    },
    ("single", "haiku-1"): {
        "status": (144, 0, 0, 6, 0),
        "labels": (115, 29, 0, 0),
        "accuracy": 115,
        "by_doc_type": (90, 12, 7, 6),
        "by_question_type": (39, 38, 38),
        "rates": (0.0, 0.0),
        "no_valid": (0.0, 144),
        "latency": (2.0, 2.0, 6.0, 6.0, 144),
        "tokens": (5000.0, 800.0),
        "cost": (0.9, 0.45),
    },
    ("single", "haiku-1-repeat"): {
        "status": (147, 1, 1, 1, 0),
        "labels": (112, 32, 3, 0),
        "accuracy": 112,
        "by_doc_type": (85, 11, 6, 10),
        "by_question_type": (40, 37, 35),
        "rates": (0.02, 0.006666666666666667),
        "no_valid": (0.0, 144),
        "latency": (2.0, 2.0, 6.0, 6.0, 147),
        "tokens": (5000.0, 899.3557046979865),
        "cost": (0.9496778523489933, 0.47483892617449663),
    },
    ("shared", "nemotron-off"): {
        "status": (149, 0, 0, 1, 0),
        "labels": (110, 37, 0, 2),
        "accuracy": 110,
        "by_doc_type": (81, 12, 6, 11),
        "by_question_type": (36, 37, 37),
        "rates": (0.0, 0.0),
        "no_valid": (0.0, 149),
        "latency": (0.5, 0.5, 3.0, 3.0, 149),
        "tokens": (6000.0, 250.0),
        "cost": (2.6826666666666665, None),
    },
    ("shared", "haiku"): {
        "status": (150, 0, 0, 0, 0),
        "labels": (135, 15, 0, 0),
        "accuracy": 135,
        "by_doc_type": (101, 14, 8, 12),
        "by_question_type": (45, 45, 45),
        "rates": (0.0, 0.0),
        "no_valid": (0.04, 150),
        "latency": (2.0, 2.0, 6.0, 6.0, 150),
        "tokens": (5000.0, 800.0),
        "cost": (0.9, 0.45),
    },
}
RUN_FIGURES[("single", "haiku-2")] = RUN_FIGURES[("single", "haiku-1")]  # its rows repeat them
# T17.10: nemotron-off-2 has every value of nemotron-off but the list cost, from its own meta,
# whose wall_seconds is 3600.0: gpu_per_1000(3600, 150) = 2012/375.
RUN_FIGURES[("single", "nemotron-off-2")] = RUN_FIGURES[("single", "nemotron-off")] | {
    "cost": (5.365333333333333, None)
}

# T17.7: citation_correct and citation_correct_among_correct, each (value, n).
T17_7_CITATIONS = {
    ("single", "nemotron-off"): ((0.6595744680851063, 141), (0.6511627906976745, 86)),
    ("single", "haiku-1"): ((0.6666666666666666, 144), (0.6695652173913044, 115)),
    ("single", "haiku-1-repeat"): ((0.6597222222222222, 144), (0.6875, 112)),
    ("single", "haiku-2"): ((0.6666666666666666, 144), (0.6695652173913044, 115)),
    ("shared", "nemotron-off"): ((0.5033557046979866, 149), (0.33636363636363636, 110)),
    ("shared", "haiku"): ((0.48, 150), (0.4444444444444444, 135)),
}


def accuracy_cell(correct: int, n: int) -> dict:
    """An accuracy cell: correct / n, with its Wilson interval."""
    return {"value": correct / n, "ci95": WILSON[(correct, n)], "correct": correct, "n": n}


def expected_run(setting: str, run: str) -> dict:
    """The entry of runs for <setting>/<run>, by RUN_FIGURES, with the strings of SPEC 17
    and 18; its citations null, as without retrieval rows (T17.6)."""
    figures = RUN_FIGURES[(setting, run)]
    nemotron = run.startswith("nemotron")
    entry = {
        "setting": setting,
        "run": run,
        "label": LABELS[run.removesuffix("-repeat")],
        "status_counts": dict(
            zip(
                ("answered", "refused", "no_answer", "error", "not_run"),
                figures["status"],
                strict=True,
            )
        ),
        "label_counts": dict(
            zip(("correct", "incorrect", "declined", "ungraded"), figures["labels"], strict=True)
        ),
        "accuracy": accuracy_cell(figures["accuracy"], 150),
        "by_doc_type": {
            doc_type: accuracy_cell(correct, n)
            for (doc_type, n), correct in zip(
                DOC_TYPES.items(), figures["by_doc_type"], strict=True
            )
        },
        "by_question_type": {
            question_type: accuracy_cell(correct, 50)
            for question_type, correct in zip(
                QUESTION_TYPES, figures["by_question_type"], strict=True
            )
        },
        "declined_rate": figures["rates"][0],
        "refused_rate": figures["rates"][1],
        "citation_correct": {"value": None, "n": None},
        "no_valid_citation": {"value": figures["no_valid"][0], "n": figures["no_valid"][1]},
        "citation_correct_among_correct": {"value": None, "n": None},
        "latency_s": dict(
            zip(
                ("ttfa_p50", "ttfa_p90", "total_p50", "total_p90", "n"),
                figures["latency"],
                strict=True,
            )
        ),
        "tokens_mean": {"input": figures["tokens"][0], "output": figures["tokens"][1]},
        "cost_per_1000_usd": {
            "list": figures["cost"][0],
            "batch": figures["cost"][1],
            "basis": GPU_BASIS if nemotron else CLAUDE_BASIS,
        },
        "latency_where": NEMOTRON_WHERE if nemotron else CLAUDE_WHERE,
    }
    if nemotron:
        entry["gpu_clocks"] = GPU_CLOCKS
    return entry


def newcombe(d: float | None, ci95: list, n_a: int | None, n_b: int | None, disclosed) -> dict:
    """An entry of main_comparison.grader_agreement."""
    return {
        "difference_points": d,
        "ci95_points": ci95,
        "n_a": n_a,
        "n_b": n_b,
        "disclosed": disclosed,
    }


def comparison(
    setting: str,
    a: str,
    b: str,
    subset: str | None = None,
    d: float | None = None,
    bootstrap: tuple = (None, None),
    flips: int | None = None,
) -> dict:
    """An entry of other_comparisons."""
    return {
        "setting": setting,
        "a": a,
        "b": b,
        "subset": subset,
        "difference_points": d,
        "ci95_bootstrap_points": list(bootstrap),
        "flips": flips,
    }


# The seven subsets of other_comparisons: (subset, d, bootstrap).
T17_6_SUBSETS = (
    ("10k", -17.857142857142858, (-26.785714285714285, -8.928571428571429)),
    ("10q", -20.0, (-46.666666666666664, 6.666666666666667)),
    ("8k", -22.22222222222222, (-66.66666666666667, 22.22222222222222)),
    ("Earnings", -7.142857142857143, (-28.571428571428573, 14.285714285714286)),
    ("domain-relevant", -28.0, (-40.0, -16.0)),
    ("metrics-generated", -14.0, (-28.0, 0.0)),
    ("novel-generated", -10.0, (-26.0, 4.0)),
)
NOT_GRADED_SUBSETS = (
    ("10k", -22.321428571428573, (-30.357142857142858, -15.178571428571429)),
    ("10q", -26.666666666666668, (-53.333333333333336, -6.666666666666667)),
    ("8k", -33.333333333333336, (-66.66666666666667, -11.11111111111111)),
    ("Earnings", 21.428571428571427, (0.0, 42.857142857142854)),
    ("domain-relevant", -26.0, (-40.0, -12.0)),
    ("metrics-generated", -16.0, (-28.0, -4.0)),
    ("novel-generated", -16.0, (-28.0, -4.0)),
)


def other_comparisons(b: str, subsets: tuple, nemotron: str = "nemotron-off") -> list[dict]:
    """The thirteen entries, in SPEC 13's order, with b the run that stands for haiku-1 and
    nemotron the one that stands for single/nemotron-off, and the six entries without a
    subset null (T17.6). The fifth, nemotron-off-2 against nemotron-off, comes right after
    haiku-2's and always names those two runs, with null figures whenever SPEC 13 does not
    make it: in T17.6's fixture, which has no nemotron-off-2, and in T17.10's copy, in which
    nemotron-off-repeat stands in (SPEC 17)."""
    return [
        comparison("single", "nemotron-on", b),
        comparison("single", "sonnet", b),
        comparison("single", "nemotron-on", nemotron),
        comparison("single", "haiku-2", b),
        comparison("single", "nemotron-off-2", "nemotron-off"),
        comparison("shared", "nemotron-off", "haiku"),
        *(comparison("single", nemotron, b, *subset) for subset in subsets),
    ]


def by_run(setting: str, run: str, agree: int, n: int, unparsed: int = 0, ungraded: int = 0):
    """An entry of grader_checks.numeric_agreement_by_run."""
    return {
        "setting": setting,
        "run": run,
        "value": agree / n,
        "ci95": WILSON[(agree, n)],
        "agree": agree,
        "n": n,
        "unparsed": unparsed,
        "ungraded": ungraded,
    }


def grader_figures(grades: int, ungraded: int, max_tokens: int, usd: float, per: float) -> dict:
    return {
        "grades": grades,
        "ungraded": ungraded,
        "max_tokens_ungraded": max_tokens,
        "usd": usd,
        "usd_per_grade": per,
    }


def expected_t17_6(variant: str) -> dict:
    """TESTING's values of T17.6, for the fixture or one of its two copies; all but meta."""
    runs = [expected_run(*key) for key in T17_6_RUN_KEYS]
    imputed = {
        "a": {"error": 2, "no_answer": 1, "ungraded": 1},
        "b": {"error": 1, "refused": 1, "no_answer": 1},
    }
    main = {
        "a": "nemotron-off",
        "b": "haiku-1",
        "a_label": A_LABEL,
        "b_label": B_LABEL,
        "difference_points": -19.333333333333332,
        "ci95_bootstrap_points": [-27.333333333333332, -11.333333333333334],
        "ci95_tango_points": [-27.76168740115337, -11.13632035639141],
        "margin_points": 10,
        "verdict": "inconclusive",
        "provisional": True,
        "from_repeat": True,
        "verdict_text": VERDICT_TEXT,
        "favouring_nemotron": {
            "difference_points": -14.666666666666666,
            "ci95_bootstrap_points": [-22.666666666666668, -7.333333333333333],
            "ci95_tango_points": [-22.70280605089480, -6.98053345128975],
            "verdict": "inconclusive",
        },
        "grader_agreement": {
            "numeric_checker": newcombe(
                -15.0, [-38.02896402439600, 9.39194868226772], 20, 20, True
            ),
            "blind": newcombe(None, [None, None], None, None, None),
        },
        "sensitivity": {"refusals_count": "inconclusive", "numeric_checker": "inferior"},
        "mcnemar_p": 1.5374090196473844e-05,
        "imputed_rows": {rule: copy.deepcopy(imputed) for rule in IMPUTATION_RULES},
    }
    checks = {
        "numeric_agreement": {
            "value": 0.8833333333333333,
            "ci95": WILSON[(53, 60)],
            "agree": 53,
            "n": 60,
        },
        "numeric_agreement_by_run": [
            by_run("single", "nemotron-off", 15, 20),
            by_run("single", "haiku-1", 20, 20),
            by_run("single", "haiku-1-repeat", 18, 20),
        ],
        "numeric_kappa": 0.7245901639344262,
        "blind_agreement": None,
        "grader_repeat_changes": None,
    }
    expected = {
        "schema": "filings-rag-mcp/summary/1",
        "questions": 150,
        "runs": runs,
        "retrieval": {},
        "main_comparison": main,
        "other_comparisons": other_comparisons("haiku-1-repeat", T17_6_SUBSETS),
        "grader_checks": checks,
        "grader": grader_figures(438, 1, 1, 1.47884, 0.0033763470319634705),
        "spend_usd": 0.0,
        "prices": copy.deepcopy(PRICES),
    }
    if variant == "numeric-39-rows":
        checks["numeric_agreement"] = {
            "value": 1.0,
            "ci95": [0.9103331462924286, 1.0],
            "agree": 39,
            "n": 39,
        }
        checks["numeric_agreement_by_run"] = [
            by_run("single", "nemotron-off", 7, 7),
            by_run("single", "haiku-1", 16, 16),
            by_run("single", "haiku-1-repeat", 16, 16),
        ]
        checks["numeric_kappa"] = None
        main["grader_agreement"]["numeric_checker"] = newcombe(
            0.0, [-35.43304350666874, 19.36076805344365], 7, 16, False
        )
        main["sensitivity"]["numeric_checker"] = "inconclusive"
        main["verdict_text"] = VERDICT_TEXT_39
    elif variant == "repeat-not-graded":
        repeat = runs[2]
        repeat["label_counts"] = dict.fromkeys(("correct", "incorrect", "declined", "ungraded"))
        cells = [
            repeat["accuracy"],
            *repeat["by_doc_type"].values(),
            *repeat["by_question_type"].values(),
        ]
        for cell in cells:
            cell |= {"value": None, "ci95": [None, None], "correct": None}
        repeat["declined_rate"] = None
        main |= {
            "difference_points": -23.333333333333332,
            "ci95_bootstrap_points": [-30.0, -16.666666666666668],
            "ci95_tango_points": [-30.71578152156679, -17.28263151139730],
            "verdict": "no verdict",
            "provisional": False,
            "from_repeat": False,
            "verdict_text": NO_VERDICT_TEXT,
            "favouring_nemotron": {
                "difference_points": -16.666666666666668,
                "ci95_bootstrap_points": [-23.333333333333332, -10.0],
                "ci95_tango_points": [-24.00633309339030, -10.21064060449163],
                "verdict": "inconclusive",
            },
            "mcnemar_p": 5.820766091346741e-11,
        }
        main["grader_agreement"]["numeric_checker"] = newcombe(
            -25.0, [-46.87008776187440, -3.77654455666304], 20, 20, False
        )
        for rule in IMPUTATION_RULES:
            main["imputed_rows"][rule]["b"] = {"error": 6}
        expected["other_comparisons"] = other_comparisons("haiku-1", NOT_GRADED_SUBSETS)
        checks["numeric_agreement"] = {
            "value": 0.875,
            "ci95": [0.738878801611489, 0.945404997490546],
            "agree": 35,
            "n": 40,
        }
        checks["numeric_agreement_by_run"][2] = {
            "setting": "single",
            "run": "haiku-1-repeat",
            "value": None,
            "ci95": [None, None],
            "agree": 0,
            "n": 0,
            "unparsed": 0,
            "ungraded": 0,
        }
        checks["numeric_kappa"] = 0.7432605905006419
        expected["grader"] = grader_figures(291, 1, 1, 1.03784, 0.0035664604810996562)
    else:
        assert variant == "fixture", variant
    return expected


def expected_t17_7() -> dict:
    """TESTING's values of T17.7: those of T17.6, except those of T17.7's tables."""
    expected = expected_t17_6("fixture")
    runs = expected["runs"]
    runs += [expected_run(*key) for key in T17_7_NEW_RUN_KEYS]
    for entry in runs:
        cited, among_correct = T17_7_CITATIONS[(entry["setting"], entry["run"])]
        entry["citation_correct"] = {"value": cited[0], "n": cited[1]}
        entry["citation_correct_among_correct"] = {"value": among_correct[0], "n": among_correct[1]}
    expected["retrieval"] = copy.deepcopy(RETRIEVAL)
    main = expected["main_comparison"]
    main["grader_agreement"]["blind"] = newcombe(
        -28.571428571428573, [-50.2217968009376, -4.46477505665562], 21, 21, False
    )
    main |= {
        "verdict": "inconclusive (grader)",
        "provisional": False,
        "verdict_text": VERDICT_TEXT_T17_7,
    }
    # The fourth entry and the sixth; the fifth, nemotron-off-2 against nemotron-off, keeps
    # T17.6's null figures, since T17.7's fixture has no nemotron-off-2 either.
    others = expected["other_comparisons"]
    others[3] = comparison(
        "single", "haiku-2", "haiku-1-repeat", None, 2.0, (-2.0, 6.666666666666667), flips=11
    )
    others[5] = comparison(
        "shared",
        "nemotron-off",
        "haiku",
        None,
        -16.666666666666668,
        (-24.666666666666668, -9.333333333333334),
    )
    checks = expected["grader_checks"]
    checks["numeric_agreement"] = {
        "value": 0.9224137931034483,
        "ci95": [0.8591003375006443, 0.9586467173531092],
        "agree": 107,
        "n": 116,
    }
    checks["numeric_agreement_by_run"] += [
        by_run("single", "haiku-2", 20, 20),
        by_run("shared", "nemotron-off", 15, 16, unparsed=3, ungraded=2),
        by_run("shared", "haiku", 19, 20),
    ]
    checks["numeric_kappa"] = 0.7880203045685279
    checks["blind_agreement"] = {
        "value": 0.8125,
        "ci95": [0.680601328507153, 0.8980860904515235],
        "agree": 39,
        "n": 48,
    }
    checks["grader_repeat_changes"] = {"changed": 3, "n": 48}
    expected["grader"] = grader_figures(881, 3, 2, 2.96968, 0.003370805902383655)
    expected["spend_usd"] = 4.1
    return expected


@pytest.fixture(scope="module", params=T17_6_VARIANTS)
def t17_6(request, tmp_path_factory) -> Ran:
    """T17.6's repository, or one of its two copies, after one run of main."""
    variant = request.param
    return run_once(
        tmp_path_factory.mktemp(f"t17_6_{variant}") / "repo",
        t17_6_files(variant),
        expected_t17_6(variant),
    )


@pytest.fixture(scope="module")
def t17_7(tmp_path_factory) -> Ran:
    """T17.7's repository after one run of main."""
    return run_once(tmp_path_factory.mktemp("t17_7") / "repo", t17_7_files(), expected_t17_7())


def check_returns_0_and_keys(ran: Ran, names: tuple[str, ...]) -> None:
    assert ran.returned == 0
    summary = summary_of(ran)
    assert set(summary) == SUMMARY_KEYS
    assert_object(summary, ran.expected, "summary", only=names)


def check_meta(ran: Ran) -> None:
    meta = summary_of(ran).get("meta")
    assert isinstance(meta, dict), meta
    assert set(meta) == META_KEYS
    assert git(ran.repo, "rev-parse", "HEAD").strip() == ran.freeze_commit  # HEAD is F
    expected = {
        "command": ["filings.summary"],
        "freeze_commit": ran.freeze_commit,
        "head": ran.freeze_commit,
        "freeze_sha256": sha256_file(ran.repo / "config/freeze.json"),
        "amendments": [],
    }
    assert {key: meta[key] for key in expected} == expected
    for key in ("started_utc", "ended_utc"):  # SPEC 16: YYYY-MM-DDTHH:MM:SSZ
        value = meta[key]
        assert isinstance(value, str), (key, value)
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value), (key, value)


def check_runs_in_order(ran: Ran) -> None:
    runs = summary_of(ran).get("runs")
    assert isinstance(runs, list), runs
    found = [(entry.get("setting"), entry.get("run")) for entry in runs]
    assert found == [(entry["setting"], entry["run"]) for entry in ran.expected["runs"]]


def check_by_run(ran: Ran) -> None:
    checks = summary_of(ran).get("grader_checks")
    assert isinstance(checks, dict), checks
    assert set(checks) == GRADER_CHECK_KEYS
    keys = list(checks)  # SPEC 17: right after numeric_agreement
    assert keys[keys.index("numeric_agreement_by_run") - 1] == "numeric_agreement", keys
    assert_values(
        checks["numeric_agreement_by_run"],
        ran.expected["grader_checks"]["numeric_agreement_by_run"],
        "grader_checks.numeric_agreement_by_run",
    )


def main_comparison_of(ran: Ran) -> dict:
    main = summary_of(ran).get("main_comparison")
    if not isinstance(main, dict):
        pytest.fail(f"main_comparison: {main!r} is not an object")
    return main


# --- T17.6 and its two copies ---------------------------------------------------------------


def test_t17_6_returns_0_and_writes_the_keys_of_spec_17(t17_6):
    """T17.6 and its copies (SPEC 17, 23.1): main returns 0 and writes results/summary.json
    with exactly the keys of SPEC 17; its schema, questions, retrieval ({}, with no
    retrieval file) and spend_usd (0, with no ledger)."""
    check_returns_0_and_keys(t17_6, ("schema", "questions", "retrieval", "spend_usd"))


def test_t17_6_meta(t17_6):
    """T17.6 and its copies (SPEC 16, 17): meta has exactly the keys of SPEC 16's first table,
    the command ["filings.summary"], F as freeze_commit and head, the SHA-256 of
    config/freeze.json and no amendment; its two times are in SPEC 16's form."""
    check_meta(t17_6)


def test_t17_6_runs_in_order(t17_6):
    """T17.6 and its copies (SPEC 17): runs holds nemotron-off, haiku-1 and its repeat right
    after it, in that order, all in the single setting."""
    check_runs_in_order(t17_6)


@pytest.mark.parametrize("run", ["nemotron-off", "haiku-1", "haiku-1-repeat"])
def test_t17_6_run_entry(t17_6, run):
    """T17.6 and its copies (SPEC 12.1 to 12.5, 13, 17): a run's entry, all but its cost:
    its keys, label, status and label counts, accuracy cells with their Wilson intervals,
    rates, citations, latency, mean tokens, and the strings of SPEC 17 and 18."""
    assert_run(t17_6, ("single", run), without=("cost_per_1000_usd",))


@pytest.mark.parametrize("run", ["nemotron-off", "haiku-1", "haiku-1-repeat"])
def test_t17_6_cost_per_1000_questions(t17_6, run):
    """T17.6 and its copies (SPEC 12.6, 17, 23.1): a run's cost per 1,000 questions, over
    the requests that succeeded; Nemotron's from the wall_seconds of its meta, never from
    the decoy rows under data/runs/."""
    assert_run(t17_6, ("single", run), only=("cost_per_1000_usd",))


def test_t17_6_main_comparison(t17_6):
    """T17.6 and its copies (SPEC 13, 17, 18): main_comparison, all but its grader agreement
    and verdict text: the runs in use, d with its bootstrap and Tango intervals, the
    verdicts, sensitivity, McNemar's p and the imputed rows."""
    assert_object(
        main_comparison_of(t17_6),
        t17_6.expected["main_comparison"],
        "main_comparison",
        without=("grader_agreement", "verdict_text"),
    )


def test_t17_6_grader_agreement(t17_6):
    """T17.6 and its copies (SPEC 13, 18): main_comparison.grader_agreement, the Newcombe d
    and interval of each check, its n and whether it is disclosed."""
    assert_values(
        main_comparison_of(t17_6).get("grader_agreement"),
        t17_6.expected["main_comparison"]["grader_agreement"],
        "main_comparison.grader_agreement",
    )


def test_t17_6_verdict_text(t17_6):
    """T17.6 and its copies (SPEC 13, 18, 23.1): the verdict text, the repeat ending before
    the wording's full stop, and the sentence of each disclosed check."""
    expected = t17_6.expected["main_comparison"]["verdict_text"]
    assert main_comparison_of(t17_6).get("verdict_text") == expected


def test_t17_6_other_comparisons(t17_6):
    """T17.6 and its copies (SPEC 13, 17): the thirteen other comparisons, in order; null
    figures for a run not made, nemotron-off-2 against nemotron-off fifth among them, and the
    bootstrap of each subset."""
    summary = summary_of(t17_6)
    assert_values(
        summary.get("other_comparisons"),
        t17_6.expected["other_comparisons"],
        "other_comparisons",
    )


def test_t17_6_grader_checks(t17_6):
    """T17.6 and its copies (SPEC 11.2 to 11.4, 17): the pooled numeric agreement with its
    Wilson interval, kappa, and no blind agreement or grader repeat."""
    assert_top(
        t17_6,
        "grader_checks",
        only=("numeric_agreement", "numeric_kappa", "blind_agreement", "grader_repeat_changes"),
    )


def test_t17_6_numeric_agreement_by_run(t17_6):
    """T17.6 and its copies (SPEC 11.2, 17): numeric_agreement_by_run, right after
    numeric_agreement: one entry per run with rows in numeric.jsonl, in the order of runs."""
    check_by_run(t17_6)


def test_t17_6_grader(t17_6):
    """T17.6 and its copies (SPEC 11.1, 12.6, 17): the grades, those ungraded, those for
    max_tokens, and their cost."""
    assert_top(t17_6, "grader")


def test_t17_6_prices(t17_6):
    """T17.6 and its copies (SPEC 17, 23.3): the prices used, in SPEC 17's order."""
    assert_values(summary_of(t17_6).get("prices"), t17_6.expected["prices"], "prices")


# --- T17.7 -----------------------------------------------------------------------------------

T17_7_IDS = [f"{setting}-{run}" for setting, run in T17_7_RUN_KEYS]


def test_t17_7_returns_0_and_writes_the_keys_of_spec_17(t17_7):
    """T17.7 (SPEC 17, 23.1): main returns 0 and writes results/summary.json with exactly
    the keys of SPEC 17; its schema and questions."""
    check_returns_0_and_keys(t17_7, ("schema", "questions"))


def test_t17_7_meta(t17_7):
    """T17.7 (SPEC 16, 17): meta as in T17.6."""
    check_meta(t17_7)


def test_t17_7_runs_in_order(t17_7):
    """T17.7 (SPEC 17): T17.6's three runs, then single/haiku-2, shared/nemotron-off and
    shared/haiku."""
    check_runs_in_order(t17_7)


@pytest.mark.parametrize("key", T17_7_RUN_KEYS, ids=T17_7_IDS)
def test_t17_7_run_entry(t17_7, key):
    """T17.7 (SPEC 12.1, 12.4, 12.5, 13, 17): a run's entry, all but its cost and its
    citations; the shared runs among them."""
    assert_run(t17_7, key, without=("cost_per_1000_usd", *CITATION_KEYS))


@pytest.mark.parametrize("key", T17_7_RUN_KEYS, ids=T17_7_IDS)
def test_t17_7_citations(t17_7, key):
    """T17.7 (SPEC 12.3, 16, 17): a run's citation figures, from the pages of the passages
    in results/retrieval/<setting>.jsonl."""
    assert_run(t17_7, key, only=CITATION_KEYS)


@pytest.mark.parametrize("key", T17_7_RUN_KEYS, ids=T17_7_IDS)
def test_t17_7_cost_per_1000_questions(t17_7, key):
    """T17.7 (SPEC 12.6, 17, 23.1): a run's cost per 1,000 questions; each Nemotron run's
    from the wall_seconds of its own meta."""
    assert_run(t17_7, key, only=("cost_per_1000_usd",))


def test_t17_7_retrieval(t17_7):
    """T17.7 (SPEC 12.2, 17, 23.1): retrieval holds single then shared, each copied from
    the overall of its summary file."""
    retrieval = summary_of(t17_7).get("retrieval")
    assert isinstance(retrieval, dict), retrieval
    assert list(retrieval) == ["single", "shared"]
    assert_values(retrieval, t17_7.expected["retrieval"], "retrieval")


def test_t17_7_main_comparison(t17_7):
    """T17.7 (SPEC 13, 17, 18): main_comparison, all but its grader agreement and verdict
    text: the verdict inconclusive (grader), not provisional, from the repeat."""
    assert_object(
        main_comparison_of(t17_7),
        t17_7.expected["main_comparison"],
        "main_comparison",
        without=("grader_agreement", "verdict_text"),
    )


def test_t17_7_grader_agreement(t17_7):
    """T17.7 (SPEC 11.3, 13, 18): the blind check, from the all cells of nemotron-off and
    haiku-1 in blind-summary.json, and the numeric check, still disclosed."""
    assert_values(
        main_comparison_of(t17_7).get("grader_agreement"),
        t17_7.expected["main_comparison"]["grader_agreement"],
        "main_comparison.grader_agreement",
    )


def test_t17_7_verdict_text(t17_7):
    """T17.7 (SPEC 13, 18, 23.1): the wording of inconclusive (grader), the repeat ending
    before its full stop, then the disclosed numeric check; never provisional."""
    expected = t17_7.expected["main_comparison"]["verdict_text"]
    assert main_comparison_of(t17_7).get("verdict_text") == expected


def test_t17_7_other_comparisons(t17_7):
    """T17.7 (SPEC 13, 17): the thirteen other comparisons, with haiku-2 against the repeat
    and its flips fourth, nemotron-off-2 against nemotron-off fifth with null figures, and the
    shared runs sixth."""
    assert_values(
        summary_of(t17_7).get("other_comparisons"),
        t17_7.expected["other_comparisons"],
        "other_comparisons",
    )


def test_t17_7_grader_checks(t17_7):
    """T17.7 (SPEC 11.2, 17): the numeric agreement and kappa, pooled over every row whose
    agree is not null, the shared runs and haiku-2 included."""
    assert_top(t17_7, "grader_checks", only=("numeric_agreement", "numeric_kappa"))


def test_t17_7_blind_agreement(t17_7):
    """T17.7 (SPEC 11.3, 17): blind_agreement, copied from pooled.all of blind-summary.json."""
    assert_top(t17_7, "grader_checks", only=("blind_agreement",))


def test_t17_7_grader_repeat_changes(t17_7):
    """T17.7 (SPEC 11.4, 17): the labels of grader-repeat.jsonl that differ from the first
    grades, of the 48 items."""
    assert_top(t17_7, "grader_checks", only=("grader_repeat_changes",))


def test_t17_7_numeric_agreement_by_run(t17_7):
    """T17.7 (SPEC 11.2, 17): six entries, in the order of runs, with the rows left out of
    shared/nemotron-off counted as unparsed and ungraded."""
    check_by_run(t17_7)


def test_t17_7_grader(t17_7):
    """T17.7 (SPEC 11.1, 12.6, 17): the grades of the six runs; the max_tokens count leaves
    out the grade whose failures are errored."""
    assert_top(t17_7, "grader")


def test_t17_7_spend_usd(t17_7):
    """T17.7 (SPEC 15, 17): spend_usd, the total of T15.2's first ledger."""
    assert_values(summary_of(t17_7).get("spend_usd"), t17_7.expected["spend_usd"], "spend_usd")


def test_t17_7_prices(t17_7):
    """T17.7 (SPEC 17, 23.3): the prices used, the Haiku model once for its four runs."""
    assert_values(summary_of(t17_7).get("prices"), t17_7.expected["prices"], "prices")


# --- T17.8: faults, each one change to a fixture's files ------------------------------------


def row_index(rows: list[dict], **values: object) -> int:
    """The index of the one row with these values."""
    found = [k for k, row in enumerate(rows) if all(row[n] == v for n, v in values.items())]
    assert len(found) == 1, (values, found)
    return found[0]


def write_twice(rows: list[dict], **values: object) -> None:
    """The row with these values written twice, the copy right after it."""
    k = row_index(rows, **values)
    rows.insert(k + 1, copy.deepcopy(rows[k]))


def take_out(rows: list[dict], **values: object) -> None:
    del rows[row_index(rows, **values)]


def grader_key_twice(files: dict) -> None:
    write_twice(files[GRADER], setting="single", run="nemotron-off", id=qid(2))


def repeat_row_twice(files: dict) -> None:
    write_twice(files[answers_path("single", "haiku-1-repeat")], id=qid(3))


def haiku_1_row_missing(files: dict) -> None:
    take_out(files[answers_path("single", "haiku-1")], id=qid(150))


def ids_not_in_the_list(files: dict) -> None:
    rows = files[answers_path("single", "nemotron-off")]
    row = rows[row_index(rows, id=qid(2))]
    rows += [copy.deepcopy(row) | {"id": f"financebench_id_{n}"} for n in (99999, 99998)]


def nemotron_off_q7_timeout(files: dict) -> None:
    rows = files[answers_path("single", "nemotron-off")]
    rows[row_index(rows, id=qid(7))]["status"] = "timeout"


def haiku_1_q141_timeout(files: dict) -> None:
    rows = files[answers_path("single", "haiku-1")]
    rows[row_index(rows, id=qid(141))]["status"] = "timeout"


def retrieval_row_missing(files: dict) -> None:
    take_out(files[RETRIEVAL_SINGLE], id=qid(5))


def retrieval_hash_differs(files: dict) -> None:
    rows = files[RETRIEVAL_SINGLE]
    rows[row_index(rows, id=qid(5))]["prompt_sha256"] = "0" * 64


def repeat_key_twice(files: dict) -> None:
    """The row of item 35 (nemotron-off, question 3) of grader-repeat.jsonl written twice."""
    item, _, run, i = blind_items()[34]
    assert (item, run, i) == (35, "nemotron-off", 3)
    write_twice(files[GRADER_REPEAT], run=run, id=qid(i))


def repeat_grade_without_first(files: dict) -> None:
    """The id of item 33's row of grader-repeat.jsonl set to that of question 7."""
    item, _, run, i = blind_items()[32]
    assert (item, run, i) == (33, "nemotron-off", 2)
    rows = files[GRADER_REPEAT]
    rows[row_index(rows, run=run, id=qid(i))]["id"] = qid(7)


# The messages: a str is the whole message; a tuple, the parts that it must contain.
GRADER_KEY_TWICE = ("results/grades/grader.jsonl", "single/nemotron-off/financebench_id_90002")
REPEAT_ROW_TWICE = (
    "results/answers/single/haiku-1-repeat.jsonl: more than one row for financebench_id_90003"
)
HAIKU_1_ROW_MISSING = "results/answers/single/haiku-1.jsonl: no row for financebench_id_90150"
IDS_NOT_IN_THE_LIST = (
    "results/answers/single/nemotron-off.jsonl: "
    "financebench_id_99998 is not a question of the question list"
)
NEMOTRON_OFF_Q7_TIMEOUT = ("single/nemotron-off", "financebench_id_90007", "timeout")
HAIKU_1_Q141_TIMEOUT = ("single/haiku-1", "financebench_id_90141", "timeout")
RETRIEVAL_NAMES = ("single/nemotron-off", "financebench_id_90005", RETRIEVAL_SINGLE)
RETRIEVAL_ROW_MISSING = (*RETRIEVAL_NAMES, "no row in")
RETRIEVAL_HASH_DIFFERS = (*RETRIEVAL_NAMES, "prompt SHA-256", "differs")
REPEAT_KEY_TWICE = (GRADER_REPEAT, "single/nemotron-off/financebench_id_90003")
REPEAT_GRADE_WITHOUT_FIRST = (GRADER_REPEAT, "single/nemotron-off/financebench_id_90007")


def fault_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, files: dict, *faults: Callable
) -> str:
    """Runs main, as T17.6, from a repository with the files changed by the faults; returns
    the message of the ValueError that main must raise, once no summary was written."""
    for fault in faults:
        fault(files)
    repo = tmp_path / "repo"
    make_repo(repo, files)
    enter(monkeypatch, repo)
    with pytest.raises(ValueError) as raised:
        filings.summary.main([])
    assert not (repo / SUMMARY).exists(), f"{SUMMARY} was written"
    return str(raised.value)


def check_message(message: str, expected: str | tuple[str, ...]) -> None:
    """The whole message when expected is a str (that of an answer file, which SPEC 17
    fixes); else each part."""
    if isinstance(expected, str):
        assert message == expected
    else:
        missing = [part for part in expected if part not in message]
        assert not missing, f"{message!r} does not contain {missing}"


def test_t17_8_a_key_twice_in_grader_jsonl(tmp_path, monkeypatch):
    """T17.8 (SPEC 16, 17, Errors, check 1): a key twice in grader.jsonl raises ValueError,
    naming the file and the key, and writes no summary."""
    message = fault_message(tmp_path, monkeypatch, t17_6_files(), grader_key_twice)
    check_message(message, GRADER_KEY_TWICE)


def test_t17_8_an_answer_row_twice(tmp_path, monkeypatch):
    """T17.8 (SPEC 17, Errors, check 2): an answer row twice, the repeat's included."""
    message = fault_message(tmp_path, monkeypatch, t17_6_files(), repeat_row_twice)
    check_message(message, REPEAT_ROW_TWICE)


def test_t17_8_an_answer_row_missing(tmp_path, monkeypatch):
    """T17.8 (SPEC 17, Errors, check 2): an answer row missing."""
    message = fault_message(tmp_path, monkeypatch, t17_6_files(), haiku_1_row_missing)
    check_message(message, HAIKU_1_ROW_MISSING)


def test_t17_8_ids_not_in_the_question_list(tmp_path, monkeypatch):
    """T17.8 (SPEC 17, Errors, check 2): two ids not in the question list; the message names
    the first in sorted order, not in file order."""
    message = fault_message(tmp_path, monkeypatch, t17_6_files(), ids_not_in_the_list)
    check_message(message, IDS_NOT_IN_THE_LIST)


def test_t17_8_a_status_not_of_spec_10_3(tmp_path, monkeypatch):
    """T17.8 (SPEC 10.3, 17, Errors, check 3): a status that SPEC 10.3 does not have, named
    with the run and the id."""
    message = fault_message(tmp_path, monkeypatch, t17_6_files(), haiku_1_q141_timeout)
    check_message(message, HAIKU_1_Q141_TIMEOUT)


def test_t17_8_no_retrieval_row(tmp_path, monkeypatch):
    """T17.8 (SPEC 12.3, 17, Errors, check 3): an answered row with no retrieval row, which
    the first run checked meets at question 5."""
    message = fault_message(tmp_path, monkeypatch, t17_7_files(), retrieval_row_missing)
    check_message(message, RETRIEVAL_ROW_MISSING)


def test_t17_8_another_prompt_hash(tmp_path, monkeypatch):
    """T17.8 (SPEC 12.3, 17, Errors, check 3): a retrieval row with another prompt SHA-256
    than the answer row's."""
    message = fault_message(tmp_path, monkeypatch, t17_7_files(), retrieval_hash_differs)
    check_message(message, RETRIEVAL_HASH_DIFFERS)


def test_t17_8_a_key_twice_in_grader_repeat_jsonl(tmp_path, monkeypatch):
    """T17.8 (SPEC 11.4, 16, 17, Errors, check 4): a key twice in grader-repeat.jsonl raises
    ValueError, naming the file and the key, and writes no summary."""
    message = fault_message(tmp_path, monkeypatch, t17_7_files(), repeat_key_twice)
    check_message(message, REPEAT_KEY_TWICE)


def test_t17_8_a_repeat_grade_with_no_first_grade(tmp_path, monkeypatch):
    """T17.8 (SPEC 11.4, 17, Errors, check 4): a row of grader-repeat.jsonl whose key has no
    row in grader.jsonl."""
    message = fault_message(tmp_path, monkeypatch, t17_7_files(), repeat_grade_without_first)
    check_message(message, REPEAT_GRADE_WITHOUT_FIRST)


def test_t17_8_order_of_the_checks_of_an_answer_file(tmp_path, monkeypatch):
    """T17.8 (SPEC 17, Errors, check 2): haiku-1's question 1 written twice and its question
    2 taken out: the row twice is found first, since the three checks of an answer file run
    in that order."""

    def first_row_twice_second_missing(files: dict) -> None:
        rows = files[answers_path("single", "haiku-1")]
        write_twice(rows, id=qid(1))
        take_out(rows, id=qid(2))

    message = fault_message(tmp_path, monkeypatch, t17_6_files(), first_row_twice_second_missing)
    check_message(
        message, "results/answers/single/haiku-1.jsonl: more than one row for financebench_id_90001"
    )


@pytest.mark.parametrize(
    ("faults", "expected"),
    [
        pytest.param(
            (grader_key_twice, haiku_1_row_missing, nemotron_off_q7_timeout),
            GRADER_KEY_TWICE,
            id="step-1-the-three-faults",
        ),
        pytest.param(
            (haiku_1_row_missing, nemotron_off_q7_timeout),
            HAIKU_1_ROW_MISSING,
            id="step-2-without-the-grader-fault",
        ),
        pytest.param((nemotron_off_q7_timeout,), NEMOTRON_OFF_Q7_TIMEOUT, id="step-3-without-both"),
    ],
)
def test_t17_8_order_grader_file_then_answer_files_then_statuses(
    tmp_path, monkeypatch, faults, expected
):
    """T17.8 (SPEC 17, Errors, checks 1 to 3): grader.jsonl comes first; then every answer
    file, before any status, though nemotron-off comes first in runs; then the statuses."""
    check_message(fault_message(tmp_path, monkeypatch, t17_6_files(), *faults), expected)


@pytest.mark.parametrize(
    ("faults", "expected"),
    [
        pytest.param(
            (retrieval_row_missing, haiku_1_q141_timeout, repeat_grade_without_first),
            RETRIEVAL_ROW_MISSING,
            id="step-1-the-three-faults",
        ),
        pytest.param(
            (haiku_1_q141_timeout, repeat_grade_without_first),
            HAIKU_1_Q141_TIMEOUT,
            id="step-2-without-the-retrieval-fault",
        ),
        pytest.param(
            (repeat_grade_without_first,), REPEAT_GRADE_WITHOUT_FIRST, id="step-3-without-both"
        ),
    ],
)
def test_t17_8_order_citations_of_a_run_then_next_statuses_then_repeat(
    tmp_path, monkeypatch, faults, expected
):
    """T17.8 (SPEC 17, Errors, checks 3 and 4): the citations of a run come before the
    statuses of the next, and grader-repeat.jsonl last."""
    check_message(fault_message(tmp_path, monkeypatch, t17_7_files(), *faults), expected)


@pytest.mark.parametrize(
    ("faults", "expected"),
    [
        pytest.param(
            (haiku_1_q141_timeout, repeat_grade_without_first, repeat_key_twice),
            HAIKU_1_Q141_TIMEOUT,
            id="step-1-the-three-faults",
        ),
        pytest.param(
            (repeat_grade_without_first, repeat_key_twice),
            REPEAT_KEY_TWICE,
            id="step-2-without-the-status",
        ),
        pytest.param(
            (repeat_grade_without_first,), REPEAT_GRADE_WITHOUT_FIRST, id="step-3-without-the-copy"
        ),
    ],
)
def test_t17_8_order_statuses_then_keys_twice_then_first_grades(
    tmp_path, monkeypatch, faults, expected
):
    """T17.8 (SPEC 17, Errors, checks 3 and 4): the statuses come first, since step 4 comes
    after step 3; then the key twice in grader-repeat.jsonl, although the row of item 33, the
    29th of the file, comes before the copy, the 31st: step 4 checks for keys twice before
    first grades; without the copy, the row of item 33."""
    files = t17_7_files()
    for fault in faults:
        fault(files)
    if repeat_key_twice in faults:  # TESTING's premise: the places of the rows in the file
        rows = files[GRADER_REPEAT]
        assert (rows[28]["run"], rows[28]["id"]) == ("nemotron-off", qid(7))  # item 33's
        assert (rows[29]["run"], rows[29]["id"]) == ("nemotron-off", qid(3))  # item 35's
        assert rows[30] == rows[29]  # the copy
    check_message(fault_message(tmp_path, monkeypatch, files), expected)


# --- T17.9: a GPU run's meta without wall_seconds ----------------------------------------------

NEMOTRON_OFF_META = "results/answers/single/nemotron-off-meta.json"
T17_9_VARIANTS = ("no-meta-file", "empty-object", "wall-seconds-null")
T17_9_WARNING = f"{NEMOTRON_OFF_META} gives no wall_seconds: the GPU cost of the run is null"


def t17_9_files(variant: str) -> dict[str, list | dict]:
    """T17.6's files, with the meta of single/nemotron-off taken out, holding {}, or holding
    {"wall_seconds": null}."""
    files = t17_6_files()
    assert files[NEMOTRON_OFF_META] == {"wall_seconds": 2700.0}
    if variant == "no-meta-file":
        del files[NEMOTRON_OFF_META]
    elif variant == "empty-object":
        files[NEMOTRON_OFF_META] = {}
    else:
        assert variant == "wall-seconds-null", variant
        files[NEMOTRON_OFF_META] = {"wall_seconds": None}
    return files


def expected_t17_9() -> dict:
    """The values of T17.6, but the cost of nemotron-off: list and batch null, its basis as in
    T17.6 (SPEC 12.6, 17)."""
    expected = expected_t17_6("fixture")
    cost = run_entries(expected["runs"], ("single", "nemotron-off"))["cost_per_1000_usd"]
    assert cost["basis"] == GPU_BASIS
    cost |= {"list": None, "batch": None}
    return expected


@pytest.fixture(scope="module", params=T17_9_VARIANTS)
def t17_9(request, tmp_path_factory) -> Ran:
    """A copy of T17.6's fixture of T17.9 after one run of main."""
    variant = request.param
    return run_once(
        tmp_path_factory.mktemp(f"t17_9_{variant}") / "repo",
        t17_9_files(variant),
        expected_t17_9(),
    )


def test_t17_9_returns_0_and_writes_the_values_of_t17_6(t17_9):
    """T17.9 (SPEC 12.6, 17): main returns 0 and writes results/summary.json with the keys of
    SPEC 17, meta as in T17.6, and every other value of T17.6 but the cost of nemotron-off,
    which is null."""
    check_returns_0_and_keys(t17_9, ("schema", "questions", "retrieval", "spend_usd"))
    check_meta(t17_9)
    check_runs_in_order(t17_9)
    check_by_run(t17_9)
    summary = summary_of(t17_9)
    assert_values({k: v for k, v in summary.items() if k != "meta"}, t17_9.expected, "summary")


def test_t17_9_a_null_gpu_cost(t17_9):
    """T17.9 (SPEC 12.6, 17): cost_per_1000_usd of nemotron-off is {"list": null, "batch":
    null, "basis": …}, its basis as in T17.6."""
    assert_run(t17_9, ("single", "nemotron-off"), only=("cost_per_1000_usd",))


def test_t17_9_logs_one_warning(t17_9):
    """T17.9 (SPEC 12.6, 17): exactly one WARNING record of filings.summary, with SPEC's
    text."""
    assert warnings_of(t17_9) == [T17_9_WARNING]


@pytest.mark.parametrize("t17_6", ["fixture"], indirect=True)
def test_t17_9_t17_6s_own_run_logs_no_warning(t17_6):
    """T17.9: T17.6's own run, whose meta gives wall_seconds 2700.0, logs no WARNING record
    of filings.summary."""
    assert warnings_of(t17_6) == []


# --- T17.10: nemotron-off-2 made, and compared with nemotron-off -------------------------------

NEMOTRON_OFF_2 = ("single", "nemotron-off-2")
NEMOTRON_OFF_REPEAT = ("single", "nemotron-off-repeat")
T17_10_RUNS = ("nemotron-off", "nemotron-off-2", "haiku-1", "haiku-1-repeat")
# The copy: nemotron-off's grades of these questions are ungraded too.
T17_10_COPY_UNGRADED = (3, 8, 18)
# The fifth entry of other_comparisons in T17.10: 86 against 86 correct (tolerance 1e-12).
T17_10_PAIR = comparison(
    "single",
    "nemotron-off-2",
    "nemotron-off",
    None,
    0.0,
    (-3.3333333333333335, 3.3333333333333335),
    flips=6,
)


def cells_of(setting: str, run: str) -> Counter:
    """The (doc_type, question_type, status, grade) of each question of <setting>/<run>,
    counted."""
    return Counter(
        (document_of(i)[0], question_type_of(i), *status_and_grade(setting, run, i))
        for i in QUESTIONS
    )


def t17_10_files() -> dict[str, list | dict]:
    """T17.6's files with the answer rows, the meta and the grades of nemotron-off-2 added
    (T17.10); numeric.jsonl stays as in T17.6, with no row of nemotron-off-2. Its meta's
    wall_seconds, 3600.0, is neither nemotron-off's 2700.0 nor the 1,800 s span of T17.6's
    decoy, so that its cost can come only from its own meta."""
    for i, (off, off_2, flip) in T17_10_TABLE.items():  # TESTING's premises on its table
        assert single_nemotron_off(i) == off, i
        assert ((off[1] == "correct") != (off_2[1] == "correct")) == flip, i
        question_type = "metrics-generated" if i in (26, 29) else "domain-relevant"
        assert (document_of(i)[0], question_type_of(i)) == ("10k", question_type), i
    # Each change has its opposite in the same document type and question type, so that
    # nemotron-off-2 has every count of nemotron-off.
    assert cells_of(*NEMOTRON_OFF_2) == cells_of("single", "nemotron-off")
    files = t17_6_files()
    files[answers_path(*NEMOTRON_OFF_2)] = [answer_row(*NEMOTRON_OFF_2, i) for i in QUESTIONS]
    files["results/answers/single/nemotron-off-2-meta.json"] = {"wall_seconds": 3600.0}
    files[GRADER] = grader_rows((*T17_6_RUN_KEYS, NEMOTRON_OFF_2))
    assert (len(files[GRADER]), len(files[NUMERIC])) == (585, 60)
    return files


def t17_10_copy_files() -> dict[str, list | dict]:
    """T17.10's copy: its files, with nemotron-off's grades of questions 3, 8 and 18
    ungraded as that of question 133 is, and nemotron-off-repeat added, with the answer rows,
    the meta and the grades of T17.6's nemotron-off."""
    files = t17_10_files()
    grades = files[GRADER]
    ungraded = grade_row("single", "nemotron-off", 133)
    assert ungraded["label"] == "ungraded"
    for i in T17_10_COPY_UNGRADED:
        k = row_index(grades, run="nemotron-off", id=qid(i))
        assert grades[k]["label"] == "correct", i
        grades[k] = ungraded | {"id": qid(i), "custom_id": f"single__nemotron-off__{qid(i)}"}
    repeat_rows = [answer_row(*NEMOTRON_OFF_REPEAT, i) for i in QUESTIONS]
    assert repeat_rows == files[answers_path("single", "nemotron-off")]  # T17.6's rows
    files[answers_path(*NEMOTRON_OFF_REPEAT)] = repeat_rows
    files["results/answers/single/nemotron-off-repeat-meta.json"] = {"wall_seconds": 2700.0}
    files[GRADER] = sorted(grades + grader_rows([NEMOTRON_OFF_REPEAT]), key=by_key)
    assert len(files[GRADER]) == 732
    # TESTING's premises: nemotron-off has 6 rows error or ungraded, more than 5, of which
    # only its 2 error rows were known when it was collected; the repeat has 3.
    for run, expected in (("nemotron-off", (2, 4)), ("nemotron-off-repeat", (2, 1))):
        statuses = [row["status"] for row in files[answers_path("single", run)]]
        missing = statuses.count("error") + statuses.count("not_run")
        labels = [row["label"] for row in files[GRADER] if row["run"] == run]
        assert (missing, labels.count("ungraded")) == expected, run
    return files


def expected_t17_10() -> dict:
    """TESTING's values of T17.10: those of T17.6, except runs, the fifth entry of
    other_comparisons and grader."""
    assert LABELS["nemotron-off-2"] == LABELS["nemotron-off"]  # TESTING's premise
    expected = expected_t17_6("fixture")
    expected["runs"].insert(1, expected_run(*NEMOTRON_OFF_2))
    others = expected["other_comparisons"]
    assert others[4] == comparison("single", "nemotron-off-2", "nemotron-off")  # T17.6's
    others[4] = T17_10_PAIR
    expected["grader"] = grader_figures(585, 2, 2, 2.08468, 0.0035635555555555555)
    return expected


def expected_t17_10_copy() -> dict:
    """TESTING's other_comparisons of T17.10's copy, the one value that its test compares:
    T17.6's thirteen entries with their figures, and nemotron-off-repeat as b of the third
    entry and as a of the seven subsets. The fifth keeps nemotron-off-2 and nemotron-off,
    with null figures: the repeat ran in another server process (SPEC 13, 17)."""
    others = other_comparisons("haiku-1-repeat", T17_6_SUBSETS, nemotron="nemotron-off-repeat")
    return {"other_comparisons": others}


@pytest.fixture(scope="module")
def t17_10(tmp_path_factory) -> Ran:
    """T17.10's repository after one run of main."""
    return run_once(tmp_path_factory.mktemp("t17_10") / "repo", t17_10_files(), expected_t17_10())


@pytest.fixture(scope="module")
def t17_10_copy(tmp_path_factory) -> Ran:
    """The copy of T17.10's repository, in which nemotron-off-repeat stands in, after one run
    of main."""
    repo = tmp_path_factory.mktemp("t17_10_copy") / "repo"
    return run_once(repo, t17_10_copy_files(), expected_t17_10_copy())


def test_t17_10_returns_0_and_writes_the_keys_of_spec_17(t17_10):
    """T17.10 (SPEC 17, 23.1): main returns 0 and writes results/summary.json with exactly
    the keys of SPEC 17; its schema, questions, retrieval and spend_usd as in T17.6."""
    check_returns_0_and_keys(t17_10, ("schema", "questions", "retrieval", "spend_usd"))


def test_t17_10_meta(t17_10):
    """T17.10 (SPEC 16, 17): meta as in T17.6."""
    check_meta(t17_10)


def test_t17_10_runs_in_order(t17_10):
    """T17.10 (SPEC 17): nemotron-off, nemotron-off-2, haiku-1 and haiku-1-repeat, in that
    order, all in the single setting."""
    check_runs_in_order(t17_10)


@pytest.mark.parametrize("run", T17_10_RUNS)
def test_t17_10_run_entry(t17_10, run):
    """T17.10 (SPEC 12.1 to 12.5, 17): a run's entry, all but its cost; nemotron-off-2 has
    the label of [runs.nemotron-off-2], which is that of nemotron-off, and every other value
    of nemotron-off."""
    assert_run(t17_10, ("single", run), without=("cost_per_1000_usd",))


@pytest.mark.parametrize("run", T17_10_RUNS)
def test_t17_10_cost_per_1000_questions(t17_10, run):
    """T17.10 (SPEC 12.6, 17): a run's cost per 1,000 questions. nemotron-off-2's list is
    gpu_per_1000(3600, 150) = 2012/375 = 5.365333333333333, from the wall_seconds of its own
    meta, with batch null and nemotron-off's basis; nemotron-off keeps 4.024, from its own
    2700.0."""
    assert_run(t17_10, ("single", run), only=("cost_per_1000_usd",))


def test_t17_10_other_comparisons(t17_10):
    """T17.10 (SPEC 13, 17): T17.6's thirteen other comparisons, the fifth with the figures
    of nemotron-off-2 against nemotron-off in place of its null ones: d 0.0, its bootstrap
    and 6 flips. Questions 1 and 16 change their label but not whether they are correct, so
    they are not flips."""
    assert_values(
        summary_of(t17_10).get("other_comparisons"),
        t17_10.expected["other_comparisons"],
        "other_comparisons",
    )


def test_t17_10_grader(t17_10):
    """T17.10 (SPEC 11.1, 12.6, 17): the grades of T17.6's three runs and of nemotron-off-2,
    whose question 133 is ungraded too, and their cost."""
    assert_top(t17_10, "grader")


def test_t17_10_the_other_values_of_t17_6(t17_10):
    """T17.10 (SPEC 11.2, 13, 17): main_comparison, grader_checks and prices as in T17.6:
    numeric_agreement_by_run keeps T17.6's three entries, since nemotron-off-2 has no row in
    numeric.jsonl, and prices names the GPU once."""
    check_by_run(t17_10)
    summary = summary_of(t17_10)
    for name in ("main_comparison", "grader_checks", "prices"):
        assert_values(summary.get(name), t17_10.expected[name], name)


def test_t17_10_logs_no_warning(t17_10):
    """T17.10: the run logs no WARNING record of filings.summary."""
    assert warnings_of(t17_10) == []


def test_t17_10_the_copy_in_which_the_repeat_stands_in(t17_10_copy):
    """T17.10's copy (SPEC 13, 17): nemotron-off fails at grading, and nemotron-off-repeat,
    graded in full with 3 such rows, stands in. main returns 0, and other_comparisons has
    T17.6's thirteen entries, with nemotron-off-repeat as b of the third and as a of the
    seven subsets, whose figures are T17.6's; the fifth keeps nemotron-off-2 and
    nemotron-off, with null figures, though nemotron-off-2 was made. Nothing else of the
    copy is compared."""
    summary = summary_of(t17_10_copy)
    assert t17_10_copy.returned == 0
    assert_values(
        summary.get("other_comparisons"),
        t17_10_copy.expected["other_comparisons"],
        "other_comparisons",
    )
