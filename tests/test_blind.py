"""TESTING T11.7, T11.15 and T11.16: the blind sample, its packet, the owner's labels and
the blind summary (SPEC 11.3), on synthetic fixtures."""

from __future__ import annotations

import csv
import json
import random
import re
from pathlib import Path

import pytest

from filings.blind import blind_summary, draw_sample, read_labels, write_packet
from filings.stats import wilson

RUNS = ["nemotron-off", "nemotron-on", "haiku-1", "haiku-2", "sonnet"]
IDS = [f"q{n:03d}" for n in range(150)]

DISCORDANT_IDS = [
    "q020", "q112", "q052", "q141", "q135", "q128", "q122", "q040",
    "q064", "q015", "q014", "q118", "q134", "q110", "q039",
]  # fmt: skip
STRATIFIED_IDS = {
    "nemotron-off": ["q041", "q029", "q098", "q072", "q102", "q149"],
    "nemotron-on": ["q042", "q027", "q086", "q077", "q108", "q138"],
    "haiku-1": ["q025", "q008", "q060", "q080", "q138", "q114"],
    "haiku-2": ["q034", "q044", "q098", "q095", "q136", "q148"],
    "sonnet": ["q026", "q003", "q057", "q056", "q129", "q114"],
}
FULL_DRAW = [
    (part, run, qid)
    for qid in DISCORDANT_IDS
    for part, run in (("discordant", "nemotron-off"), ("discordant", "haiku-1"))
] + [("stratified", run, qid) for run in RUNS for qid in STRATIFIED_IDS[run]]

PACKET_HEADER = "item,question,reference_answer,analyst_note,candidate_answer,label,note"


def question_type(n: int) -> str:
    if n < 50:
        return "domain-relevant"
    if n < 100:
        return "metrics-generated"
    return "novel-generated"


def fixture_grades() -> dict[str, dict[str, tuple[str, str]]]:
    grades: dict[str, dict[str, tuple[str, str]]] = {run: {} for run in RUNS}
    for n, qid in enumerate(IDS):
        qtype = question_type(n)
        grades["nemotron-off"][qid] = (qtype, "correct" if n % 3 == 0 else "incorrect")
        grades["haiku-1"][qid] = (qtype, "correct" if n % 2 == 0 else "incorrect")
        for run in ("nemotron-on", "haiku-2", "sonnet"):
            grades[run][qid] = (qtype, "correct")
    return grades


def discordant(grades) -> list[str]:
    """D of SPEC 11.3, step 1, for the premise of the fixture."""
    a, b = grades["nemotron-off"], grades["haiku-1"]
    return sorted(q for q in a if q in b and (a[q][1] == "correct") != (b[q][1] == "correct"))


def test_t11_7_draw_sample():
    grades = fixture_grades()
    assert len(discordant(grades)) == 75  # TESTING's premise: D has 75 ids
    assert len(FULL_DRAW) == 60

    sample = draw_sample(grades)

    assert len(sample) == 60
    assert all(type(item) is tuple for item in sample)  # SPEC 11.3: each item is a tuple
    assert sample[:30] == FULL_DRAW[:30]
    assert sample == FULL_DRAW
    assert len({(run, qid) for _, run, qid in sample}) == 60


def test_t11_7_few_discordant_ids():
    grades = fixture_grades()
    swapped = {"q001", "q002", "q050", "q149"}
    flip = {"correct": "incorrect", "incorrect": "correct"}
    for qid, (qtype, label) in grades["nemotron-off"].items():
        grades["haiku-1"][qid] = (qtype, flip[label] if qid in swapped else label)
    assert discordant(grades) == ["q001", "q002", "q050", "q149"]

    sample = draw_sample(grades)

    assert all(type(item) is tuple for item in sample)
    assert sample[:8] == [
        (part, run, qid)
        for qid in ("q001", "q002", "q149", "q050")
        for part, run in (("discordant", "nemotron-off"), ("discordant", "haiku-1"))
    ]
    assert len(sample) == 38


def test_t11_7_a_dropped_run():
    grades = fixture_grades()
    del grades["sonnet"]
    sample = draw_sample(grades)
    assert all(type(item) is tuple for item in sample)
    assert sample == FULL_DRAW[:54]


def names_word(message: str, word: str) -> bool:
    """Whether the message has the word as a word of its own: not inside a longer name."""
    return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", message) is not None


def test_t11_7_too_few_labelled_ids():
    """T11.7 (SPEC 11.3, step 2): with every novel-generated id of sonnet but q149 labelled
    ungraded, sonnet's pool of that type has 1 id, and draw_sample raises ValueError,
    naming sonnet and novel-generated."""
    grades = fixture_grades()
    for n, qid in enumerate(IDS):
        if question_type(n) == "novel-generated" and qid != "q149":
            grades["sonnet"][qid] = ("novel-generated", "ungraded")
    labelled = ("correct", "incorrect", "declined")  # SPEC 11.3: "has a grader label"
    pool = [
        qid
        for qid, (qtype, label) in grades["sonnet"].items()
        if qtype == "novel-generated" and label in labelled
    ]
    assert pool == ["q149"]  # TESTING's premise

    with pytest.raises(ValueError) as excinfo:
        draw_sample(grades)
    message = str(excinfo.value)
    assert names_word(message, "sonnet"), message
    assert names_word(message, "novel-generated"), message


