"""The freeze and its gate (SPEC 14, 23.1)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from filings.questions import Question

FROZEN_PATHS = ("filings/", "prompts/", "config/", "scripts/", "uv.lock", "pyproject.toml")

MAC_FILES = (
    "config/eval.toml",
    "dev/questions.jsonl",
    "pins/bge-base-en-v1.5.sha256",
    "pins/dev.sha256",
    "pins/financebench.sha256",
    "pins/nemotron-nano-9b-v2-fp8.sha256",
    "prompts/answer.txt",
    "prompts/grader.txt",
    "pyproject.toml",
    "uv.lock",
)


class FreezeError(RuntimeError):
    """A rule of the gate failed (SPEC 14): `rule`, `path` and `message`."""

    def __init__(self, rule: str, path: str | None, message: str) -> None:
        super().__init__(message)
        self.rule = rule
        self.path = path
        self.message = message


def question_list_sha256(ids: list[str]) -> str:
    raise NotImplementedError


@dataclass(frozen=True)
class GateInfo:
    freeze_commit: str | None
    head: str
    freeze_sha256: str | None
    amendments: tuple[str, ...]


def gate(repo: Path) -> GateInfo:
    raise NotImplementedError


def verify_freeze(path: Path) -> dict:
    raise NotImplementedError


def dev_info(repo: Path) -> GateInfo:
    raise NotImplementedError


def load_test_questions(repo: Path, dataset: Path) -> tuple[list[Question], GateInfo]:
    raise NotImplementedError


def build_freeze(repo: Path, dataset: Path, host_record: dict, frozen_utc: str) -> dict:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
