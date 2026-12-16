"""TESTING section 1: pins and data (SPEC 1, 3.1, 21, 23.1).

The handmade rows are the synthetic rows of SPEC 1 and SPEC 21, read from SPEC itself.
The data tests read data/ at run time and check ids, counts and hashes only; they never
print the text of a question.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest
from testsupport import spec_block

from filings.freeze import question_list_sha256
from filings.metrics import page_recall
from filings.questions import Question, load_dev_questions, load_questions

FINANCEBENCH_SHA256 = "7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b"
MODEL_ONNX_SHA256 = "9bc579acdba21c253c62a9bf866891355a63ffa3442b52c8a37d75b2ccb91848"
# The six model files of DATA.md ("Embedding model"), relative to the model folder.
MODEL_FILES = {
    "onnx/model.onnx",
    "tokenizer.json",
    "config.json",
    "1_Pooling/config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _write_jsonl(path: Path, rows: list[dict]) -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


# --- T1.1 (data) ---------------------------------------------------------------------


@pytest.mark.data
def test_t1_1_financebench_file(financebench_file):
    """T1.1: the pinned FinanceBench file (SPEC 1; DATA.md, profile)."""
    assert _sha256(financebench_file) == FINANCEBENCH_SHA256
    rows = _rows(financebench_file)
    assert len(rows) == 150
    assert Counter(row["doc_type"] for row in rows) == {
        "10k": 112,
        "10q": 15,
        "8k": 9,
        "Earnings": 14,
    }
    assert Counter(row["question_type"] for row in rows) == {
        "metrics-generated": 50,
        "domain-relevant": 50,
        "novel-generated": 50,
    }
    assert len({row["doc_name"] for row in rows}) == 84
    assert len({row["company"] for row in rows}) == 32
    assert sum(len(row["evidence"]) for row in rows) == 189
    assert Counter(len(row["evidence"]) for row in rows) == {1: 115, 2: 31, 3: 4}
    elsewhere = [
        row["financebench_id"]
        for row in rows
        if any(item["doc_name"] != row["doc_name"] for item in row["evidence"])
    ]
    assert elsewhere == []


# --- T1.2 (data) ---------------------------------------------------------------------


@pytest.mark.data
def test_t1_2_financebench_pins(repo_root, financebench_file, financebench_pdfs):
    """T1.2: `shasum -a 256 -c pins/financebench.sha256` reports 85 files OK (SPEC 1)."""
    result = subprocess.run(
        ["shasum", "-a", "256", "-c", "pins/financebench.sha256"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    ok = [line for line in result.stdout.splitlines() if line.endswith(": OK")]
    assert result.returncode == 0, result.stderr
    assert len(ok) == 85
    assert len(result.stdout.splitlines()) == 85


# --- T1.3 ----------------------------------------------------------------------------


def _synthetic_row() -> dict:
    return json.loads(spec_block("1", "json"))


def _row_on_d() -> dict:
    """The synthetic row of SPEC 1 with doc_name D and evidence on pages 0, 41 and 41."""
    row = _synthetic_row()
    row["doc_name"] = "D"
    item = row["evidence"][0]
    row["evidence"] = [dict(item, doc_name="D", evidence_page_num=n) for n in (0, 41, 41)]
    return row


def test_t1_3_load_questions_synthetic_row(tmp_path):
    """T1.3: load_questions adds 1 to each evidence page and turns null into "" (SPEC 1, 3.1)."""
    spec_row = _write_jsonl(tmp_path / "spec.jsonl", [_synthetic_row()])
    assert load_questions(spec_row) == [
        Question(
            id="financebench_id_99901",
            question="How many widgets did Acme ship in FY2022?",
            answer="1,200",
            justification="",
            doc_id="ACME_2022_10K",
            doc_type="10k",
            question_type="metrics-generated",
            company="Acme",
            gold_pages=(("ACME_2022_10K", 5),),
            answer_kind=None,
        )
    ]

    on_d = _write_jsonl(tmp_path / "d.jsonl", [_row_on_d()])
    questions = load_questions(on_d)
    assert len(questions) == 1
    question = questions[0]
    assert question.gold_pages == (("D", 1), ("D", 42), ("D", 42))
    assert question.justification == ""
    assert question == Question(
        id="financebench_id_99901",
        question="How many widgets did Acme ship in FY2022?",
        answer="1,200",
        justification="",
        doc_id="D",
        doc_type="10k",
        question_type="metrics-generated",
        company="Acme",
        gold_pages=(("D", 1), ("D", 42), ("D", 42)),
        answer_kind=None,
    )


def _without_evidence() -> dict:
    row = _row_on_d()
    del row["evidence"]
    return row


def _page_as_string() -> dict:
    row = _row_on_d()
    row["evidence"][0]["evidence_page_num"] = "4"
    return row


def _spec_row_page_as_string() -> dict:
    row = _synthetic_row()
    row["evidence"][0]["evidence_page_num"] = "4"
    return row


def _doc_type_10K() -> dict:
    row = _row_on_d()
    row["doc_type"] = "10K"
    return row


@pytest.mark.parametrize(
    ("make_row", "field"),
    [
        (_without_evidence, "evidence"),
        (_page_as_string, "evidence_page_num"),
        (_spec_row_page_as_string, "evidence_page_num"),
        (_doc_type_10K, "doc_type"),
    ],
    ids=["no-evidence", "page-string", "spec-row-page-string", "doc-type-10K"],
)
def test_t1_3_load_questions_bad_rows(tmp_path, make_row, field):
    """T1.3: a bad row raises ValueError naming the row's id and the field (SPEC 1)."""
    path = _write_jsonl(tmp_path / "bad.jsonl", [make_row()])
    with pytest.raises(ValueError) as info:
        load_questions(path)
    message = str(info.value)
    assert "financebench_id_99901" in message
    assert field in message


