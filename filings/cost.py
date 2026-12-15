"""Costs (SPEC 1, 12.6, 23.1)."""

from __future__ import annotations


def claude_request_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_write_5m: int = 0,
    cache_write_1h: int = 0,
    cache_read: int = 0,
    batch: bool = False,
) -> float:
    raise NotImplementedError


def per_1000(costs: list[float]) -> float:
    raise NotImplementedError


def gpu_per_1000(wall_seconds: float, n_questions: int, usd_per_hour: float = 0.8048) -> float:
    raise NotImplementedError
