"""The spending budget, its ledger and the API lock (SPEC 15, 23.1).

The ledger, `results/spend.jsonl`, has one line when an attempt is reserved and one when it
is settled: `{"time", "command", "key", "kind", "usd"}`. A settle line pairs with the latest
reservation of its key that is not yet settled. The ledger total is the sum of the settled
amounts plus the reserved amounts not yet settled (SPEC 15).
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import logging
from pathlib import Path

from filings.backoff import utc_now, utc_text
from filings.cost import claude_request_usd
from filings.files import append_jsonl, read_jsonl

log = logging.getLogger(__name__)

# SPEC 15: the bound of a request counts its bytes + 100 as input tokens.
REQUEST_BYTES_MARGIN = 100
KINDS = ("reserve", "settle")


def body_bytes(params: dict) -> int:
    """The request bytes of a body, `params` without `stream`, with the defaults of
    `json.dumps` (SPEC 15)."""
    return len(json.dumps(params).encode("utf-8"))


def request_bound_usd(
    model: str, request_bytes: int, max_tokens: int, batch: bool = False
) -> float:
    """(request bytes + 100) × the input price + `max_tokens` × the output price (SPEC 15).

    Haiku's higher rate card applies when the bytes + 100 exceed 100,000, as it does for a
    prompt of that many tokens, so this is the cost of that usage (SPEC 1, 12.6).
    """
    return claude_request_usd(model, request_bytes + REQUEST_BYTES_MARGIN, max_tokens, batch=batch)


def _read_ledger(path: Path) -> list[dict]:
    """The ledger's lines in order; a missing ledger has none (SPEC 15)."""
    path = Path(path)
    if not path.exists():
        return []
    lines = read_jsonl(path)
    for number, line in enumerate(lines, start=1):
        if not isinstance(line, dict) or line.get("kind") not in KINDS:
            raise ValueError(f"{path}: entry {number} is not a reserve or settle line")
    return lines


def _pair(lines: list[dict]) -> tuple[float, list[dict]]:
    """The settled amounts and the reserve lines that no settle line pairs with, in ledger
    order. Each settle line pairs with the latest unsettled reservation of its key."""
    settled = 0.0
    unsettled: dict[str, list[int]] = {}
    for index, line in enumerate(lines):
        if line["kind"] == "reserve":
            unsettled.setdefault(line["key"], []).append(index)
        else:
            settled += line["usd"]
            reserved = unsettled.get(line["key"])
            if reserved:
                reserved.pop()
    open_indexes = sorted(index for indexes in unsettled.values() for index in indexes)
    return settled, [lines[index] for index in open_indexes]


def ledger_total(path: Path) -> float:
    """The settled amounts plus the reserved amounts not yet settled; 0 for a missing ledger."""
    settled, open_lines = _pair(_read_ledger(path))
    return settled + sum(line["usd"] for line in open_lines)


def open_reservations(path: Path) -> list[dict]:
    """The reserve lines that no settle line pairs with, in ledger order (SPEC 15, 23.1)."""
    return _pair(_read_ledger(path))[1]


class Budget:
    """`.reserve(key, usd)`, `.settle(key, usd)`, `.fits(usd)` and `.stopped`.

    It reads the ledger total T0 when it is made, and its limit is min(T0 + `limit_usd`,
    `cap_usd`) (SPEC 15). Reading a missing ledger creates nothing; the first line written
    creates the file and its folder. `start_total` is T0 and `limit` the limit.
    """

    def __init__(
        self,
        limit_usd: float,
        ledger: Path = Path("results/spend.jsonl"),
        command: str = "",
        cap_usd: float = 100.0,
        *,
        now=utc_now,
    ) -> None:
        self.ledger = Path(ledger)
        self.command = command
        self._now = now
        settled, open_lines = _pair(_read_ledger(self.ledger))
        # The amounts of the reservations not yet settled, by key, oldest first.
        self._unsettled: dict[str, list[float]] = {}
        for line in open_lines:
            self._unsettled.setdefault(line["key"], []).append(line["usd"])
        self.start_total = settled + sum(line["usd"] for line in open_lines)
        self.limit = min(self.start_total + limit_usd, cap_usd)
        self._total = self.start_total
        self._stopped = False

    def _write(self, key: str, kind: str, usd: float) -> None:
        """Appends one ledger line, its time `now()` truncated to the second (SPEC 15, 23)."""
        time = utc_text(self._now())
        line = {"time": time, "command": self.command, "key": key, "kind": kind, "usd": usd}
        append_jsonl(self.ledger, line)

    def reserve(self, key: str, usd: float) -> bool:
        """Reserves `usd` under `key`, or returns False, and does so from then on, once a
        reservation would take the total past the limit (SPEC 15)."""
        if self._stopped:
            return False
        if self._total + usd > self.limit:
            self._stopped = True
            log.warning(
                "budget stop: reserving %s USD for %s would take the total of %s USD past "
                "the limit of %s USD; nothing more is sent",
                usd,
                key,
                self._total,
                self.limit,
            )
            return False
        self._write(key, "reserve", usd)
        self._unsettled.setdefault(key, []).append(usd)
        self._total += usd
        return True

    def settle(self, key: str, usd: float) -> None:
        """Replaces the latest reservation of `key` not yet settled by its cost `usd`."""
        reserved = self._unsettled.get(key)
        if not reserved:
            raise ValueError(f"no reservation of {key} is waiting to be settled")
        self._write(key, "settle", usd)
        self._total += usd - reserved.pop()

    def fits(self, usd: float) -> bool:
        """Whether a reservation of `usd` would fit now; it changes nothing, and is False once
        the budget has stopped (T15.8)."""
        return not self._stopped and self._total + usd <= self.limit

    @property
    def stopped(self) -> bool:
        return self._stopped


@contextlib.contextmanager
def api_lock(path: Path = Path("data/api.lock")):
    """An exclusive `fcntl.flock` on `path` for the whole `with` block (SPEC 15).

    It creates the file's folder if it is missing and opens the file, creating it and never
    deleting it. When the lock is held, by another process or by another open of the file in
    this one, it raises RuntimeError, naming the path.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(
                f"{path} is locked: another command that calls the API is running"
            ) from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
