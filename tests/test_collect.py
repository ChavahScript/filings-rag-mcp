"""TESTING section 16: the results files and collect (SPEC 16, 10.1, 10.3).

T16.3 (run_meta) is in tests/test_meta.py, and T16.4 and T16.5 (the session scripts) are in
tests/test_host_scripts.py. The temporary repository of T16.2 is made with
the local git command, with no global or system git configuration; nothing is fetched or
pushed, and every file in it is made up for the test.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from testsupport import TESTING, code_blocks, doc_section, spec_block

from filings.collect import check_prompt_hashes, collect

# --- T16.1 -------------------------------------------------------------------------------

HASHES = {
    "financebench_id_99901": "a" * 64,
    "financebench_id_99902": "b" * 64,
    "financebench_id_99903": "c" * 64,
}


def three_runs() -> dict[str, dict[str, str]]:
    """The three runs of a setting, in the order of T16.1."""
    return {run: dict(HASHES) for run in ("nemotron-off", "nemotron-on", "haiku-1")}


def test_t16_1_check_prompt_hashes():
    """T16.1 (SPEC 16, 23.1): every run of a setting has each question with the same hash."""
    assert check_prompt_hashes(three_runs()) is None

    runs = three_runs()
    runs["haiku-1"]["financebench_id_99902"] = "d" * 64
    with pytest.raises(ValueError) as info:
        check_prompt_hashes(runs)
    message = str(info.value)
    for name in ("financebench_id_99902", "nemotron-off", "haiku-1"):
        assert name in message, f"{name} is not named: {message}"

    runs = three_runs()
    del runs["haiku-1"]["financebench_id_99903"]
    with pytest.raises(ValueError) as info:
        check_prompt_hashes(runs)
    message = str(info.value)
    for name in ("financebench_id_99903", "haiku-1"):
        assert name in message, f"{name} is not named: {message}"


# --- T16.2 -------------------------------------------------------------------------------

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}
GIT_UNSET = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")

# SPEC 16: the keys of an answer row, of every meta, and of a GPU run's meta.
ANSWER_KEYS = {
    "id",
    "prompt_sha256",
    "status",
    "reason",
    "attempts",
    "visible_answer",
    "final_answer",
    "citations",
    "bad_citations",
    "declined",
    "flags",
    "stop_reason",
    "refusal_category",
    "model",
    "response_id",
    "input_tokens",
    "output_tokens",
    "cache_write_5m",
    "cache_write_1h",
    "cache_read",
    "ttfa",
    "total",
    "cost_usd",
}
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

# SPEC 14: the six files of a development packet.
DEV_PACKET_FILES = (
    "config/eval.toml",
    "filings/__init__.py",
    "filings/backoff.py",
    "filings/config.py",
    "filings/hostrun.py",
    "pins/nemotron-nano-9b-v2-fp8.sha256",
)

# T16.2: the prompt of both questions, with two passage headers.
PROMPT = (
    "[P1] Apple, Form 10-K, APPLE_2022_10K, page 3\nTotal 1,234\n\n"
    "[P2] Apple, Form 10-K, APPLE_2022_10K, page 4\nTotal 5,678\n\n"
    "Question: What is the total?"
)
COMPLETIONS = {
    "dev-01": "Total [P1][P3].\nFinal answer: 1,234",
    "dev-02": "Final answer: cannot be determined from the passages",
}
# T10.19: the first line of the clock file.
CLOCK_LINE = (
    "2026/12/15 10:00:00.000, 210 MHz, 2040 MHz, 2040 MHz, 2040 MHz, 6251 MHz, 6251 MHz, "
    "0x0000000000000001, Not Active"
)
# T16.2: C, the clock file as read by the rule of SPEC 10.1.
CLOCKS = {
    "timestamp": "2026/12/15 10:00:00.000",
    "clocks.sm": 210,
    "clocks.max.sm": 2040,
    "clocks.applications.graphics": 2040,
    "clocks.default_applications.graphics": 2040,
    "clocks.applications.memory": 6251,
    "clocks.default_applications.memory": 6251,
    "clocks_event_reasons.active": "0x0000000000000001",
    "clocks_event_reasons.applications_clocks_setting": "Not Active",
}
INT_CLOCKS = {
    "clocks.sm",
    "clocks.max.sm",
    "clocks.applications.graphics",
    "clocks.default_applications.graphics",
    "clocks.applications.memory",
    "clocks.default_applications.memory",
}


def git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in GIT_UNSET} | GIT_ENV
    done = subprocess.run(
        ["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done.stdout


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def json_lines(items: list[dict]) -> str:
    return "".join(json.dumps(item) + "\n" for item in items)


def fake_now() -> datetime:
    """The fake now of TESTING's "No waiting": a fixed, timezone-aware UTC time."""
    return datetime(2026, 12, 15, 11, 0, 0, tzinfo=UTC)


