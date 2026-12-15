"""TESTING T11.7: the blind sample and its packet (SPEC 11.3), on a synthetic fixture."""

from __future__ import annotations

import csv
import json
import random

from filings.blind import draw_sample, write_packet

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

    sample = [tuple(item) for item in draw_sample(grades)]

    assert len(sample) == 60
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

    sample = [tuple(item) for item in draw_sample(grades)]

    assert sample[:8] == [
        (part, run, qid)
        for qid in ("q001", "q002", "q149", "q050")
        for part, run in (("discordant", "nemotron-off"), ("discordant", "haiku-1"))
    ]
    assert len(sample) == 38


def test_t11_7_a_dropped_run():
    grades = fixture_grades()
    del grades["sonnet"]
    assert [tuple(item) for item in draw_sample(grades)] == FULL_DRAW[:54]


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