def test_t11_7_packet(tmp_path):
    order = list(range(60))
    random.Random(20261217).shuffle(order)
    assert order[:5] == [13, 42, 10, 40, 22]  # TESTING's premise
    assert FULL_DRAW[13] == ("discordant", "haiku-1", "q122")

    answers = {
        (run, qid): {
            "question": f"Question {qid}?",
            "answer": f"Reference {qid}",
            "justification": f"Note {qid}",
            "visible_answer": f"Answer {qid}-{RUNS.index(run)}",
        }
        for _, run, qid in FULL_DRAW
    }

    write_packet(list(FULL_DRAW), answers, tmp_path)

    packet = tmp_path / "packet.csv"
    assert packet.read_bytes().startswith(PACKET_HEADER.encode("utf-8") + b"\r\n")
    with packet.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    assert len(rows) == 61
    assert rows[0] == PACKET_HEADER.split(",")
    assert rows[1] == [
        "1",
        "Question q122?",
        "Reference q122",
        "Note q122",
        "Answer q122-2",
        "",
        "",
    ]

    key = json.loads((tmp_path / "key.json").read_text(encoding="utf-8"))
    assert list(key) == [str(k) for k in range(1, 61)]
    assert key["1"] == ["discordant", "haiku-1", "q122"]
    for k in range(1, 61):
        item = FULL_DRAW[order[k - 1]]
        assert key[str(k)] == list(item)
        texts = answers[(item[1], item[2])]
        assert rows[k] == [
            str(k),
            texts["question"],
            texts["answer"],
            texts["justification"],
            texts["visible_answer"],
            "",
            "",
        ]

    hidden = [*RUNS, "discordant", "stratified", "correct", "incorrect"]
    for row in rows:
        line = ",".join(row)
        assert not [word for word in hidden if word in line]


# --- T11.15 ------------------------------------------------------------------------------

LABEL_KEY = {
    "1": ["discordant", "nemotron-off", "q1"],
    "2": ["discordant", "haiku-1", "q1"],
    "3": ["stratified", "sonnet", "q4"],
}
LABEL_ROWS = {  # item: its row of packet.csv, with made-up texts and notes and the owner's label
    "1": ["1", "Question one?", "Reference, one", 'Note "one"', "Answer one", "incorrect", ""],
    "2": ["2", "Question two?", "Reference two", "", "Answer\ntwo", "DECLINED", "a note, here"],
    "3": ["3", "Question three?", "Reference three", "Note three", "Answer three", " Correct ", ""],
}
ROW_4 = ["4", "Question four?", "Reference four", "", "Answer four", "correct", ""]


def write_labels(path: Path, rows: list[list[str]], *, bom: bool = False) -> None:
    """packet.csv as csv.writer writes it: the header of SPEC 11.3, then the rows."""
    with path.open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(PACKET_HEADER.split(","))
        writer.writerows(rows)


def with_label(row: list[str], label: str) -> list[str]:
    return [*row[:5], label, row[6]]


def names_item(exc: Exception, item: int) -> bool:
    """Whether the message names the item as SPEC 23 (Messages) does: `item <k>`, the
    number a word of its own."""
    return re.search(rf"(?<!\w)item {item}(?!\w)", str(exc)) is not None


@pytest.mark.parametrize("bom", [False, True], ids=["no_bom", "bom"])
def test_t11_15_read_labels(tmp_path, bom):
    path = tmp_path / "packet.csv"
    write_labels(path, [LABEL_ROWS["3"], LABEL_ROWS["1"], LABEL_ROWS["2"]], bom=bom)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf") is bom

    assert read_labels(path, LABEL_KEY) == {"1": "incorrect", "2": "declined", "3": "correct"}


ITEM_2_FAULTS = {
    "label_empty": [LABEL_ROWS["3"], LABEL_ROWS["1"], with_label(LABEL_ROWS["2"], "")],
    "label_maybe": [LABEL_ROWS["3"], LABEL_ROWS["1"], with_label(LABEL_ROWS["2"], "maybe")],
    "row_left_out": [LABEL_ROWS["3"], LABEL_ROWS["1"]],
    "row_twice": [LABEL_ROWS["3"], LABEL_ROWS["1"], LABEL_ROWS["2"], LABEL_ROWS["2"]],
}


@pytest.mark.parametrize("rows", list(ITEM_2_FAULTS.values()), ids=list(ITEM_2_FAULTS))
def test_t11_15_a_fault_of_item_2(tmp_path, monkeypatch, rows):
    # A relative path, so that the message holds no digit of the temporary folder.
    monkeypatch.chdir(tmp_path)
    write_labels(Path("packet.csv"), rows)
    with pytest.raises(ValueError) as excinfo:
        read_labels(Path("packet.csv"), LABEL_KEY)
    assert names_item(excinfo.value, 2), str(excinfo.value)


