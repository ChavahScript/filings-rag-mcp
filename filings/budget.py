"""The spending budget and its ledger (SPEC 15, 23.1)."""

from __future__ import annotations

from pathlib import Path

from filings.backoff import utc_now


def request_bound_usd(
    model: str, request_bytes: int, max_tokens: int, batch: bool = False
) -> float:
    raise NotImplementedError


def ledger_total(path: Path) -> float:
    raise NotImplementedError


def open_reservations(path: Path) -> list[dict]:
    raise NotImplementedError


class Budget:
    """`.reserve(key, usd)`, `.settle(key, usd)`, `.fits(usd)` and `.stopped`."""

    def __init__(
        self,
        limit_usd: float,
        ledger: Path = Path("results/spend.jsonl"),
        command: str = "",
        cap_usd: float = 100.0,
        *,
        now=utc_now,
    ) -> None:
        raise NotImplementedError

    def reserve(self, key: str, usd: float) -> bool:
        raise NotImplementedError

    def settle(self, key: str, usd: float) -> None:
        raise NotImplementedError

    def fits(self, usd: float) -> bool:
        raise NotImplementedError

    @property
    def stopped(self) -> bool:
        raise NotImplementedError


def api_lock(path: Path = Path("data/api.lock")):
    """A context manager; raises RuntimeError, naming the path, when the lock is held."""
    raise NotImplementedError