# --- T1.4 (model) --------------------------------------------------------------------


@pytest.mark.model
def test_t1_4_model_files(repo_root, model_dir):
    """T1.4: pins/bge-base-en-v1.5.sha256 names the six model files from the root (DATA.md).

    Six lines in the format `shasum -a 256` prints (64 lowercase hex digits, two spaces,
    the path), each path `models/bge-base-en-v1.5/...`, as in pins/financebench.sha256;
    `shasum -a 256 -c` run from the root finds all six OK; the line of onnx/model.onnx
    has the SHA-256 of SPEC 1.
    """
    pins = repo_root / "pins" / "bge-base-en-v1.5.sha256"
    assert pins.is_file(), "pins/bge-base-en-v1.5.sha256 is missing (DATA.md, step 2)"
    lines = pins.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 6
    listed: dict[str, str] = {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64})  (models/bge-base-en-v1\.5/.+)", line)
        assert match, f"not a shasum line naming a model file from the root: {line!r}"
        digest, name = match.groups()
        assert name not in listed, f"{name} is listed twice"
        listed[name] = digest
    assert set(listed) == {f"models/bge-base-en-v1.5/{name}" for name in MODEL_FILES}
    assert listed["models/bge-base-en-v1.5/onnx/model.onnx"] == MODEL_ONNX_SHA256

    result = subprocess.run(
        ["shasum", "-a", "256", "-c", "pins/bge-base-en-v1.5.sha256"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    ok = [line for line in result.stdout.splitlines() if line.endswith(": OK")]
    assert len(ok) == 6
    assert len(result.stdout.splitlines()) == 6


# --- T1.5 ----------------------------------------------------------------------------


def test_t1_5_question_list_sha256():
    """T1.5: the question list hash (SPEC 1, 14)."""
    assert (
        question_list_sha256(["a", "b"])
        == "911169ddaaf146aff539f58c26c489af3b892dff0fe283c1c264c65ae5aa59a2"
    )


@pytest.mark.data
def test_t1_5_question_list_sha256_of_the_150_ids(financebench_file):
    """T1.5 (data): the 150 ids in file order (SPEC 1)."""
    ids = [row["financebench_id"] for row in _rows(financebench_file)]
    assert len(ids) == 150
    assert (
        question_list_sha256(ids)
        == "9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693"
    )


# --- T1.6 ----------------------------------------------------------------------------


def _dev_files(tmp_path: Path, items: list[dict]) -> tuple[Path, Path]:
    documents = tmp_path / "documents.json"
    documents.write_text(json.dumps([json.loads(spec_block("21", "json", 0))]), encoding="utf-8")
    questions = _write_jsonl(tmp_path / "questions.jsonl", items)
    return questions, documents


def _dev_item() -> dict:
    """The synthetic line of SPEC 21, with its evidence on pages 1 and 2."""
    item = json.loads(spec_block("21", "json", 1))
    quote = item["evidence"][0]["quote"]
    item["evidence"] = [{"page": 1, "quote": quote}, {"page": 2, "quote": quote}]
    return item


def test_t1_6_load_dev_questions(tmp_path):
    """T1.6: load_dev_questions keeps the pages and joins documents.json (SPEC 21, 23.1)."""
    item = _dev_item()
    questions, documents = _dev_files(tmp_path, [item])
    loaded = load_dev_questions(questions, documents)
    assert len(loaded) == 1
    question = loaded[0]
    assert question.gold_pages == (("APPLE_2022_10K", 1), ("APPLE_2022_10K", 2))
    assert question.company == "Apple"
    assert question.doc_type == "10k"
    assert question.justification == ""
    assert question == Question(
        id="dev-01",
        question=item["question"],
        answer=item["answer"],
        justification="",
        doc_id="APPLE_2022_10K",
        doc_type="10k",
        question_type="metrics-generated",
        company="Apple",
        gold_pages=(("APPLE_2022_10K", 1), ("APPLE_2022_10K", 2)),
        answer_kind="number",
    )
    assert page_recall([("APPLE_2022_10K", 1)], question.gold_pages, 1) == 0.5


def test_t1_6_load_dev_questions_unknown_document(tmp_path):
    """T1.6: an item on a document that documents.json lacks raises ValueError naming it."""
    oracle = _dev_item()
    oracle["dev_id"] = "dev-02"
    oracle["doc_id"] = "ORACLE_2023_10K"
    questions, documents = _dev_files(tmp_path, [_dev_item(), oracle])
    with pytest.raises(ValueError) as info:
        load_dev_questions(questions, documents)
    assert "dev-02" in str(info.value)