@pytest.fixture
def isolated_git(monkeypatch):
    """The git commands of the code under test see no global or system configuration."""
    for name, value in GIT_ENV.items():
        monkeypatch.setenv(name, value)
    for name in GIT_UNSET:
        monkeypatch.delenv(name, raising=False)


def host_row(qid: str, prompt_sha: str, completion: str, sent: float) -> dict:
    """An answered row of rows.jsonl in the format of SPEC 16."""
    return {
        "id": qid,
        "prompt_sha256": prompt_sha,
        "status": "answered",
        "reason": None,
        "attempts": 1,
        "sent": sent,
        "t_first_token": sent + 0.25,
        "t_first_answer": sent + 0.25,
        "t_end": sent + 1.5,
        "completion": completion,
        "finish_reason": "stop",
        "prompt_tokens": 60,
        "completion_tokens": 12,
        "models": ["nemotron-fp8"],
    }


def test_t16_2_collect_checks_then_writes(tmp_path, monkeypatch, isolated_git):
    """T16.2 (SPEC 16, 10.1, 10.3): collect on the fixture of TESTING 16."""
    repo = tmp_path / "repo"
    eval_text = spec_block("23.3", "toml")
    files = {
        ".gitignore": "data/\n",
        "config/eval.toml": eval_text,
        "filings/__init__.py": '"""A synthetic package."""\n',
        "filings/backoff.py": '"""A synthetic module."""\n',
        "filings/config.py": '"""Another synthetic module."""\n',
        "filings/hostrun.py": '"""A third synthetic module."""\n',
        "pins/nemotron-nano-9b-v2-fp8.sha256": f"{'4' * 64}  config.json\n",
    }
    for rel, text in files.items():
        write(repo / rel, text)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Add the synthetic repository")
    head = git(repo, "rev-parse", "HEAD").strip()

    prompt_sha = sha256_bytes(PROMPT.encode("utf-8"))
    runs_dir = repo / "data" / "runs"
    prompts_path = runs_dir / "dev" / "prompts.jsonl"
    write(
        prompts_path,
        json_lines(
            [{"id": qid, "prompt_sha256": prompt_sha, "prompt": PROMPT} for qid in COMPLETIONS]
        ),
    )
    packet = {
        "setting": "dev",
        "commit": head,
        "freeze_commit": None,
        "freeze_sha256": None,
        "amendments": [],
        "prompts_sha256": sha256_bytes(prompts_path.read_bytes()),
        "n_prompts": 2,
        "files": {rel: sha256_bytes((repo / rel).read_bytes()) for rel in DEV_PACKET_FILES},
    }
    packet_path = repo / "results" / "packets" / "dev.json"
    write(packet_path, json.dumps(packet, indent=2) + "\n")

    header = code_blocks(doc_section(TESTING, "10"), "text")[0]  # T10.19, the header H
    for name in ("clocks-before.csv", "clocks-after.csv"):
        write(runs_dir / name, header + CLOCK_LINE + "\n")

    run_dir = runs_dir / "dev" / "nemotron-off"
    write(
        run_dir / "rows.jsonl",
        json_lines(
            [
                host_row(qid, prompt_sha, completion, 100.0 + 10 * i)
                for i, (qid, completion) in enumerate(COMPLETIONS.items())
            ]
        ),
    )
    write(run_dir / "gpu.csv", code_blocks(doc_section(TESTING, "16"), "text")[0])
    vllm = tomllib.loads(eval_text)["vllm"]
    meta = {
        "command": ["filings.hostrun", "--setting", "dev", "--run", "nemotron-off"],
        "freeze_commit": None,
        "head": head,
        "freeze_sha256": None,
        "amendments": [],
        "started_utc": "2026-12-15T10:00:00Z",
        "ended_utc": "2026-12-15T10:00:04Z",
        "python": "3.13.1",
        "packages": {},
        "machine": {"system": "Linux", "release": "6.8.0", "machine": "x86_64", "cpus": 4},
        "setting": "dev",
        "run": "nemotron-off",
        "run_config": {  # SPEC 23.1, run_config(cfg, "nemotron-off")
            "name": "nemotron-off",
            "engine": "vllm",
            "model": "nemotron-fp8",
            "max_tokens": 2048,
            "concurrency": 8,
            "max_attempts": 3,
            "system": "/no_think",
            "reasoning": False,
            "temperature": 0.0,
            "top_p": None,
            "seed": 0,
            "max_model_len": 32768,
            "base_url": "http://127.0.0.1:8000",
        },
        "packet_sha256": "0" * 64,
        "stop_at_utc": None,
        "stopped_at_line": False,
        "driver": "550.00",
        "vllm_version": "0.35.0",
        "vllm_pip_freeze": ["vllm==0.35.0"],
        "vllm_pip_freeze_sha256": sha256_bytes(b"vllm==0.35.0\n"),
        "server_command": vllm["serve"],
        "server_lines": ["Maximum concurrency for 32,768 tokens per request: 13.25x (synthetic)"],
    }
    write(run_dir / "meta.json", json.dumps(meta, indent=2) + "\n")
    monkeypatch.chdir(repo)
    answers = repo / "results" / "answers" / "dev"

    with pytest.raises(ValueError, match="nemotron-off"):
        collect("dev", "nemotron-off", repo, now=fake_now)
    assert not answers.exists() or not any(answers.iterdir())

    meta["packet_sha256"] = sha256_bytes(packet_path.read_bytes())
    write(run_dir / "meta.json", json.dumps(meta, indent=2) + "\n")
    collect("dev", "nemotron-off", repo, now=fake_now)

    rows = [json.loads(line) for line in (answers / "nemotron-off.jsonl").read_text().splitlines()]
    assert [row["id"] for row in rows] == list(COMPLETIONS)
    for row in rows:
        assert set(row) == ANSWER_KEYS
    first, second = rows
    assert first["final_answer"] == "1,234"
    assert first["citations"] == [1]
    assert first["bad_citations"] == 1
    assert second["declined"] is True

    written = json.loads((answers / "nemotron-off-meta.json").read_text(encoding="utf-8"))
    added = {"gpu_clocks", "gpu_samples", "wall_seconds", "collected"}
    assert {k: v for k, v in written.items() if k not in added} == meta

    samples = copy.deepcopy(written["gpu_samples"])
    assert set(samples) == {
        "n",
        "idle_lines",
        "utilization_gpu_mean",
        "power_draw_mean_w",
        "memory_used_max_mib",
        "clocks_sm_min_mhz",
        "clocks_sm_max_mhz",
        "clock_event_reasons",
    }
    assert samples.pop("utilization_gpu_mean") == pytest.approx(97.5, abs=1e-9)
    assert samples.pop("power_draw_mean_w") == pytest.approx(71.4, abs=1e-9)
    assert samples == {
        "n": 2,
        "idle_lines": 2,
        "memory_used_max_mib": 20100,
        "clocks_sm_min_mhz": 1980,
        "clocks_sm_max_mhz": 2040,
        "clock_event_reasons": ["0x0000000000000000", "0x0000000000000004"],
    }

    assert written["gpu_clocks"] == {"before": CLOCKS, "after": CLOCKS}
    for side in ("before", "after"):
        values = written["gpu_clocks"][side]
        for name in INT_CLOCKS:
            assert type(values[name]) is int, (side, name)
        for name in set(CLOCKS) - INT_CLOCKS:
            assert type(values[name]) is str, (side, name)

    # The run_meta of collect, for the development set, with no further keys (SPEC 16).
    collected = written["collected"]
    assert set(collected) == META_KEYS
    assert collected["command"] == ["filings.collect", "--setting", "dev", "--run", "nemotron-off"]
    assert collected["freeze_commit"] is None
    assert collected["freeze_sha256"] is None
    assert collected["amendments"] == []
    assert collected["head"] == git(repo, "rev-parse", "HEAD").strip()

    # The four keys that collect adds, checked last so that the checks above run on their
    # own; wall_seconds is the last t_end, 111.5, less the first sent, 100.0, as a float
    # (SPEC 12.6, 16).
    assert set(written) == set(meta) | added
    assert type(written.get("wall_seconds")) is float, written.get("wall_seconds")
    assert written["wall_seconds"] == 11.5
