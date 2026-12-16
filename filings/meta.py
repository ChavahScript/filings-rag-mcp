"""The meta object of the results files (SPEC 16, 23.1)."""

from __future__ import annotations

import importlib.metadata
import os
import platform
import tomllib
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import filings
from filings.backoff import utc_text

if TYPE_CHECKING:
    from filings.freeze import GateInfo


def _pyproject() -> Path:
    """The pyproject.toml beside the filings package that runs, whatever the working folder
    (SPEC 16, `packages`)."""
    return Path(filings.__file__).parent.parent / "pyproject.toml"


def packages() -> dict[str, str]:
    """Name → installed version for each dependency of `[project].dependencies`, the name as
    written there before its `==` (SPEC 16)."""
    project = tomllib.loads(_pyproject().read_text(encoding="utf-8"))["project"]
    names = [dependency.split("==", 1)[0].strip() for dependency in project["dependencies"]]
    return {name: importlib.metadata.version(name) for name in names}


def machine() -> dict:
    """The machine, without a host name, a user name or a path (SPEC 16)."""
    return {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "cpus": os.cpu_count(),
    }


def run_meta(
    command: list[str], gate: GateInfo, started: datetime, ended: datetime, **extra
) -> dict:
    """The `meta` object of SPEC 16, with `extra` added as further keys."""
    meta = {
        "command": list(command),
        "freeze_commit": gate.freeze_commit,
        "head": gate.head,
        "freeze_sha256": gate.freeze_sha256,
        "amendments": list(gate.amendments),
        "started_utc": utc_text(started),
        "ended_utc": utc_text(ended),
        "python": platform.python_version(),
        "packages": packages(),
        "machine": machine(),
    }
    meta.update(extra)
    return meta
