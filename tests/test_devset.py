"""TESTING section 21: the development set (SPEC 21).

dev/questions.jsonl and dev/dropped.json are written at M4 (PLAN); until then these
tests are skipped. T21.3 prints ids and scores only, never the text of a question.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

DEV_DOC_IDS = {
    "APPLE_2022_10K",
    "MCDONALDS_2022_10K",
    "ORACLE_2023_10K",
    "SALESFORCE_2023_10K",
    "EBAY_2023Q2_10Q",
    "INTEL_2023Q1_EARNINGS",
}
QUESTION_TYPES = {"metrics-generated", "domain-relevant", "novel-generated"}
ITEM_KEYS = {"dev_id", "doc_id", "question", "answer", "evidence", "question_type", "answer_kind"}
ALL_DEV_IDS = [f"dev-{n:02d}" for n in range(1, 31)]


@pytest.fixture
def dev_items(repo_root) -> list[dict]:
    path = repo_root / "dev" / "questions.jsonl"
    if not path.is_file():
        pytest.skip("dev/questions.jsonl does not exist yet: it is written at M4 (PLAN)")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _item_problems(item: dict) -> list[str]:
    problems = []
    if set(item) != ITEM_KEYS:
        problems.append("keys")
    for key in ("dev_id", "doc_id", "question", "answer"):
        if not isinstance(item.get(key), str):
            problems.append(key)
    if item.get("doc_id") not in DEV_DOC_IDS:
        problems.append("doc_id not one of the 6")
    if item.get("question_type") not in QUESTION_TYPES:
        problems.append("question_type")
    if item.get("answer_kind") not in ("number", "words"):
        problems.append("answer_kind")
    evidence = item.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        problems.append("evidence")
    else:
        for entry in evidence:
            if not isinstance(entry, dict) or set(entry) != {"page", "quote"}:
                problems.append("evidence keys")
                continue
            page = entry["page"]
            if not isinstance(page, int) or isinstance(page, bool) or page < 1:
                problems.append("evidence page")
            if not isinstance(entry["quote"], str):
                problems.append("evidence quote")
    return problems


def test_t21_1_questions_and_dropped(repo_root, dev_items):
    """T21.1: the items' fields, their documents, and dev/dropped.json (SPEC 21)."""
    problems = {
        str(item.get("dev_id")): found for item in dev_items if (found := _item_problems(item))
    }
    assert problems == {}
    ids = [item["dev_id"] for item in dev_items]
    assert ids == sorted(ids), "dev/questions.jsonl is not in dev_id order (SPEC 21)"
    assert {item["doc_id"] for item in dev_items} == DEV_DOC_IDS
    per_document = Counter(item["doc_id"] for item in dev_items)
    assert max(per_document.values()) <= 5, dict(per_document)
    numbers = sum(item["answer_kind"] == "number" for item in dev_items)
    assert numbers >= 10, f"{numbers} items have answer_kind number, fewer than 10 (SPEC 21)"

    dropped_file = json.loads((repo_root / "dev" / "dropped.json").read_text(encoding="utf-8"))
    assert isinstance(dropped_file, dict)
    assert set(dropped_file) == {"dropped"}
    dropped = dropped_file["dropped"]
    assert isinstance(dropped, list)
    assert all(isinstance(dev_id, str) for dev_id in dropped)
    assert dropped == sorted(dropped), "dev/dropped.json is not in dev_id order"
    assert set(dropped).isdisjoint(ids)
    assert sorted(ids + dropped) == ALL_DEV_IDS


@pytest.mark.data
def test_t21_2_quotes_on_their_pages(dev_items, dev_pdfs):
    """T21.2: each quote's alnum_stream not empty, and within its page (SPEC 21, 3.3)."""
    from filings.parse import parse_pdf
    from filings.textnorm import alnum_stream

    pages: dict[str, list[str]] = {}
    empty = []
    missing = []
    for item in dev_items:
        doc_id = item["doc_id"]
        if doc_id not in pages:
            pages[doc_id] = parse_pdf(dev_pdfs / f"{doc_id}.pdf")
        for entry in item["evidence"]:
            page = entry["page"]
            quote = alnum_stream(entry["quote"])
            if not quote:  # the empty string is in every page (SPEC 21)
                empty.append((item["dev_id"], doc_id, page))
            doc_pages = pages[doc_id]
            on_page = 1 <= page <= len(doc_pages) and quote in alnum_stream(doc_pages[page - 1])
            if not on_page:
                missing.append((item["dev_id"], doc_id, page))
    assert (empty, missing) == ([], [])


@pytest.mark.data
def test_t21_3_no_overlap_with_the_test_set(dev_items, financebench_file):
    """T21.3: 3-word shingle containment either way below 0.5 for every pair (SPEC 21, 3.3).

    Printed: for each development question, the FinanceBench id with the highest
    containment (the larger of the two directions) and that score. Ids and scores only.
    """
    from filings.textnorm import containment, shingles

    test_set = [
        json.loads(line) for line in Path(financebench_file).read_text("utf-8").splitlines()
    ]
    test_shingles = [(row["financebench_id"], shingles(row["question"])) for row in test_set]
    too_close = []
    for item in dev_items:
        dev = shingles(item["question"])
        best_id, best = None, -1.0
        for fb_id, fb in test_shingles:
            dev_in_fb, fb_in_dev = containment(dev, fb), containment(fb, dev)
            score = max(dev_in_fb, fb_in_dev)
            if score > best:
                best_id, best = fb_id, score
            if dev_in_fb >= 0.5 or fb_in_dev >= 0.5:
                too_close.append((item["dev_id"], fb_id, round(dev_in_fb, 4), round(fb_in_dev, 4)))
        print(f"{item['dev_id']} {best_id} {best:.4f}")
    assert too_close == []
