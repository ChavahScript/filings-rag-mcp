"""run_meta, the meta object of every results file (TESTING T14.5 and T16.3; SPEC 16)."""

from __future__ import annotations

import getpass
import importlib.metadata
import json
import os
import platform
import socket
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from filings.freeze import GateInfo
from filings.meta import run_meta

STARTED = datetime(2027, 1, 5, 10, 0, 0, tzinfo=UTC)
ENDED = datetime(2027, 1, 5, 10, 20, 0, tzinfo=UTC)

# SPEC 16, the first table: the keys of every meta.
META_KEYS = {
    "command",
    "freeze_commit",
    "head",
    "freeze_sha256",
    "amendments",
    "started_utc",
    "ended_utc",
    "python",
    "packages",
    "machine",
}


@pytest.fixture(autouse=True)
def _from_the_root(repo_root, monkeypatch):
    """The commands run from the repository root (SPEC 23), where pyproject.toml is."""
    monkeypatch.chdir(repo_root)


def as_json(meta: dict) -> dict:
    """The meta as a results file records it."""
    return json.loads(json.dumps(meta))


def strings(value):
    """Every string value inside a JSON value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def test_t14_5_run_meta_records_what_the_gate_returned():
    """T14.5 (SPEC 14, 16): the gate's four values, and those of the development set."""
    gate = GateInfo("f" * 40, "e" * 40, "d" * 64, ("A1",))
    meta = as_json(run_meta(["filings.summary"], gate, STARTED, ENDED))
    assert meta["freeze_commit"] == "f" * 40
    assert meta["head"] == "e" * 40
    assert meta["freeze_sha256"] == "d" * 64
    assert meta["amendments"] == ["A1"]

    dev = GateInfo(None, "e" * 40, None, ())
    meta = as_json(run_meta(["filings.summary"], dev, STARTED, ENDED))
    assert meta["freeze_commit"] is None
    assert meta["head"] == "e" * 40
    assert meta["freeze_sha256"] is None
    assert meta["amendments"] == []


def test_t16_3_run_meta_keys_and_values(repo_root, tmp_path, monkeypatch):
    """T16.3 (SPEC 16): the keys and values of the meta, and nothing about the machine's user.

    The pyproject.toml read is the one beside the filings package, whatever the working
    folder (SPEC 16, `packages`): here an empty temporary folder, which has none.
    """
    monkeypatch.chdir(tmp_path)
    gate = GateInfo("f" * 40, "e" * 40, "d" * 64, ("A1",))
    meta = as_json(run_meta(["filings.summary"], gate, STARTED, ENDED))
    assert set(meta) == META_KEYS
    assert meta["command"] == ["filings.summary"]
    assert meta["started_utc"] == "2027-01-05T10:00:00Z"
    assert meta["ended_utc"] == "2027-01-05T10:20:00Z"
    assert meta["python"] == platform.python_version()

    pyproject = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = pyproject["project"]["dependencies"]
    assert all("==" in dep for dep in dependencies), dependencies
    names = [dep.split("==", 1)[0] for dep in dependencies]  # as written, not normalised
    assert meta["packages"] == {name: importlib.metadata.version(name) for name in names}

    assert set(meta["machine"]) == {"system", "release", "machine", "cpus"}
    assert meta["machine"] == {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "cpus": os.cpu_count(),
    }

    private = [socket.gethostname(), getpass.getuser(), str(Path.home())]
    leaks = [value for value in strings(meta) if any(p and p in value for p in private)]
    assert not leaks, "a meta value holds the host name, the user name or the home folder"
