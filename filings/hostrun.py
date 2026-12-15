"""The Nemotron runs on the GPU host (SPEC 10.1, 14, 15, 23.1).

Standard library, filings.backoff and filings.config only (T10.11).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path


class PreflightError(Exception):
    """A prompt failed the checks before the run (SPEC 10.1); the message names it."""


class PacketError(Exception):
    """A packet or host file does not hash as it should (SPEC 14); the message names it."""


def request_body(run: dict, prompt: str) -> dict:
    raise NotImplementedError


@dataclass(frozen=True)
class StreamResult:
    text: str
    finish_reason: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    t_first_token: float | None
    t_first_answer: float | None
    t_end: float | None
    models: tuple[str, ...]


def read_stream(
    lines: Iterable[bytes], clock: Callable[[], float], reasoning: bool
) -> StreamResult:
    raise NotImplementedError


def preflight(prompts: list[tuple[str, str]], run: dict, *, get_json, post_json) -> list[int]:
    raise NotImplementedError


def run_requests(
    prompts: list[tuple[str, str]],
    run: dict,
    *,
    get_json,
    post_json,
    open_stream,
    clock,
    sleep,
    rand,
    stop_at: float | None = None,
    concurrency: int = 8,
) -> list[dict]:
    raise NotImplementedError


def clock_lock(csv_text: str) -> list[str]:
    raise NotImplementedError


def record_clocks(path: Path, *, run_cmd, fields: str) -> list[str]:
    raise NotImplementedError


def verify_packet(packet: Path, repo: Path) -> dict:
    raise NotImplementedError


def verify_host(freeze: Path, repo: Path, *, home: Path, run_cmd) -> None:
    raise NotImplementedError


def record_host(repo: Path, *, home: Path, run_cmd, now) -> dict:
    raise NotImplementedError


def run_setting(
    packet: Path,
    run_name: str,
    out_dir: Path,
    *,
    get_json,
    post_json,
    open_stream,
    clock,
    sleep,
    rand,
    now,
    run_cmd,
    sampler,
    server_log: Path,
    stop_at: float | None = None,
) -> dict:
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError


if __name__ == "__main__":
    raise SystemExit(main())
