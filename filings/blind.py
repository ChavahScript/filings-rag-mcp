"""Blind labels by the owner: the sample, the packet and its score (SPEC 11.3, 13, 23.1)."""

from __future__ import annotations

import argparse
import csv
import logging
import random
from pathlib import Path
from typing import TYPE_CHECKING

from filings.backoff import utc_now
from filings.config import REPEAT_SUFFIX, load_eval
from filings.files import read_json, read_jsonl, write_json
from filings.freeze import gate, load_test_questions
from filings.meta import run_meta
from filings.stats import cohen_kappa, wilson

if TYPE_CHECKING:
    from filings.questions import Question

log = logging.getLogger(__name__)

# SPEC 11.3: the labels that count as a grader label, or as an owner's label.
LABELS = ("correct", "incorrect", "declined")
# The two runs of the main comparison; the runs of the draw, in its order; the question
# types in sorted order.
MAIN_RUNS = ("nemotron-off", "haiku-1")
DRAW_RUNS = ("nemotron-off", "nemotron-on", "haiku-1", "haiku-2", "sonnet")
QUESTION_TYPES = ("domain-relevant", "metrics-generated", "novel-generated")
DISCORDANT_MAX = 15
PER_TYPE = 2
# SPEC 13: a main run fails with more than this many rows error, not_run or ungraded.
MAX_FAILED_ROWS = 5
PACKET_HEADER = (
    "item",
    "question",
    "reference_answer",
    "analyst_note",
    "candidate_answer",
    "label",
    "note",
)

REPO = Path(".")
BLIND_DIR = Path("private/blind")
GRADER_ROWS = Path("results/grades/grader.jsonl")
SINGLE_ANSWERS = Path("results/answers/single")
SUMMARY = Path("results/grades/blind-summary.json")


def draw_sample(
    grades: dict[str, dict[str, tuple[str, str]]], seed: int = 20261216
) -> list[tuple[str, str, str]]:
    """The blind sample of SPEC 11.3: `grades[run][id]` is (question type, label), and each
    item is (part, run, id), in the order drawn, all from one `random.Random(seed)`."""
    rng = random.Random(seed)
    off = grades.get("nemotron-off", {})
    haiku = grades.get("haiku-1", {})
    discordant = sorted(
        qid
        for qid, (_, label) in off.items()
        if label in LABELS
        and qid in haiku
        and haiku[qid][1] in LABELS
        and (label == "correct") != (haiku[qid][1] == "correct")
    )
    drawn = rng.sample(discordant, min(DISCORDANT_MAX, len(discordant)))
    sample = [("discordant", run, qid) for qid in drawn for run in MAIN_RUNS]
    for run in DRAW_RUNS:
        by_id = grades.get(run)
        if not by_id:
            continue  # a run dropped under SPEC 15 has no grades
        taken = set(drawn) if run in MAIN_RUNS else set()
        for qtype in QUESTION_TYPES:
            pool = sorted(
                qid
                for qid, (question_type, label) in by_id.items()
                if question_type == qtype and label in LABELS and qid not in taken
            )
            if len(pool) < PER_TYPE:
                raise ValueError(
                    f"the stratified draw needs {PER_TYPE} ids of the type {qtype} with a "
                    f"grader label in {run}, and there are {len(pool)}"
                )
            sample += [("stratified", run, qid) for qid in rng.sample(pool, PER_TYPE)]
    return sample


def write_packet(
    sample: list[tuple[str, str, str]],
    answers: dict[tuple[str, str], dict],
    out_dir: Path,
    seed: int = 20261217,
) -> None:
    """Writes `out_dir/packet.csv` and `out_dir/key.json` (SPEC 11.3). Item k, from 1, is the
    drawn item at position `order[k - 1]`, `order` shuffled by `random.Random(seed)`."""
    order = list(range(len(sample)))
    random.Random(seed).shuffle(order)
    rows = []
    key = {}
    for k, position in enumerate(order, start=1):
        part, run, qid = sample[position]
        texts = answers.get((run, qid))
        if texts is None:
            raise ValueError(f"no question and answer texts for the run {run} and the id {qid}")
        rows.append(
            [
                str(k),
                texts["question"],
                texts["answer"],
                texts["justification"],
                texts["visible_answer"],
                "",
                "",
            ]
        )
        key[str(k)] = [part, run, qid]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "packet.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(PACKET_HEADER)
        writer.writerows(rows)
    write_json(out_dir / "key.json", key)


