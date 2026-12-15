"""Questions and documents (SPEC 1, 3.1, 21, 23.1)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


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


def load_questions(path: Path) -> list[Question]:
    raise NotImplementedError


def load_dev_questions(path: Path, documents: Path) -> list[Question]:
    raise NotImplementedError


def load_documents(path: Path) -> list[DocumentInfo]:
    raise NotImplementedError
