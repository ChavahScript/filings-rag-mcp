"""TESTING 15: the bound, the ledger, the budget and the lock (SPEC 15, 23.1).

The ledger, budget and lock are tested on temporary files (TESTING 15).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from filings import grade, run_claude
from filings.budget import Budget, api_lock, ledger_total, open_reservations, request_bound_usd
from filings.freeze import FreezeError


def fake_now() -> datetime:
    """The fake now of TESTING (harness): timezone-aware, in UTC, with a fraction of a second."""
    return datetime(2026, 12, 20, 10, 0, 0, 123456, tzinfo=UTC)


def entry(key: str, kind: str, usd: float, time: str = "2026-12-15T00:00:00Z") -> dict:
    """A ledger line in the format of SPEC 15."""
    return {"time": time, "command": "filings.run_claude", "key": key, "kind": kind, "usd": usd}


def write_ledger(path, entries: list[dict]) -> None:
    path.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")


# --- T15.1 -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("args", "kwargs", "expected"),
    [
        (("claude-sonnet-5-5", 20000, 16384), {}, 0.20404),
        (("claude-opus-5-5", 6000, 8192), {"batch": True}, 0.09412),
        (("claude-haiku-5-5", 99900, 1000), {}, 0.0105),  # the lower rate card
        (("claude-haiku-5-5", 99901, 1000), {}, 0.0525005),  # the higher rate card
    ],
)
def test_t15_1_request_bound_usd(args, kwargs, expected):
    assert abs(request_bound_usd(*args, **kwargs) - expected) <= 1e-12


# --- T15.2 -------------------------------------------------------------------------------

LEDGER_1 = [
    entry("a#1", "reserve", 1.00),
    entry("a#1", "settle", 1.00),
    entry("b#1", "reserve", 2.50),
    entry("b#1", "settle", 2.50),
    entry("c#1", "reserve", 0.30),
    entry("c#1", "settle", 0.20),
    entry("d#1", "reserve", 0.40),
]
LEDGER_2 = [
    entry("dev/haiku-1/dev-01#1", "reserve", 0.30),
    entry("dev/haiku-1/dev-01#1", "settle", 0.10),
    entry("dev/haiku-1/dev-01#1", "reserve", 0.20),
    entry("dev/haiku-1/dev-01#1", "settle", 0.05),
]
LEDGER_3 = [  # a crash: the first command never settles its reservation
    entry("k#1", "reserve", 0.30, time="2026-12-15T00:00:00Z"),
    entry("k#1", "reserve", 0.20, time="2026-12-15T01:00:00Z"),
    entry("k#1", "settle", 0.05, time="2026-12-15T01:00:01Z"),
]


@pytest.mark.parametrize(
    ("entries", "total", "open_entries"),
    [
        (LEDGER_1, 4.10, [LEDGER_1[6]]),
        (LEDGER_2, 0.15, []),
        (LEDGER_3, 0.35, [LEDGER_3[0]]),
    ],
)
def test_t15_2_ledger_total_and_open_reservations(tmp_path, entries, total, open_entries):
    path = tmp_path / "spend.jsonl"
    write_ledger(path, entries)
    assert abs(ledger_total(path) - total) <= 1e-12
    assert open_reservations(path) == open_entries


def test_t15_2_budget_after_a_crash(tmp_path):
    path = tmp_path / "spend.jsonl"
    write_ledger(path, LEDGER_3[:1])
    assert abs(ledger_total(path) - 0.30) <= 1e-12

    budget = Budget(limit_usd=1, ledger=path, now=fake_now)
    # T0 is 0.30, so the limit is min(0.30 + 1, 100) = 1.30.
    assert budget.fits(0.99) is True
    assert budget.fits(1.01) is False
    assert budget.reserve("k#1", 0.20) is True
    budget.settle("k#1", 0.05)

    assert abs(ledger_total(path) - 0.35) <= 1e-12
    assert open_reservations(path) == [LEDGER_3[0]]


# --- T15.3 -------------------------------------------------------------------------------


@pytest.mark.parametrize(("total", "allowed"), [(99.80, False), (99.79, True)])
def test_t15_3_the_cap(tmp_path, total, allowed):
    path = tmp_path / "spend.jsonl"
    write_ledger(path, [entry("x#1", "reserve", total), entry("x#1", "settle", total)])
    budget = Budget(limit_usd=10, ledger=path, now=fake_now)
    assert budget.reserve("k#1", 0.20404) is allowed  # 100.00404 > 100; 99.99404


def test_t15_3_the_limit(tmp_path):
    path = tmp_path / "spend.jsonl"
    path.write_text("", encoding="utf-8")
    budget = Budget(limit_usd=0.5, ledger=path, now=fake_now)
    assert budget.reserve("k1#1", 0.20404) is True
    assert budget.reserve("k2#1", 0.20404) is True
    assert budget.reserve("k3#1", 0.20404) is False  # 0.61212 > 0.5


# --- T15.6 -------------------------------------------------------------------------------

SECOND_COMMAND = """
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from filings.budget import api_lock
with api_lock(Path(sys.argv[2])):
    print("request sent")