def read_labels(path: Path, key: dict[str, list[str]]) -> dict[str, str]:
    """The owner's label of each item of `key`, stripped and in lower case (SPEC 11.3).

    A row whose item is unknown or repeated, an item without a row, and a label other than
    correct, incorrect or declined raise ValueError, naming the item.
    """
    labels: dict[str, str] = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for column in ("item", "label"):
            if column not in (reader.fieldnames or []):
                raise ValueError(f"{path}: the header has no column {column}")
        for row in reader:
            item = (row["item"] or "").strip()
            if not item:
                raise ValueError(f"{path}: line {reader.line_num} has no item number")
            if item not in key:
                raise ValueError(f"{path}: a row for item {item}, which key.json does not have")
            if item in labels:
                raise ValueError(f"{path}: item {item} has more than one row")
            label = (row["label"] or "").strip().lower()
            if label not in LABELS:
                raise ValueError(
                    f"{path}: item {item} has the label {row['label']!r}, "
                    "not correct, incorrect or declined"
                )
            labels[item] = label
    missing = [k for k in key if k not in labels]
    if missing:
        named = ", ".join(f"item {k}" for k in missing)
        raise ValueError(f"{path}: no row for {named}")
    return {k: labels[k] for k in key}


def blind_summary(
    key: dict[str, list[str]], owner: dict[str, str], grader: dict[tuple[str, str], str]
) -> dict:
    """The content of blind-summary.json without `meta` (SPEC 11.3): `runs`, `pooled` and
    `disagreements`. An item without a grader label or an owner's label raises ValueError,
    naming the item."""
    items = []
    for k in sorted(key, key=int):
        part, run, qid = key[k]
        grader_label = grader.get((run, qid))
        if grader_label not in LABELS:
            found = "none" if grader_label is None else grader_label
            raise ValueError(
                f"item {k}: the grader's label of {run} {qid} is {found}, "
                "not correct, incorrect or declined"
            )
        owner_label = owner.get(k)
        if owner_label not in LABELS:
            raise ValueError(f"item {k}: no owner's label of correct, incorrect or declined")
        items.append((int(k), part, run, qid, grader_label, owner_label))
    runs = {}
    for run in sorted({item[2] for item in items}, key=_run_place):
        runs[run] = _cells([item for item in items if item[2] == run])
    disagreements = [
        {"item": k, "part": part, "run": run, "id": qid, "grader": grader_label, "owner": label}
        for k, part, run, qid, grader_label, label in items
        if grader_label != label
    ]
    return {"runs": runs, "pooled": _cells(items), "disagreements": disagreements}


def _run_place(run: str) -> tuple[int, str]:
    """The order of the draw; a run outside it comes after, by name."""
    return (DRAW_RUNS.index(run) if run in DRAW_RUNS else len(DRAW_RUNS), run)


def _cells(items: list[tuple]) -> dict:
    return {
        "discordant": _cell([item for item in items if item[1] == "discordant"]),
        "stratified": _cell([item for item in items if item[1] == "stratified"]),
        "all": _cell(items),
    }


def _cell(items: list[tuple]) -> dict | None:
    """A cell of agreement over the items (SPEC 11.3), or None for no items."""
    if not items:
        return None
    grader_labels = [item[4] for item in items]
    owner_labels = [item[5] for item in items]
    n = len(items)
    agree = sum(g == o for g, o in zip(grader_labels, owner_labels, strict=True))
    if len(set(grader_labels) | set(owner_labels)) == 1:
        kappa = None  # every label the same: kappa is 0 / 0
    else:
        kappa = cohen_kappa(grader_labels, owner_labels, list(LABELS))
    return {
        "value": agree / n,
        "ci95": list(wilson(agree, n)),
        "agree": agree,
        "n": n,
        "kappa": kappa,
    }


def read_answer_rows(folder: Path) -> dict[str, list[dict]]:
    """The answer rows of each run of one setting, `<folder>/<run>.jsonl`, by run name."""
    return {path.stem: read_jsonl(path) for path in sorted(Path(folder).glob("*.jsonl"))}


def single_labels(grade_rows: list[dict]) -> dict[str, dict[str, str]]:
    """The grader's labels of the single setting in grader.jsonl, by run and id."""
    labels: dict[str, dict[str, str]] = {}
    for row in grade_rows:
        if row["setting"] == "single":
            labels.setdefault(row["run"], {})[row["id"]] = row["label"]
    return labels


def stand_ins(labels: dict[str, dict[str, str]]) -> dict[str, str]:
    """For each run of the draw, the run whose answers and labels stand for it: a main
    run's repeat, `<run>-repeat`, once grader.jsonl has rows of it, else the run itself
    (SPEC 11.3, 13)."""
    return {
        run: run + REPEAT_SUFFIX if run in MAIN_RUNS and labels.get(run + REPEAT_SUFFIX) else run
        for run in DRAW_RUNS
    }