def test_t11_15_a_row_for_an_unknown_item(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_labels(Path("packet.csv"), [LABEL_ROWS["3"], LABEL_ROWS["1"], LABEL_ROWS["2"], ROW_4])
    with pytest.raises(ValueError) as excinfo:
        read_labels(Path("packet.csv"), LABEL_KEY)
    assert names_item(excinfo.value, 4), str(excinfo.value)


# --- T11.16 ------------------------------------------------------------------------------

SUMMARY_ITEMS = {  # item: ((part, run, id), the grader's label, the owner's label)
    "1": (("discordant", "nemotron-off", "q1"), "correct", "correct"),
    "2": (("discordant", "haiku-1", "q1"), "incorrect", "correct"),
    "3": (("stratified", "nemotron-off", "q2"), "incorrect", "incorrect"),
    "4": (("stratified", "haiku-1", "q3"), "correct", "correct"),
    "5": (("stratified", "sonnet", "q4"), "declined", "declined"),
    "6": (("stratified", "sonnet", "q5"), "correct", "incorrect"),
}
SUMMARY_KEY = {k: list(item) for k, (item, _, _) in SUMMARY_ITEMS.items()}
SUMMARY_OWNER = {k: owner for k, (_, _, owner) in SUMMARY_ITEMS.items()}
SUMMARY_GRADER = {(item[1], item[2]): grader for item, grader, _ in SUMMARY_ITEMS.values()}

# (agree, n, kappa) of the cells discordant, stratified and all; None alone: no cell.
SUMMARY_CELLS = {
    "nemotron-off": [(1, 1, None), (1, 1, None), (2, 2, 1)],
    "haiku-1": [(0, 1, 0), (1, 1, None), (1, 2, 0)],
    "sonnet": [None, (1, 2, 0.3333333333333333), (1, 2, 0.3333333333333333)],
}
SUMMARY_POOLED = [(1, 2, 0), (3, 4, 0.6363636363636364), (4, 6, 0.45454545454545453)]
PARTS = ("discordant", "stratified", "all")


def check_cell(cell, expected) -> None:
    if expected is None:
        assert cell is None
        return
    agree, n, kappa = expected
    assert set(cell) == {"value", "ci95", "agree", "n", "kappa"}
    assert (cell["agree"], cell["n"]) == (agree, n)
    assert type(cell["agree"]) is int  # SPEC 11.3: both ints
    assert type(cell["n"]) is int
    assert cell["value"] == agree / n
    assert cell["ci95"] == list(wilson(agree, n))
    if kappa is None:
        assert cell["kappa"] is None
    else:
        assert abs(cell["kappa"] - kappa) <= 1e-15


def test_t11_16_blind_summary():
    summary = blind_summary(SUMMARY_KEY, SUMMARY_OWNER, SUMMARY_GRADER)

    assert set(summary) == {"runs", "pooled", "disagreements"}
    assert list(summary["runs"]) == ["nemotron-off", "haiku-1", "sonnet"]
    for run, cells in SUMMARY_CELLS.items():
        assert set(summary["runs"][run]) == set(PARTS)
        for part, expected in zip(PARTS, cells, strict=True):
            check_cell(summary["runs"][run][part], expected)
    assert set(summary["pooled"]) == set(PARTS)
    for part, expected in zip(PARTS, SUMMARY_POOLED, strict=True):
        check_cell(summary["pooled"][part], expected)
    assert summary["disagreements"] == [
        {
            "item": 2,
            "part": "discordant",
            "run": "haiku-1",
            "id": "q1",
            "grader": "incorrect",
            "owner": "correct",
        },
        {
            "item": 6,
            "part": "stratified",
            "run": "sonnet",
            "id": "q5",
            "grader": "correct",
            "owner": "incorrect",
        },
    ]
    assert all(type(entry["item"]) is int for entry in summary["disagreements"])


def test_t11_16_a_cell_where_p_e_is_1():
    """T11.16 (SPEC 11.2, 11.3): with item 3's two labels both `correct`, both give `correct`
    to both items of nemotron-off, so p_e = 1 in its `all` cell too, and every kappa of its
    cells is None."""
    owner = dict(SUMMARY_OWNER) | {"3": "correct"}
    grader = dict(SUMMARY_GRADER) | {("nemotron-off", "q2"): "correct"}
    summary = blind_summary(SUMMARY_KEY, owner, grader)
    cells = summary["runs"]["nemotron-off"]
    assert set(cells) == set(PARTS)
    expected = [(1, 1, None), (1, 1, None), (2, 2, None)]
    for part, cell in zip(PARTS, expected, strict=True):
        check_cell(cells[part], cell)


@pytest.mark.parametrize("label", [None, "ungraded"], ids=["lacking", "ungraded"])
def test_t11_16_an_item_without_a_grader_label(label):
    grader = dict(SUMMARY_GRADER)
    if label is None:
        del grader[("sonnet", "q5")]
    else:
        grader[("sonnet", "q5")] = label
    with pytest.raises(ValueError) as excinfo:
        blind_summary(SUMMARY_KEY, SUMMARY_OWNER, grader)
    assert names_item(excinfo.value, 6), str(excinfo.value)