"""


def test_t15_6_a_second_api_command_exits_before_any_request(tmp_path, repo_root):
    lock = tmp_path / "api.lock"
    with api_lock(lock):
        second = subprocess.run(
            [sys.executable, "-I", "-c", SECOND_COMMAND, str(repo_root), str(lock)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    assert second.returncode != 0
    assert "RuntimeError" in second.stderr
    assert lock.name in second.stderr  # SPEC 23.1: the error names the path
    assert "request sent" not in second.stdout


class RecordingClient:
    """A fake Claude client: any call through it, such as messages.batches.create, is recorded."""

    def __init__(self, calls: list[str], path: str = "client") -> None:
        self._calls = calls
        self._path = path

    def __getattr__(self, name: str) -> RecordingClient:
        if name.startswith("_"):
            raise AttributeError(name)
        return RecordingClient(self._calls, f"{self._path}.{name}")

    def __call__(self, *args, **kwargs):
        self._calls.append(self._path)
        raise AssertionError(f"{self._path} was called")


def runtime_error_of(main, *args, **kwargs) -> RuntimeError:
    """The RuntimeError that main raises. NotImplementedError, itself a RuntimeError, is
    raised again, so that a stub fails."""
    try:
        main(*args, **kwargs)
    except NotImplementedError:
        raise
    except RuntimeError as exc:
        return exc
    raise AssertionError(f"{main.__module__}.main did not raise")


def test_t15_6_each_main_stops_at_the_lock(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # an empty temporary folder
    calls: list[str] = []
    sleeps: list[float] = []
    with api_lock(Path("data/api.lock")):
        errors = [
            runtime_error_of(
                run_claude.main, ["--setting", "single", "--run", "haiku-1", "--budget-usd", "1"]
            ),
            runtime_error_of(
                grade.main,
                ["--budget-usd", "1"],
                client=RecordingClient(calls),
                now=fake_now,
                sleep=sleeps.append,
                rand=lambda: 0.5,
            ),
        ]
    for error in errors:
        assert not isinstance(error, FreezeError)  # the lock comes before the gate
        assert "data/api.lock" in str(error)  # SPEC 23.1: the error names the path
    assert calls == []
    assert sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")) == [
        "data",
        "data/api.lock",
    ]


# --- T15.8 -------------------------------------------------------------------------------


def test_t15_8_fits(tmp_path):
    path = tmp_path / "spend.jsonl"
    path.write_text("", encoding="utf-8")
    budget = Budget(limit_usd=0.5, ledger=path, now=fake_now)

    assert budget.fits(0.3) is True
    assert budget.reserve("k1", 0.3) is True
    assert budget.fits(0.3) is False
    assert budget.stopped is False
    budget.settle("k1", 0.1)
    assert budget.fits(0.3) is True  # 0.4 <= 0.5
    assert budget.reserve("k2", 0.45) is False
    assert budget.stopped is True
    assert budget.fits(0.01) is False


# --- T15.9 -------------------------------------------------------------------------------


@pytest.mark.parametrize("command", [None, "filings.grade"], ids=["default", "given"])
def test_t15_9_a_missing_ledger(tmp_path, command):
    """T15.9, as the row gives it (no command), then with a command given to Budget."""
    path = tmp_path / "results" / "spend.jsonl"  # neither the file nor its folder exists

    assert ledger_total(path) == 0
    assert open_reservations(path) == []

    given = {} if command is None else {"command": command}
    budget = Budget(limit_usd=1, ledger=path, now=fake_now, **given)
    assert not path.parent.exists()  # the reservation is what creates the folder
    assert budget.reserve("k#1", 0.2) is True

    assert path.is_file()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    line = json.loads(lines[0])
    assert set(line) == {"time", "command", "key", "kind", "usd"}  # the line format of SPEC 15
    assert line["time"] == "2026-12-20T10:00:00Z"  # now(), truncated to the second (SPEC 23)
    assert (line["key"], line["kind"], line["usd"]) == ("k#1", "reserve", 0.2)
    # SPEC 15: the string given to Budget as command, as it is; "", the default, when none is.
    assert line["command"] == ("" if command is None else command)