def blind_draw(
    grade_rows: list[dict], answers: dict[str, list[dict]], questions: dict[str, Question]
) -> tuple[list[tuple[str, str, str]], dict[str, str]]:
    """The blind sample as `filings.blind packet` draws it, from the rows of grader.jsonl,
    the answer rows of the single runs by run name and the questions by id; and the
    stand-in of each run (`stand_ins`). Shared with `filings.grade --repeat` (SPEC 11.4).

    The draw waits until both main runs are final (SPEC 11.3, 13): each, or its repeat
    when grader.jsonl has rows of one, must have a grade for every answered row; and a main
    run that failed (more than 5 rows error, not_run or ungraded) waits for its repeat.
    Until then it raises RuntimeError, saying which run it waits for.
    """
    labels = single_labels(grade_rows)
    stand_in = stand_ins(labels)
    for run in MAIN_RUNS:
        source = stand_in[run]
        _check_final(run, source, labels.get(source, {}), answers.get(source))
    grades = {}
    for run in DRAW_RUNS:
        by_id = labels.get(stand_in[run], {})
        if by_id:
            grades[run] = {
                qid: (_question(questions, qid).question_type, label)
                for qid, label in by_id.items()
            }
    return draw_sample(grades), stand_in


def _check_final(run: str, source: str, labels: dict[str, str], rows: list[dict] | None) -> None:
    waits = "the blind sample waits until both main runs are final (SPEC 11.3, 13)"
    if rows is None:
        raise RuntimeError(f"{waits}: {SINGLE_ANSWERS / (source + '.jsonl')} does not exist")
    answered = [row["id"] for row in rows if row["status"] == "answered"]
    not_graded = [qid for qid in answered if qid not in labels]
    if not_graded:
        raise RuntimeError(
            f"{waits}: {len(not_graded)} answered rows of {source} have no grade in {GRADER_ROWS}"
        )
    failed = sum(row["status"] in ("error", "not_run") for row in rows)
    failed += sum(labels[qid] == "ungraded" for qid in answered)
    if source == run and failed > MAX_FAILED_ROWS:
        raise RuntimeError(
            f"{waits}: {run} has {failed} rows that are error, not_run or ungraded, more "
            f"than {MAX_FAILED_ROWS}, and its repeat {run}{REPEAT_SUFFIX} has no grades yet"
        )


def _question(questions: dict[str, Question], qid: str) -> Question:
    question = questions.get(qid)
    if question is None:
        raise ValueError(f"{GRADER_ROWS} grades {qid}, which is not a question of the test set")
    return question


def _packet() -> None:
    gate(REPO)  # SPEC 14: the gate first, before any other file is opened
    cfg = load_eval()
    questions, _ = load_test_questions(REPO, Path(cfg["sources"]["dataset_file"]))
    by_id = {question.id: question for question in questions}
    answers = read_answer_rows(SINGLE_ANSWERS)
    sample, stand_in = blind_draw(read_jsonl(GRADER_ROWS), answers, by_id)
    rows = {(run, row["id"]): row for run, run_rows in answers.items() for row in run_rows}
    texts = {}
    for _, run, qid in sample:
        row = rows.get((stand_in[run], qid))
        if row is None or not isinstance(row.get("visible_answer"), str):
            raise ValueError(f"{SINGLE_ANSWERS}: {stand_in[run]} has no visible answer for {qid}")
        question = by_id[qid]
        texts[(run, qid)] = {
            "question": question.question,
            "answer": question.answer,
            "justification": question.justification or "",
            "visible_answer": row["visible_answer"],
        }
    write_packet(sample, texts, BLIND_DIR)
    log.info("wrote the blind packet of %d items to %s", len(sample), BLIND_DIR)


def _score() -> None:
    started = utc_now()
    info = gate(REPO)
    key = read_json(BLIND_DIR / "key.json")
    owner = read_labels(BLIND_DIR / "packet.csv", key)
    labels = single_labels(read_jsonl(GRADER_ROWS))
    stand_in = stand_ins(labels)
    grader = {
        (run, qid): label
        for run in DRAW_RUNS
        for qid, label in labels.get(stand_in[run], {}).items()
    }
    summary = blind_summary(key, owner, grader)
    meta = run_meta(["filings.blind", "score"], info, started, utc_now())
    write_json(SUMMARY, {"meta": meta, **summary})
    log.info(
        "wrote %s: %d items, %d disagreements", SUMMARY, len(key), len(summary["disagreements"])
    )


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.blind",
        description="The owner's blind labels: write the packet, or score it (SPEC 11.3).",
    )
    parser.add_argument("command", choices=["packet", "score"])
    args = parser.parse_args(argv)
    if args.command == "packet":
        _packet()
    else:
        _score()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
