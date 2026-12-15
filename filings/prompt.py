"""The answer and grader prompts (SPEC 9, 10.1, 11.1, 23.1)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from filings.search import Passage


def render_passages(passages: list[Passage]) -> str:
    raise NotImplementedError


def render_answer_prompt(question: str, passages: list[Passage]) -> str:
    raise NotImplementedError


def render_grader_prompt(
    question: str, gold_answer: str, justification: str, candidate: str
) -> str:
    raise NotImplementedError


def nemotron_messages(prompt: str, reasoning: bool) -> list[dict]:
    raise NotImplementedError
