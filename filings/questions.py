"""Questions and documents (SPEC 1, 3.1, 21, 23.1)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

QUESTION_TYPES = ("metrics-generated", "domain-relevant", "novel-generated")
DOC_TYPES = ("10k", "10q", "8k", "Earnings")
ANSWER_KINDS = ("number", "words")
# SPEC 21: the keys of a line of dev/questions.jsonl, of an evidence item there, and of an
# entry of dev/documents.json.
DEV_ITEM_KEYS = frozenset(
    {"dev_id", "doc_id", "question", "answer", "evidence", "question_type", "answer_kind"}
)
DEV_EVIDENCE_KEYS = frozenset({"page", "quote"})
DEV_DOCUMENT_KEYS = frozenset({"doc_id", "company", "doc_type", "source_url"})


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    answer: str
    justification: str
    doc_id: str
    doc_type: str
    question_type: str
    company: str
    gold_pages: tuple[tuple[str, int], ...]
    answer_kind: str | None


@dataclass(frozen=True)
class DocumentInfo:
    doc_name: str
    company: str
    doc_type: str
    doc_link: str


def _json_lines(path: Path) -> list[tuple[int, Any]]:
    """Each line of a JSON Lines file that is not blank, with its number counted from 1."""
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            rows.append((number, json.loads(line)))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}: line {number} is not JSON") from exc
    return rows


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class _Fields:
    """Reads the fields of one row or item, raising ValueError naming it and the field."""

    def __init__(self, path: Path, name: str, obj: Any) -> None:
        if not isinstance(obj, dict):
            raise ValueError(f"{path}: {name}: not a JSON object")
        self.path = path
        self.name = name
        self.obj = obj

    def _error(self, field: str, problem: str) -> ValueError:
        return ValueError(f"{self.path}: {self.name}: {field} {problem}")

    def get(self, key: str, field: str | None = None) -> Any:
        if key not in self.obj:
            raise self._error(field or key, "is missing")
        return self.obj[key]

    def string(self, key: str, field: str | None = None) -> str:
        value = self.get(key, field)
        if not isinstance(value, str):
            raise self._error(field or key, f"must be a string, not {type(value).__name__}")
        return value

    def optional_string(self, key: str) -> str | None:
        value = self.get(key)
        if value is not None and not isinstance(value, str):
            raise self._error(key, f"must be a string or null, not {type(value).__name__}")
        return value

    def integer(self, key: str, field: str, least: int) -> int:
        value = self.get(key, field)
        if not _is_int(value):
            raise self._error(field, f"must be an integer, not {type(value).__name__}")
        if value < least:
            raise self._error(field, f"must be at least {least}, not {value}")
        return value

    def choice(self, key: str, allowed: tuple[str, ...]) -> str:
        value = self.string(key)
        if value not in allowed:
            raise self._error(key, f"must be one of {', '.join(allowed)}, not {value!r}")
        return value

    def items(self, key: str, least: int, most: int | None = None) -> list:
        value = self.get(key)
        if not isinstance(value, list):
            raise self._error(key, f"must be a list, not {type(value).__name__}")
        if len(value) < least or (most is not None and len(value) > most):
            count = f"{least} to {most}" if most is not None else f"at least {least}"
            raise self._error(key, f"must hold {count} items, not {len(value)}")
        return value

    def exact_keys(self, keys: frozenset[str], field: str | None = None) -> None:
        missing = sorted(keys - set(self.obj))
        if missing:
            raise self._error(f"{field}.{missing[0]}" if field else missing[0], "is missing")
        extra = sorted(set(self.obj) - keys)
        if extra:
            where = f"{field} has" if field else "has"
            raise ValueError(f"{self.path}: {self.name}: {where} the unknown key {extra[0]}")


def _row_name(number: int, row: Any) -> str:
    """A FinanceBench row as messages name it: its financebench_id, else its line."""
    if isinstance(row, dict) and isinstance(row.get("financebench_id"), str):
        return row["financebench_id"]
    return f"line {number}"


def load_questions(path: Path) -> list[Question]:
    """The questions of a file in the row format of SPEC 1, in file order.

    Each gold page is `evidence_page_num` + 1 (SPEC 3.1), one per evidence item, duplicates
    kept; a null justification becomes "". A row that lacks a field read here, gives it
    another type, or has a `question_type` or `doc_type` outside SPEC 1's values raises
    ValueError naming the row's financebench_id and the field.
    """
    questions = []
    for number, row in _json_lines(path):
        fields = _Fields(path, _row_name(number, row), row)
        qid = fields.string("financebench_id")
        company = fields.string("company")
        doc_id = fields.string("doc_name")
        question_type = fields.choice("question_type", QUESTION_TYPES)
        question = fields.string("question")
        answer = fields.string("answer")
        justification = fields.optional_string("justification")
        evidence = fields.items("evidence", 1, 3)
        doc_type = fields.choice("doc_type", DOC_TYPES)
        gold_pages = []
        for i, item in enumerate(evidence):
            where = f"evidence[{i}]"
            if not isinstance(item, dict):
                raise ValueError(f"{path}: {qid}: {where} is not a JSON object")
            entry = _Fields(path, qid, item)
            doc_name = entry.string("doc_name", f"{where}.doc_name")
            page = entry.integer("evidence_page_num", f"{where}.evidence_page_num", 0)
            gold_pages.append((doc_name, page + 1))
        questions.append(
            Question(
                id=qid,
                question=question,
                answer=answer,
                justification=justification if justification is not None else "",
                doc_id=doc_id,
                doc_type=doc_type,
                question_type=question_type,
                company=company,
                gold_pages=tuple(gold_pages),
                answer_kind=None,
            )
        )
    return questions


def _dev_documents(documents: Path) -> dict[str, dict[str, str]]:
    """The entries of dev/documents.json by doc_id (SPEC 21)."""
    entries = json.loads(documents.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError(f"{documents}: not a JSON array")
    by_id: dict[str, dict[str, str]] = {}
    for i, entry in enumerate(entries):
        name = (
            entry["doc_id"]
            if isinstance(entry, dict) and isinstance(entry.get("doc_id"), str)
            else f"entry {i}"
        )
        fields = _Fields(documents, name, entry)
        fields.exact_keys(DEV_DOCUMENT_KEYS)
        doc_id = fields.string("doc_id")
        if doc_id in by_id:
            raise ValueError(f"{documents}: {doc_id}: listed twice")
        by_id[doc_id] = {
            "company": fields.string("company"),
            "doc_type": fields.choice("doc_type", DOC_TYPES),
            "source_url": fields.string("source_url"),
        }
    return by_id


def load_dev_questions(path: Path, documents: Path) -> list[Question]:
    """The development questions of dev/questions.jsonl, joined with dev/documents.json.

    `company` and `doc_type` come from the document's entry, `justification` is "", and
    `gold_pages` is (doc_id, page) for each evidence item in list order, the pages as they
    are (SPEC 21, 3.1). An item that lacks a key, has another type, or names a doc_id that
    dev/documents.json lacks raises ValueError naming the item's dev_id.
    """
    by_id = _dev_documents(documents)
    questions = []
    for number, item in _json_lines(path):
        name = (
            item["dev_id"]
            if isinstance(item, dict) and isinstance(item.get("dev_id"), str)
            else f"line {number}"
        )
        fields = _Fields(path, name, item)
        fields.exact_keys(DEV_ITEM_KEYS)
        dev_id = fields.string("dev_id")
        doc_id = fields.string("doc_id")
        question = fields.string("question")
        answer = fields.string("answer")
        evidence = fields.items("evidence", 1)
        question_type = fields.choice("question_type", QUESTION_TYPES)
        answer_kind = fields.choice("answer_kind", ANSWER_KINDS)
        gold_pages = []
        for i, entry in enumerate(evidence):
            where = f"evidence[{i}]"
            if not isinstance(entry, dict):
                raise ValueError(f"{path}: {dev_id}: {where} is not a JSON object")
            evidence_fields = _Fields(path, dev_id, entry)
            evidence_fields.exact_keys(DEV_EVIDENCE_KEYS, where)
            page = evidence_fields.integer("page", f"{where}.page", 1)
            evidence_fields.string("quote", f"{where}.quote")
            gold_pages.append((doc_id, page))
        document = by_id.get(doc_id)
        if document is None:
            raise ValueError(f"{path}: {dev_id}: doc_id {doc_id} is not in {documents}")
        questions.append(
            Question(
                id=dev_id,
                question=question,
                answer=answer,
                justification="",
                doc_id=doc_id,
                doc_type=document["doc_type"],
                question_type=question_type,
                company=document["company"],
                gold_pages=tuple(gold_pages),
                answer_kind=answer_kind,
            )
        )
    return questions


def load_documents(path: Path) -> list[DocumentInfo]:
    """One entry per document of the FinanceBench file, sorted by doc_name in code-point order.

    It reads only `doc_name`, `company`, `doc_type` and `doc_link` (SPEC 23.1). Two rows of
    one document that differ in one of them raise ValueError naming the document.
    """
    by_name: dict[str, DocumentInfo] = {}
    for number, row in _json_lines(path):
        fields = _Fields(path, _row_name(number, row), row)
        info = DocumentInfo(
            doc_name=fields.string("doc_name"),
            company=fields.string("company"),
            doc_type=fields.choice("doc_type", DOC_TYPES),
            doc_link=fields.string("doc_link"),
        )
        seen = by_name.setdefault(info.doc_name, info)
        if seen != info:
            differ = [
                name
                for name in ("company", "doc_type", "doc_link")
                if getattr(seen, name) != getattr(info, name)
            ]
            raise ValueError(
                f"{path}: document {info.doc_name}: its rows differ in {', '.join(differ)}"
            )
    return [by_name[name] for name in sorted(by_name)]
