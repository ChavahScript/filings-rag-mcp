"""The answer and grader prompts (SPEC 9, 10.1, 11.1, 23.1).

The templates are read from `prompts/` under the working folder, the repository root from
which every command runs (SPEC 23). A template is filled by splitting it at its
placeholders and joining the parts with the values, so text inside a value is never
substituted (SPEC 9).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from filings.chunk import header

if TYPE_CHECKING:
    from filings.search import Passage

ANSWER_TEMPLATE = Path("prompts/answer.txt")
GRADER_TEMPLATE = Path("prompts/grader.txt")


def _template(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _fill(template: str, values: dict[str, str], path: Path) -> str:
    """The template with each `{name}` of `values`, found exactly once, replaced by its value."""
    spots = []
    for name, value in values.items():
        placeholder = "{" + name + "}"
        count = template.count(placeholder)
        if count != 1:
            raise ValueError(f"{path} holds {placeholder} {count} times, not once")
        spots.append((template.index(placeholder), placeholder, value))
    parts = []
    position = 0
    for start, placeholder, value in sorted(spots):
        parts += [template[position:start], value]
        position = start + len(placeholder)
    parts.append(template[position:])
    return "".join(parts)


def render_passages(passages: list[Passage]) -> str:
    """`[P{i}] {header}\\n{chunk text}` for i = 1 ... n, joined with "\\n\\n" (SPEC 9); the
    header is the chunk's header of SPEC 4."""
    return "\n\n".join(
        f"[P{i}] {header(p.company, p.form, p.doc_id, p.page)}\n{p.text}"
        for i, p in enumerate(passages, start=1)
    )


def render_answer_prompt(question: str, passages: list[Passage]) -> str:
    """prompts/answer.txt with the passages block and the question (SPEC 9)."""
    values = {"passages": render_passages(passages), "question": question}
    return _fill(_template(ANSWER_TEMPLATE), values, ANSWER_TEMPLATE)


def render_grader_prompt(
    question: str, gold_answer: str, justification: str, candidate: str
) -> str:
    """prompts/grader.txt with the question, the reference answer, the analyst's note (which
    may be empty) and the candidate's visible answer (SPEC 11.1)."""
    values = {
        "question": question,
        "gold_answer": gold_answer,
        "justification": justification,
        "candidate": candidate,
    }
    return _fill(_template(GRADER_TEMPLATE), values, GRADER_TEMPLATE)


def nemotron_messages(prompt: str, reasoning: bool) -> list[dict]:
    """The system message `/think` or `/no_think` and nothing else, then the prompt
    (SPEC 9, 10.1)."""
    return [
        {"role": "system", "content": "/think" if reasoning else "/no_think"},
        {"role": "user", "content": prompt},
    ]
