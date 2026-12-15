"""The meta object of the results files (SPEC 16, 23.1)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from filings.freeze import GateInfo


def run_meta(
    command: list[str], gate: GateInfo, started: datetime, ended: datetime, **extra
) -> dict:
    raise NotImplementedError
