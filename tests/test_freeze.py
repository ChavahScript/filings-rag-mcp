"""TESTING section 14: the freeze, its gate, the host checks and the run packet (SPEC 14).

The temporary repositories are made with the local git command under tmp_path, with no
global or system git configuration; nothing is fetched or pushed. Every file in them is
made up for the test, and the question rows are invented, in the row format of SPEC 1.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib
import json
import os
import re
import shlex
import shutil
import subprocess
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from testsupport import spec_block

from filings import freeze, grade, hostrun
from filings.freeze import FreezeError
from filings.hostrun import PacketError
from filings.questions import DocumentInfo, load_documents

DATASET_REL = "data/financebench/financebench_merged.jsonl"
FREEZE_REL = "config/freeze.json"
PINS_REL = "pins/nemotron-nano-9b-v2-fp8.sha256"
MODEL_DIR_REL = "work/models/nemotron-nano-9b-v2-fp8"  # host.model.dir under the fake home
VLLM_ENV_REL = "work/llm-envs/vllm-0.35.0"  # host.vllm.env under the fake home
PIP_FREEZE = b"vllm==0.35.0\n"

# SPEC 14: the ten files of mac_files.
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

# SPEC 14: the seven files of a run packet after the freeze.
PACKET_FILES = (
    "config/eval.toml",
    "config/freeze.json",
    "filings/__init__.py",
    "filings/backoff.py",
    "filings/config.py",
    "filings/hostrun.py",
    "pins/nemotron-nano-9b-v2-fp8.sha256",
)

# SPEC 16: the keys of rows.jsonl, of every meta, and of a GPU run's meta.
ROW_KEYS = {
    "id",
    "prompt_sha256",
    "status",
    "reason",
    "attempts",
    "sent",
    "t_first_token",
    "t_first_answer",
    "t_end",
    "completion",
    "finish_reason",
    "prompt_tokens",
    "completion_tokens",
    "models",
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
GPU_META_KEYS = {
    "setting",
    "run",
    "run_config",
    "packet_sha256",
    "stop_at_utc",
    "stopped_at_line",
    "driver",
    "vllm_version",
    "vllm_pip_freeze",
    "vllm_pip_freeze_sha256",
    "server_command",
    "server_lines",
}

# Fake Nemotron files on the fake GPU host (T14.11, T14.13).
MODEL_FILES = {
    "config.json": b'{"synthetic": "config"}\n',
    "model-00001-of-00001.safetensors": bytes(range(64)),
    "tokenizer.json": b'{"synthetic": "tokenizer"}\n',
}

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}
GIT_UNSET = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch):
    """The git commands of the code under test see no global or system configuration."""
    for name, value in GIT_ENV.items():
        monkeypatch.setenv(name, value)
    for name in GIT_UNSET:
        monkeypatch.delenv(name, raising=False)


def git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in GIT_UNSET} | GIT_ENV
    done = subprocess.run(
        ["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done.stdout


def commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def append(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)


def flip_one_byte(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[0] ^= 0x01
    path.write_bytes(bytes(data))


def change_dataset_byte(path: Path) -> None:
    """One byte of a question's text changes; the file stays valid and its ids stay."""
    data = path.read_bytes()
    assert data.count(b"test row 3?") == 1
    path.write_bytes(data.replace(b"test row 3?", b"test row 4?"))


def names(err: BaseException, rel: str) -> bool:
    """Whether the error names `rel`: as its path (or an OSError's filename), or in its text."""
    for attr in ("path", "filename"):
        found = getattr(err, attr, None)
        if found is not None:
            text = str(found).replace(os.sep, "/")
            if text == rel or text.endswith("/" + rel):
                return True
    return rel in str(err) or rel in str(getattr(err, "message", ""))


def assert_rule(err: FreezeError, rule: str, rel: str | None = None) -> None:
    assert err.rule == rule, f"rule {err.rule!r} instead of {rule!r}: {err}"
    if rel is not None:
        assert names(err, rel), f"the error does not name {rel}: path={err.path!r}, {err}"


# --- Invented question rows in the row format of SPEC 1 ---------------------------------


def question_row(n: int, doc_name: str, company: str, doc_type: str, doc_link: str) -> dict:
    return {
        "financebench_id": f"financebench_id_9990{n}",
        "company": company,
        "doc_name": doc_name,
        "question_type": "metrics-generated",
        "question_reasoning": None,
        "domain_question_num": None,
        "question": f"What is the synthetic total of test row {n}?",
        "answer": f"{n},000",
        "justification": None,
        "dataset_subset_label": "sample",
        "evidence": [
            {
                "evidence_text": f"The synthetic total is {n},000.",
                "doc_name": doc_name,
                "evidence_page_num": n,
                "evidence_text_full_page": f"The synthetic total is {n},000. Nothing else.",
            }
        ],
        "gics_sector": "Industrials",
        "doc_type": doc_type,
        "doc_period": 2022,
        "doc_link": doc_link,
    }


DATASET_ROWS = [
    question_row(1, "ACME_2022_10K", "Acme", "10k", "https://example.com/acme-2022-10k.pdf"),
    question_row(2, "ACME_2022_10K", "Acme", "10k", "https://example.com/acme-2022-10k.pdf"),
    question_row(3, "BETA_2023_10Q", "Beta", "10q", "https://example.com/beta-2023-10q.pdf"),
]


def write_dataset(path: Path, rows: list[dict]) -> list[str]:
    write(path, "".join(json.dumps(row) + "\n" for row in rows))
    return [row["financebench_id"] for row in rows]


def list_sha256(ids: list[str]) -> str:
    """SPEC 1: the ids in file order, joined with "\\n", plus a final "\\n"."""
    return sha256_bytes(("\n".join(ids) + "\n").encode("utf-8"))


# --- Files of a temporary repository -----------------------------------------------------


def eval_toml(dataset_sha: str, list_sha: str, dataset_rel: str = DATASET_REL) -> str:
    """config/eval.toml as SPEC 23.3 gives it, with [sources] pinning the invented dataset."""
    text = spec_block("23.3", "toml")
    text, n_path = re.subn(
        r'^dataset_file = "[^"\n]*"$', f'dataset_file = "{dataset_rel}"', text, flags=re.M
    )
    text, n_file = re.subn(
        r'^dataset_sha256 = "[0-9a-f]{64}"$', f'dataset_sha256 = "{dataset_sha}"', text, flags=re.M
    )
    text, n_list = re.subn(
        r'^question_list_sha256 = "[0-9a-f]{64}"$',
        f'question_list_sha256 = "{list_sha}"',
        text,
        flags=re.M,
    )
    assert (n_path, n_file, n_list) == (1, 1, 1)
    assert tomllib.loads(text)["sources"]["dataset_file"] == dataset_rel
    return text


def pins_text() -> str:
    """The pins file in the format sha256sum prints, names relative to the model folder."""
    return "".join(f"{sha256_bytes(data)}  {name}\n" for name, data in sorted(MODEL_FILES.items()))


def make_home(root: Path) -> Path:
    home = root / "home"
    for name, data in MODEL_FILES.items():
        path = home / MODEL_DIR_REL / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return home


def repo_files(dataset_sha: str, list_sha: str, dataset_rel: str = DATASET_REL) -> dict[str, str]:
    return {
        ".gitignore": "data/\n",
        "config/eval.toml": eval_toml(dataset_sha, list_sha, dataset_rel),
        "dev/questions.jsonl": '{"dev_id": "dev-01", "question": "A synthetic question?"}\n',
        "pins/bge-base-en-v1.5.sha256": f"{'1' * 64}  onnx/model.onnx\n",
        "pins/dev.sha256": f"{'2' * 64}  SYNTH_2022_10K.pdf\n",
        "pins/financebench.sha256": f"{'3' * 64}  ACME_2022_10K.pdf\n",
        PINS_REL: pins_text(),
        "prompts/answer.txt": "A synthetic answer prompt.\n",
        "prompts/grader.txt": "A synthetic grader prompt.\n",
        "pyproject.toml": '[project]\nname = "synthetic"\nversion = "0.0.0"\n',
        "uv.lock": "version = 1\n",
        "filings/x.py": "X = 1\n",
        "scripts/db.sh": "#!/bin/sh\necho synthetic\n",
        "docs/SPEC.md": "# A synthetic specification\n",
        "LOG.md": "# A synthetic log\n",
    }


def freeze_object(
    repo: Path, dataset_sha: str, list_sha: str, dataset_rel: str = DATASET_REL
) -> dict:
    """config/freeze.json with the keys and types of SPEC 14."""
    return {
        "schema": "filings-rag-mcp/freeze/1",
        "frozen_utc": "2027-01-04T15:00:00Z",
        "dataset": {
            "repo": "PatronusAI/financebench",
            "revision": "e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
            "file": dataset_rel,
            "sha256": dataset_sha,
            "question_list_sha256": list_sha,
        },
        "pdfs": {
            "repo": "patronus-ai/financebench",
            "commit": "cc39aeb4afdf33909ee1412188bf89035950c2eb",
        },
        "embedding": {
            "repo": "BAAI/bge-base-en-v1.5",
            "revision": "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a",
        },
        "mac_files": {rel: sha256_file(repo / rel) for rel in MAC_FILES},
        "host": {
            "model": {
                "repo": "nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8",
                "revision": "8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0",
                "dir": "~/work/models/nemotron-nano-9b-v2-fp8",
                "pins": PINS_REL,
            },
            "vllm": {
                "version": "0.35.0",
                "env": "~/work/llm-envs/vllm-0.35.0",
                "pip_freeze_sha256": sha256_bytes(PIP_FREEZE),
            },
        },
    }


@dataclasses.dataclass(frozen=True)
class TempRepo:
    path: Path
    dataset: Path
    freeze_commit: str | None


def build_repo(path: Path, *, frozen: bool = True, dataset_rel: str = DATASET_REL) -> TempRepo:
    """A git repository with the ten files of mac_files; with `frozen`, the freeze commit F.

    The dataset is at `dataset_rel`, which `[sources].dataset_file` of config/eval.toml names.
    """
    dataset = path / dataset_rel
    ids = write_dataset(dataset, DATASET_ROWS)
    dataset_sha, list_sha = sha256_file(dataset), list_sha256(ids)
    for rel, text in repo_files(dataset_sha, list_sha, dataset_rel).items():
        write(path / rel, text)
    git(path, "init", "-q", "-b", "main")
    commit_all(path, "Add the synthetic repository")
    if not frozen:
        return TempRepo(path, dataset, None)
    obj = freeze_object(path, dataset_sha, list_sha, dataset_rel)
    write(path / FREEZE_REL, json.dumps(obj, indent=2) + "\n")
    write(path / "docs/amendments.json", "[]\n")
    return TempRepo(path, dataset, commit_all(path, "Freeze"))


@pytest.fixture(scope="module")
def pristine(tmp_path_factory) -> TempRepo:
    return build_repo(tmp_path_factory.mktemp("frozen") / "repo")


@pytest.fixture
def frozen(pristine, tmp_path, monkeypatch) -> TempRepo:
    """A clean copy of the frozen repository, as the working directory."""
    path = tmp_path / "repo"
    shutil.copytree(pristine.path, path, symlinks=True)
    monkeypatch.chdir(path)
    return TempRepo(path, path / DATASET_REL, pristine.freeze_commit)


def amend(repo: Path, amendment_id: str, files: dict[str, str | None]) -> None:
    """Adds an amendment (SPEC 14), with its id in docs/SPEC.md and LOG.md, and commits."""
    path = repo / "docs" / "amendments.json"
    amendments = json.loads(path.read_text(encoding="utf-8"))
    amendments.append(
        {
            "id": amendment_id,
            "date": "2027-01-10",
            "sections": ["14"],
            "reason": "A synthetic amendment for the test.",
            "files": files,
        }
    )
    write(path, json.dumps(amendments, indent=2) + "\n")
    append(repo / "docs" / "SPEC.md", f"\nAmendment {amendment_id}: a synthetic change.\n")
    append(repo / "LOG.md", f"\n{amendment_id}: the synthetic amendment.\n")
    commit_all(repo, f"Add amendment {amendment_id}")


def no_sleep(seconds: float) -> None:
    """The fake sleep of TESTING's "No waiting": nothing waits."""


class UnusedClient:
    """The client given to grade's main where it must stop before it uses one."""

    def __getattr__(self, name: str):
        raise AssertionError(f"grade used its client ({name}) before it stopped")


# --- T14.1 -------------------------------------------------------------------------------


def test_t14_1_no_freeze_file_fails_rule_1(tmp_path, monkeypatch):
    """T14.1 (SPEC 14, rule 1): load_test_questions with no config/freeze.json."""
    repo = build_repo(tmp_path / "repo", frozen=False)
    monkeypatch.chdir(repo.path)
    assert not (repo.path / FREEZE_REL).exists()
    with pytest.raises(FreezeError) as info:
        freeze.load_test_questions(repo.path, repo.dataset)
    assert_rule(info.value, "1")


# --- T14.2 -------------------------------------------------------------------------------


@pytest.mark.parametrize("rel", MAC_FILES)
def test_t14_2_a_changed_mac_file_fails_rule_2(frozen, rel):
    """T14.2 (SPEC 14, rule 2): each of the ten files changed by one byte, one at a time."""
    flip_one_byte(frozen.path / rel)
    with pytest.raises(FreezeError) as info:
        freeze.gate(frozen.path)
    assert_rule(info.value, "2", rel)


def test_t14_2_a_changed_dataset_fails_before_any_question(frozen):
    """T14.2 (SPEC 14): with the gate passing, the dataset changed by one byte."""
    freeze.gate(frozen.path)
    change_dataset_byte(frozen.dataset)
    with pytest.raises(FreezeError) as info:
        freeze.load_test_questions(frozen.path, frozen.dataset)
    assert_rule(info.value, "dataset", "financebench_merged.jsonl")


# A dataset path that only [sources].dataset_file of config/eval.toml names.
ELSEWHERE_REL = "data/elsewhere/questions-under-test.jsonl"


def test_t14_2_grade_checks_the_dataset_that_eval_toml_names(tmp_path, monkeypatch):
    """T14.2 (SPEC 11.1, 14, 23.1): grade's main, with the gate passing and the dataset changed.

    The five commands that load the questions, grade among them, pass
    [sources].dataset_file of config/eval.toml as the dataset (SPEC 14, 23.1). Here it
    names a file in another folder, and nothing is at the usual path, so that a command
    reading any other path would not stop at rule "dataset" naming it. grade's main takes
    the lock, then calls the gate and loads the questions (SPEC 11.1).
    """
    repo = build_repo(tmp_path / "repo", dataset_rel=ELSEWHERE_REL)
    assert not (repo.path / DATASET_REL).exists()
    monkeypatch.chdir(repo.path)
    freeze.gate(repo.path)
    change_dataset_byte(repo.dataset)
    with pytest.raises(FreezeError) as info:
        grade.main(["--budget-usd", "70"], client=UnusedClient(), sleep=no_sleep)
    assert_rule(info.value, "dataset", ELSEWHERE_REL)


# --- T14.3 -------------------------------------------------------------------------------

# (kind, path, rule): rule 2 for a file that mac_files lists, rule 5 otherwise.
T14_3_CASES = [
    ("unstaged", "filings/x.py", "5"),
    ("staged", "filings/x.py", "5"),
    ("untracked", "filings/new_module.py", "5"),
    ("unstaged", "prompts/answer.txt", "2"),
    ("staged", "prompts/answer.txt", "2"),
    ("untracked", "prompts/new_prompt.txt", "5"),
    ("unstaged", "config/eval.toml", "2"),
    ("staged", "config/eval.toml", "2"),
    ("untracked", "config/new_settings.toml", "5"),
    ("unstaged", "scripts/db.sh", "5"),
    ("staged", "scripts/db.sh", "5"),
    ("untracked", "scripts/new_script.sh", "5"),
    ("unstaged", "uv.lock", "2"),
    ("staged", "uv.lock", "2"),
    ("unstaged", "pyproject.toml", "2"),
    ("staged", "pyproject.toml", "2"),
]


@pytest.mark.parametrize(
    ("kind", "rel", "rule"), T14_3_CASES, ids=[f"{kind}-{rel}" for kind, rel, _ in T14_3_CASES]
)
def test_t14_3_frozen_paths_must_be_clean(frozen, kind, rel, rule):
    """T14.3 (SPEC 14, rules 2 and 5): one change at a time, each on a clean copy."""
    path = frozen.path / rel
    if kind == "untracked":
        write(path, "synthetic\n")
    else:
        append(path, "# a change\n")
        if kind == "staged":
            git(frozen.path, "add", "--", rel)
    with pytest.raises(FreezeError) as info:
        freeze.gate(frozen.path)
    assert_rule(info.value, rule, rel)


# --- T14.4 -------------------------------------------------------------------------------

RUN_NAMES = {
    "nemotron-off",
    "nemotron-on",
    "nemotron-off-2",
    "haiku-1",
    "haiku-2",
    "haiku",
    "sonnet",
}


def test_t14_4_eval_toml_holds_the_values_of_spec(repo_root):
    """T14.4 (SPEC 14, 23.3): config/eval.toml has SPEC's tables, keys and values."""
    config = tomllib.loads((repo_root / "config" / "eval.toml").read_text(encoding="utf-8"))
    assert config == tomllib.loads(spec_block("23.3", "toml"))
    assert set(config["runs"]) == RUN_NAMES

    # The values TESTING names, as the other sections of SPEC state them.
    assert config["sources"] == {  # SPEC 1
        "dataset_repo": "PatronusAI/financebench",
        "dataset_revision": "e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
        "dataset_file": "data/financebench/financebench_merged.jsonl",
        "dataset_sha256": "7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b",
        "question_list_sha256": "9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693",
        "pdfs_repo": "patronus-ai/financebench",
        "pdfs_commit": "cc39aeb4afdf33909ee1412188bf89035950c2eb",
    }
    vllm = config["vllm"]
    assert vllm["env"] == "~/work/llm-envs/vllm-0.35.0"  # SPEC 1
    assert vllm["model_dir"] == "~/work/models/nemotron-nano-9b-v2-fp8"
    assert vllm["model_repo"] == "nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8"
    assert vllm["model_revision"] == "8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0"
    assert vllm["model_pins"] == "pins/nemotron-nano-9b-v2-fp8.sha256"
    assert vllm["version"] == "0.35.0"
    command = spec_block("10.1", "sh").replace("\\\n", " ")
    assert vllm["serve"] == shlex.split(command)  # SPEC 10.1
    assert vllm["served_model"] == "nemotron-fp8"
    assert vllm["max_model_len"] == 32768
    assert vllm["concurrency"] == 8
    assert config["claude"]["concurrency"] == 8

    chunk = config["chunk"]  # SPEC 4
    assert (chunk["size"], chunk["stride"], chunk["max_embed_tokens"]) == (384, 320, 510)
    assert chunk["header"] == "{company}, {form}, {doc_id}, page {page}"
    embed = config["embed"]  # SPEC 5
    assert embed["query_instruction"] == "Represent this sentence for searching relevant passages: "
    assert (embed["intra_op_threads"], embed["inter_op_threads"], embed["batch"]) == (4, 1, 32)
    search = config["search"]  # SPEC 6, 7
    assert (search["depth"], search["rrf_k"], search["passages"]) == (50, 60, 10)
    assert (search["fts_config"], search["rank_normalization"]) == ("english", 1)

    runs = config["runs"]  # SPEC 10.1, 10.2
    for name in ("nemotron-off", "nemotron-off-2"):
        run = {k: v for k, v in runs[name].items() if k != "label"}
        assert run == {
            "engine": "vllm",
            "system": "/no_think",
            "temperature": 0,
            "max_tokens": 2048,
            "seed": 0,
        }
    assert {k: v for k, v in runs["nemotron-on"].items() if k != "label"} == {
        "engine": "vllm",
        "system": "/think",
        "temperature": 0.6,
        "top_p": 0.95,
        "max_tokens": 16384,
        "seed": 0,
    }
    for name, model in (
        ("haiku-1", "claude-haiku-5-5"),
        ("haiku-2", "claude-haiku-5-5"),
        ("haiku", "claude-haiku-5-5"),
        ("sonnet", "claude-sonnet-5-5"),
    ):
        run = {k: v for k, v in runs[name].items() if k != "label"}
        assert run == {"engine": "claude", "model": model, "effort": "medium", "max_tokens": 16384}
    assert runs["nemotron-off"]["label"] == (  # SPEC 17
        "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4"
    )
    assert runs["haiku-1"]["label"] == (
        "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens"
    )
    grader = config["grader"]  # SPEC 11.1
    assert (grader["model"], grader["effort"], grader["max_tokens"]) == (
        "claude-opus-5-5",
        "high",
        4096,  # set from the development runs (SPEC 11.1)
    )

    prices = config["prices"]  # SPEC 1
    assert (prices["date"], prices["batch_factor"]) == ("2026-11-03", 0.5)
    assert prices["claude-haiku-5-5"] == {
        "input": 0.10,
        "output": 0.50,
        "cache_read": 0.01,
        "cache_write_5m": 0.125,
        "cache_write_1h": 0.20,
        "long_prompt_above": 100000,
        "long_input": 0.50,
        "long_output": 2.50,
        "long_cache_read": 0.05,
        "long_cache_write_5m": 0.625,
        "long_cache_write_1h": 1.00,
    }
    assert prices["claude-sonnet-5-5"] == {
        "input": 2.00,
        "output": 10.00,
        "cache_read": 0.10,
        "cache_write_5m": 2.50,
        "cache_write_1h": 4.00,
    }
    assert prices["claude-opus-5-5"] == {
        "input": 4.00,
        "output": 20.00,
        "cache_read": 0.20,
        "cache_write_5m": 5.00,
        "cache_write_1h": 8.00,
    }
    gpu = config["gpu"]
    assert (gpu["usd_per_hour"], gpu["price_date"]) == (0.8048, "2026-12-15")

    stats = config["stats"]  # SPEC 13
    assert stats["margin_points"] == 10
    assert stats["z"] == 1.959963984540054
    assert stats["bootstrap_b"] == 100_000
    assert config["seeds"] == {
        "grading_order": 20261215,
        "bootstrap": 20261215,
        "traces": 20261215,
        "blind_draw": 20261216,
        "blind_packet": 20261217,
    }


# --- T14.6, T14.7, T14.8 -----------------------------------------------------------------


def test_t14_6_a_frozen_file_changed_after_f_needs_an_amendment(frozen):
    """T14.6 (SPEC 14, rules 3 and 4): a commit after F that changes filings/x.py."""
    repo = frozen.path
    append(repo / "filings" / "x.py", "Y = 2\n")
    commit_all(repo, "Change filings/x.py")
    with pytest.raises(FreezeError) as info:
        freeze.gate(repo)
    assert_rule(info.value, "3", "filings/x.py")

    amend(repo, "A1", {"filings/x.py": sha256_file(repo / "filings" / "x.py")})
    freeze.gate(repo)

    log = (repo / "LOG.md").read_text(encoding="utf-8")
    write(repo / "LOG.md", log.replace("A1", "an amendment"))
    commit_all(repo, "Leave the amendment id out of the log")
    with pytest.raises(FreezeError) as info:
        freeze.gate(repo)
    assert_rule(info.value, "4")
    write(repo / "LOG.md", log)
    commit_all(repo, "Put the amendment id back in the log")
    freeze.gate(repo)

    append(repo / "filings" / "x.py", "Z = 3\n")
    commit_all(repo, "Change filings/x.py again")
    with pytest.raises(FreezeError) as info:
        freeze.gate(repo)
    assert_rule(info.value, "3", "filings/x.py")


def test_t14_6_a_committed_mac_file_passes_with_the_amendment_hash(frozen):
    """T14.6 (SPEC 14, rule 2): a commit after F that changes config/eval.toml."""
    repo = frozen.path
    append(repo / "config" / "eval.toml", "# a change\n")
    commit_all(repo, "Change config/eval.toml")
    with pytest.raises(FreezeError) as info:
        freeze.gate(repo)
    assert_rule(info.value, "2")

    amend(repo, "A1", {"config/eval.toml": sha256_file(repo / "config" / "eval.toml")})
    freeze.gate(repo)


def test_t14_7_a_second_commit_to_freeze_json_fails_rule_1(frozen):
    """T14.7 (SPEC 14, rule 1): F must be the only commit that touches config/freeze.json."""
    repo = frozen.path
    obj = json.loads((repo / FREEZE_REL).read_text(encoding="utf-8"))
    obj["frozen_utc"] = "2027-01-04T15:00:01Z"
    write(repo / FREEZE_REL, json.dumps(obj, indent=2) + "\n")
    commit_all(repo, "Change config/freeze.json")
    with pytest.raises(FreezeError) as info:
        freeze.gate(repo)
    assert_rule(info.value, "1")


def test_t14_8_commits_outside_the_frozen_paths_pass(frozen):
    """T14.8 (SPEC 14): commits after F that change only docs/, results/ or LOG.md."""
    repo = frozen.path
    write(repo / "docs" / "notes.md", "Synthetic notes.\n")
    commit_all(repo, "Add docs/notes.md")
    assert isinstance(freeze.gate(repo), freeze.GateInfo)
    write(repo / "results" / "synthetic.json", "{}\n")
    commit_all(repo, "Add a results file")
    assert isinstance(freeze.gate(repo), freeze.GateInfo)
    append(repo / "LOG.md", "\nA synthetic log entry.\n")
    commit_all(repo, "Add a log entry")
    assert isinstance(freeze.gate(repo), freeze.GateInfo)


def amendment_entry(amendment_id: str, date: str = "2027-01-10") -> dict:
    """An entry of docs/amendments.json with the five keys of SPEC 14."""
    return {
        "id": amendment_id,
        "date": date,
        "sections": ["14"],
        "reason": "A synthetic amendment for the test.",
        "files": {},
    }


def _entry_without_files() -> dict:
    entry = amendment_entry("A1")
    del entry["files"]
    return entry


# T14.8: the five amendment files, each made by one commit after F: None deletes the file.
T14_8_AMENDMENT_FILES = [
    ("deleted", None),
    ("an-object", "{}\n"),
    ("the-text-bracket", "["),
    ("an-entry-without-files", json.dumps([_entry_without_files()], indent=2) + "\n"),
    (
        "two-entries-with-id-a1",
        json.dumps([amendment_entry("A1"), amendment_entry("A1", "2027-01-11")], indent=2) + "\n",
    ),
]


@pytest.mark.parametrize(
    ("case", "text"), T14_8_AMENDMENT_FILES, ids=[case for case, _ in T14_8_AMENDMENT_FILES]
)
def test_t14_8_a_missing_or_malformed_amendments_file_fails_rule_2(frozen, case, text):
    """T14.8 (SPEC 14, Amendments): one at a time on a clean copy, a commit after F that
    deletes docs/amendments.json or makes it malformed: the gate raises with rule 2, naming
    the file. The ids of its entries are in docs/SPEC.md and LOG.md, as an amendment's are,
    so that only the file itself is wrong."""
    repo = frozen.path
    path = repo / "docs" / "amendments.json"
    if text is None:
        path.unlink()
    else:
        write(path, text)
        if "A1" in text:
            append(repo / "docs" / "SPEC.md", "\nAmendment A1: a synthetic change.\n")
            append(repo / "LOG.md", "\nA1: the synthetic amendment.\n")
    commit_all(repo, f"Change docs/amendments.json ({case})")
    with pytest.raises(FreezeError) as info:
        freeze.gate(repo)
    assert_rule(info.value, "2", "docs/amendments.json")


# --- T14.9 -------------------------------------------------------------------------------

# SPEC 14: the commands behind the gate, with the arguments of their rows in SPEC 16.
# retrieve, grade, numeric, blind packet and summary load the questions through
# load_test_questions, which calls the gate before it opens the dataset; packet,
# run_claude, collect and blind score call gate(repo) alone and read no question file.
# Either way, rule 1 stops each one before the question file is opened.
GATED_COMMANDS = [
    ("retrieve", ["--setting", "single"]),
    ("packet", ["--setting", "single"]),
    ("run_claude", ["--setting", "single", "--run", "haiku-1", "--budget-usd", "1"]),
    ("collect", ["--setting", "single", "--run", "nemotron-off"]),
    ("grade", ["--budget-usd", "70"]),
    ("numeric", []),
    ("blind", ["packet"]),
    ("blind", ["score"]),
    ("summary", []),
]
GATED_IDS = [
    f"{module}-{argv[0]}" if module == "blind" else module for module, argv in GATED_COMMANDS
]


@pytest.mark.parametrize(("module", "argv"), GATED_COMMANDS, ids=GATED_IDS)
def test_t14_9_commands_call_the_gate_before_the_question_file(tmp_path, monkeypatch, module, argv):
    """T14.9 (SPEC 14): no config/freeze.json, and a question file that cannot be opened."""
    repo = build_repo(tmp_path / "repo", frozen=False)
    main = importlib.import_module(f"filings.{module}").main
    # grade's main takes a client and a sleep (SPEC 23.1; TESTING, No waiting).
    fakes = {"client": UnusedClient(), "sleep": no_sleep} if module == "grade" else {}
    os.chmod(repo.dataset, 0)
    try:
        if os.access(repo.dataset, os.R_OK):
            pytest.skip("mode 000 does not keep this user from reading the file")
        monkeypatch.chdir(repo.path)
        with pytest.raises(FreezeError) as info:
            main(argv, **fakes)
    finally:
        os.chmod(repo.dataset, 0o644)
    assert_rule(info.value, "1")
    assert not isinstance(info.value.__context__, PermissionError)


# --- T14.10 ------------------------------------------------------------------------------

PROMPTS = [
    (
        "financebench_id_99901",
        "[P1] Acme, Form 10-K, ACME_2022_10K, page 5\nAcme shipped 1,200 widgets.\n\n"
        "Question: How many widgets did Acme ship?",
    ),
    (
        "financebench_id_99902",
        "[P1] Acme, Form 10-K, ACME_2022_10K, page 6\nThe synthetic total is 2,000.\n\n"
        "Question: What is the synthetic total?",
    ),
]
MAX_CONCURRENCY_LINE = "Maximum concurrency for 32,768 tokens per request: 13.25x (synthetic)"
GPU_HEADER = (
    "timestamp, utilization.gpu [%], memory.used [MiB], power.draw [W], "
    "clocks.current.sm [MHz], clocks_event_reasons.active"
)


def stream_lines() -> list[bytes]:
    """The complete stream of T10.12's fake server, in the forms of SPEC 10.1."""
    chunk = {
        "id": "chatcmpl-1",
        "object": "chat.completion.chunk",
        "created": 1765800000,
        "model": "nemotron-fp8",
    }
    content = chunk | {
        "choices": [
            {
                "index": 0,
                "delta": {"content": "Final answer: 1"},
                "logprobs": None,
                "finish_reason": "stop",
            }
        ]
    }
    usage = chunk | {
        "choices": [],
        "usage": {"prompt_tokens": 5000, "total_tokens": 5005, "completion_tokens": 5},
    }
    lines = []
    for event in (content, usage):
        lines += [b"data: " + json.dumps(event, separators=(",", ":")).encode() + b"\n", b"\n"]
    return [*lines, b"data: [DONE]\n", b"\n"]


class FakeServer:
    """The fake server of T10.12: every prompt counts 5,000 tokens."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def get_json(self, path: str) -> dict:
        self.calls.append(("get_json", path))
        return {"object": "list", "data": [{"id": "nemotron-fp8", "object": "model"}]}

    def post_json(self, path: str, body: dict) -> dict:
        self.calls.append(("post_json", path, body))
        return {"count": 5000, "max_model_len": 32768, "tokens": [0] * 5000, "token_strs": None}

    def open_stream(self, body: dict):
        self.calls.append(("open_stream", body))
        return iter(stream_lines())


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        self.now += 0.01
        return self.now


def host_run_cmd(args) -> bytes:
    """run_cmd of T14.10: uv pip freeze and the driver query."""
    args = [str(a) for a in args]
    if args[:3] == ["uv", "pip", "freeze"]:
        return PIP_FREEZE
    if args and args[0] == "nvidia-smi" and any("driver_version" in a for a in args):
        return b"550.00\n"
    raise AssertionError(f"unexpected command {args!r}")


def make_sampler(calls: list):
    def sampler(path):
        calls.append(("sampler", Path(path).name))
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(GPU_HEADER + "\n", encoding="utf-8")

        def stop() -> None:
            calls.append(("stop",))

        return stop

    return sampler


def test_t14_10_run_setting_checks_the_packet_first(tmp_path, monkeypatch):
    """T14.10 (SPEC 14, 16, 23.1): run_setting with wrong, then matching, packet hashes.

    The working folder is another temporary folder, so that only `repo` locates the
    packet's files and config/eval.toml.
    """
    repo = tmp_path / "repo"
    files = {
        ".gitignore": "data/\n",
        "config/eval.toml": spec_block("23.3", "toml"),
        "config/freeze.json": json.dumps({"schema": "filings-rag-mcp/freeze/1"}, indent=2) + "\n",
        "filings/__init__.py": '"""A synthetic package."""\n',
        "filings/backoff.py": '"""A synthetic module."""\n',
        "filings/config.py": '"""Another synthetic module."""\n',
        "filings/hostrun.py": '"""A third synthetic module."""\n',
        PINS_REL: pins_text(),
    }
    for rel, text in files.items():
        write(repo / rel, text)
    setting_dir = repo / "data" / "runs" / "single"
    prompts_path = setting_dir / "prompts.jsonl"
    write(
        prompts_path,
        "".join(
            json.dumps({"id": qid, "prompt_sha256": sha256_bytes(p.encode()), "prompt": p}) + "\n"
            for qid, p in PROMPTS
        ),
    )
    server_log = repo / "data" / "runs" / "server.log"
    write(server_log, "A synthetic start-up line.\n" + MAX_CONCURRENCY_LINE + "\n")
    git(repo, "init", "-q", "-b", "main")
    head = commit_all(repo, "Add the synthetic repository")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    good = {
        "setting": "single",
        "commit": head,
        "freeze_commit": head,
        "freeze_sha256": sha256_file(repo / "config" / "freeze.json"),
        "amendments": [],
        "prompts_sha256": sha256_file(prompts_path),
        "n_prompts": len(PROMPTS),
        "files": {rel: sha256_file(repo / rel) for rel in PACKET_FILES},
    }
    packet = setting_dir / "packet.json"
    out_dir = setting_dir / "nemotron-off"

    def run(server: FakeServer, calls: list) -> dict:
        return hostrun.run_setting(
            packet,
            repo,
            "nemotron-off",
            out_dir,
            get_json=server.get_json,
            post_json=server.post_json,
            open_stream=server.open_stream,
            run_cmd=host_run_cmd,
            sampler=make_sampler(calls),
            server_log=server_log,
            clock=Clock(),
            now=lambda: datetime(2027, 1, 5, 10, 0, 0, tzinfo=UTC),
            sleep=lambda seconds: calls.append(("sleep", seconds)),
            rand=lambda: 0.5,
        )

    wrong_files = dict(good["files"], **{"config/eval.toml": "0" * 64})
    for bad, named in (
        (dict(good, prompts_sha256="0" * 64), "prompts.jsonl"),
        (dict(good, files=wrong_files), "config/eval.toml"),
    ):
        write(packet, json.dumps(bad, indent=2) + "\n")
        server = FakeServer()
        with pytest.raises(PacketError) as info:
            run(server, [])
        assert server.calls == [], "a request was made before the packet was checked"
        assert named in str(info.value)

    write(packet, json.dumps(good, indent=2) + "\n")
    server = FakeServer()
    returned = run(server, [])

    rows = [json.loads(line) for line in (out_dir / "rows.jsonl").read_text().splitlines()]
    assert [row["id"] for row in rows] == [qid for qid, _ in PROMPTS]
    for row in rows:
        assert set(row) == ROW_KEYS
    meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    assert set(meta) == META_KEYS | GPU_META_KEYS  # SPEC 16: "A GPU run's meta.json adds:"
    assert meta["packet_sha256"] == sha256_file(packet)
    assert meta["head"] == head
    assert meta["vllm_version"] == "0.35.0"
    assert meta["driver"] == "550.00"
    # SPEC 16: the lines without their line ends.
    assert meta["vllm_pip_freeze"] == ["vllm==0.35.0"]
    assert meta["server_lines"] == [MAX_CONCURRENCY_LINE]
    assert json.loads(json.dumps(returned)) == meta


@dataclasses.dataclass(frozen=True)
class GpuRepo:
    """The temporary repository of T14.10, with a packet whose hashes match its files."""

    repo: Path
    packet: Path
    out_dir: Path
    server_log: Path


def gpu_repo(tmp_path: Path, monkeypatch) -> GpuRepo:
    """The repository and packet of T14.10, with matching hashes. The working folder is
    another temporary folder, so that only `repo` locates the packet's files and
    config/eval.toml."""
    repo = tmp_path / "repo"
    files = {
        ".gitignore": "data/\n",
        "config/eval.toml": spec_block("23.3", "toml"),
        "config/freeze.json": json.dumps({"schema": "filings-rag-mcp/freeze/1"}, indent=2) + "\n",
        "filings/__init__.py": '"""A synthetic package."""\n',
        "filings/backoff.py": '"""A synthetic module."""\n',
        "filings/config.py": '"""Another synthetic module."""\n',
        "filings/hostrun.py": '"""A third synthetic module."""\n',
        PINS_REL: pins_text(),
    }
    for rel, text in files.items():
        write(repo / rel, text)
    setting_dir = repo / "data" / "runs" / "single"
    prompts_path = setting_dir / "prompts.jsonl"
    write(
        prompts_path,
        "".join(
            json.dumps({"id": qid, "prompt_sha256": sha256_bytes(p.encode()), "prompt": p}) + "\n"
            for qid, p in PROMPTS
        ),
    )
    server_log = repo / "data" / "runs" / "server.log"
    write(server_log, "A synthetic start-up line.\n" + MAX_CONCURRENCY_LINE + "\n")
    git(repo, "init", "-q", "-b", "main")
    head = commit_all(repo, "Add the synthetic repository")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    packet = setting_dir / "packet.json"
    good = {
        "setting": "single",
        "commit": head,
        "freeze_commit": head,
        "freeze_sha256": sha256_file(repo / "config" / "freeze.json"),
        "amendments": [],
        "prompts_sha256": sha256_file(prompts_path),
        "n_prompts": len(PROMPTS),
        "files": {rel: sha256_file(repo / rel) for rel in PACKET_FILES},
    }
    write(packet, json.dumps(good, indent=2) + "\n")
    return GpuRepo(repo, packet, setting_dir / "nemotron-off", server_log)


def run_gpu_repo(gpu: GpuRepo, *, clock, stop_at: float | None = None) -> dict:
    """run_setting on the fakes of T14.10, with now fixed at 2027-01-05T10:00:00Z; the
    meta that it writes."""
    server = FakeServer()
    hostrun.run_setting(
        gpu.packet,
        gpu.repo,
        "nemotron-off",
        gpu.out_dir,
        get_json=server.get_json,
        post_json=server.post_json,
        open_stream=server.open_stream,
        run_cmd=host_run_cmd,
        sampler=make_sampler([]),
        server_log=gpu.server_log,
        clock=clock,
        now=lambda: datetime(2027, 1, 5, 10, 0, 0, tzinfo=UTC),
        sleep=no_sleep,
        rand=lambda: 0.5,
        stop_at=stop_at,
    )
    return json.loads((gpu.out_dir / "meta.json").read_text(encoding="utf-8"))


def test_t14_10_the_meta_without_a_stop_line(tmp_path, monkeypatch):
    """T14.10 (SPEC 16): with matching hashes and no stop line, meta.json has stop_at_utc
    null and the command of the run, without --stop-at."""
    gpu = gpu_repo(tmp_path, monkeypatch)
    meta = run_gpu_repo(gpu, clock=Clock())
    setting = json.loads(gpu.packet.read_bytes())["setting"]
    assert meta["stop_at_utc"] is None
    assert meta["command"] == ["filings.hostrun", "--setting", setting, "--run", "nemotron-off"]


@pytest.mark.parametrize(
    ("stop_at", "stop_at_utc"),
    [(4600.4, "2027-01-05T11:00:00Z"), (4600.6, "2027-01-05T11:00:01Z")],
)
def test_t14_10_the_stop_line_rebuilt_from_the_clocks(tmp_path, monkeypatch, stop_at, stop_at_utc):
    """T14.10 (SPEC 16): a clock that always returns 1000.0 and now at 2027-01-05T10:00:00Z.
    stop_at_utc is now() + (stop_at - clock()), 3,600.4 s or 3,600.6 s, rounded to the
    nearest second, and the command ends with --stop-at and that time."""
    gpu = gpu_repo(tmp_path, monkeypatch)
    meta = run_gpu_repo(gpu, clock=lambda: 1000.0, stop_at=stop_at)
    setting = json.loads(gpu.packet.read_bytes())["setting"]
    assert meta["stop_at_utc"] == stop_at_utc
    assert meta["command"] == [
        "filings.hostrun",
        "--setting",
        setting,
        "--run",
        "nemotron-off",
        "--stop-at",
        stop_at_utc,
    ]


# T14.10's server log of four lines: two start-up lines on the KV cache, the line that ends
# the start-up, then a periodic line of the running server (SPEC 16).
FOUR_LINE_LOG = (
    "(EngineCore pid=1) INFO Available KV cache memory: 8.95 GiB",
    "(EngineCore pid=1) INFO GPU KV cache size: 442,368 tokens, Maximum concurrency for 32,768 "
    "tokens per request: 13.50x",
    "INFO:     Application startup complete.",
    "(APIServer pid=2) INFO Engine 000: Running: 8 reqs, Waiting: 0 reqs, "
    "GPU KV cache usage: 21.3%",
)


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (FOUR_LINE_LOG, FOUR_LINE_LOG[:2]),
        (FOUR_LINE_LOG[:2] + FOUR_LINE_LOG[3:], FOUR_LINE_LOG[:2] + FOUR_LINE_LOG[3:]),
    ],
    ids=["four-lines", "without-the-third"],
)
def test_t14_10_server_lines_are_the_start_up_lines(tmp_path, monkeypatch, lines, expected):
    """T14.10 (SPEC 16): of the lines before the first with `Application startup complete.`,
    or of all of them if none has it, those with `KV cache` or `Maximum concurrency`, each
    without its line end. The periodic line of `GPU KV cache usage` comes after the start-up
    and is left out; without the third line it is kept, in order."""
    gpu = gpu_repo(tmp_path, monkeypatch)
    write(gpu.server_log, "".join(line + "\n" for line in lines))
    meta = run_gpu_repo(gpu, clock=Clock())
    assert meta["server_lines"] == list(expected)


def test_t14_10_verify_packet_returns_the_packet_and_its_sha256(tmp_path, monkeypatch):
    """T14.10 (SPEC 23.1): verify_packet with matching hashes returns the packet, parsed, and
    the SHA-256 of its bytes."""
    gpu = gpu_repo(tmp_path, monkeypatch)
    data = gpu.packet.read_bytes()
    assert hostrun.verify_packet(gpu.packet, gpu.repo) == {
        "packet": json.loads(data),
        "sha256": sha256_bytes(data),
    }


# --- T14.11 ------------------------------------------------------------------------------


def host_repo(root: Path) -> Path:
    """A repository on the fake host: the pins file and a freeze.json that pins it."""
    repo = root / "repo"
    write(repo / PINS_REL, pins_text())
    obj = {
        "schema": "filings-rag-mcp/freeze/1",
        "frozen_utc": "2027-01-04T15:00:00Z",
        "dataset": {
            "repo": "PatronusAI/financebench",
            "revision": "e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
            "file": DATASET_REL,
            "sha256": "1" * 64,
            "question_list_sha256": "2" * 64,
        },
        "pdfs": {
            "repo": "patronus-ai/financebench",
            "commit": "cc39aeb4afdf33909ee1412188bf89035950c2eb",
        },
        "embedding": {
            "repo": "BAAI/bge-base-en-v1.5",
            "revision": "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a",
        },
        "mac_files": {rel: "3" * 64 for rel in MAC_FILES}
        | {PINS_REL: sha256_file(repo / PINS_REL)},
        "host": {
            "model": {
                "repo": "nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8",
                "revision": "8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0",
                "dir": "~/work/models/nemotron-nano-9b-v2-fp8",
                "pins": PINS_REL,
            },
            "vllm": {
                "version": "0.35.0",
                "env": "~/work/llm-envs/vllm-0.35.0",
                "pip_freeze_sha256": sha256_bytes(PIP_FREEZE),
            },
        },
    }
    write(repo / FREEZE_REL, json.dumps(obj, indent=2) + "\n")
    return repo


class RecordingRunCmd:
    def __init__(self, output: bytes = PIP_FREEZE) -> None:
        self.output = output
        self.calls: list[list[str]] = []

    def __call__(self, args) -> bytes:
        self.calls.append([str(a) for a in args])
        return self.output


def test_t14_11_verify_host(tmp_path, monkeypatch):
    """T14.11 (SPEC 14, host checks 1 to 3; SPEC 23.1 verify_host)."""
    home = make_home(tmp_path)
    repo = host_repo(tmp_path)
    monkeypatch.chdir(repo)
    freeze_path = repo / FREEZE_REL

    run_cmd = RecordingRunCmd()
    assert hostrun.verify_host(freeze_path, repo, home=home, run_cmd=run_cmd) is None
    python = str(home / VLLM_ENV_REL / "bin" / "python")
    assert run_cmd.calls == [["uv", "pip", "freeze", "--python", python]]

    model_file = home / MODEL_DIR_REL / "model-00001-of-00001.safetensors"
    original = model_file.read_bytes()
    flip_one_byte(model_file)
    with pytest.raises(PacketError) as info:
        hostrun.verify_host(freeze_path, repo, home=home, run_cmd=RecordingRunCmd())
    assert "model-00001-of-00001.safetensors" in str(info.value)
    model_file.write_bytes(original)

    pins = repo / PINS_REL
    original = pins.read_bytes()
    flip_one_byte(pins)
    with pytest.raises(PacketError) as info:
        hostrun.verify_host(freeze_path, repo, home=home, run_cmd=RecordingRunCmd())
    assert "nemotron-nano-9b-v2-fp8.sha256" in str(info.value)
    pins.write_bytes(original)

    with pytest.raises(PacketError) as info:
        hostrun.verify_host(
            freeze_path, repo, home=home, run_cmd=RecordingRunCmd(b"vllm==0.35.1\n")
        )
    assert "llm-envs/vllm-0.35.0" in str(info.value)


# --- T14.12 ------------------------------------------------------------------------------


def test_t14_12_load_documents(tmp_path):
    """T14.12 (SPEC 1, 14, 23.1): one entry per document, sorted, from four fields only."""
    b_link = "https://example.com/b-doc.pdf"
    a_link = "https://example.com/a-doc.pdf"
    rows = [
        question_row(1, "B_DOC", "Bee Corp", "10k", b_link),
        question_row(2, "A_DOC", "Ay Corp", "10q", a_link),
        question_row(3, "B_DOC", "Bee Corp", "10k", b_link),
    ]
    path = tmp_path / "financebench_merged.jsonl"
    write_dataset(path, rows)
    assert [f.name for f in dataclasses.fields(DocumentInfo)] == [
        "doc_name",
        "company",
        "doc_type",
        "doc_link",
    ]
    assert load_documents(path) == [
        DocumentInfo(doc_name="A_DOC", company="Ay Corp", doc_type="10q", doc_link=a_link),
        DocumentInfo(doc_name="B_DOC", company="Bee Corp", doc_type="10k", doc_link=b_link),
    ]

    rows[2] = question_row(3, "B_DOC", "Bee Corp", "10k", "https://example.com/b-doc-2.pdf")
    write_dataset(path, rows)
    with pytest.raises(ValueError, match="B_DOC"):
        load_documents(path)


# --- T14.13 ------------------------------------------------------------------------------

FREEZE_KEYS = ["schema", "frozen_utc", "dataset", "pdfs", "embedding", "mac_files", "host"]


def record_of_t14_13(repo: Path, home: Path) -> dict:
    """The host record of record_host on the fakes of T14.11."""
    return hostrun.record_host(
        repo,
        home=home,
        run_cmd=RecordingRunCmd(),
        now=lambda: datetime(2026, 12, 20, 9, 0, 0, tzinfo=UTC),
    )


def test_t14_13_build_freeze(tmp_path, monkeypatch):
    """T14.13 (SPEC 14, Writing it): build_freeze on the host record of record_host."""
    home = make_home(tmp_path)
    built = build_repo(tmp_path / "repo", frozen=False)
    repo, dataset = built.path, built.dataset
    monkeypatch.chdir(repo)
    record = record_of_t14_13(repo, home)

    obj = freeze.build_freeze(repo, dataset, record, "2027-01-04T15:00:00Z")
    assert list(obj) == FREEZE_KEYS
    assert obj["schema"] == "filings-rag-mcp/freeze/1"
    assert obj["frozen_utc"] == "2027-01-04T15:00:00Z"
    assert list(obj["dataset"]) == ["repo", "revision", "file", "sha256", "question_list_sha256"]
    assert obj["dataset"] == {
        "repo": "PatronusAI/financebench",
        "revision": "e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
        "file": DATASET_REL,
        "sha256": sha256_file(dataset),
        "question_list_sha256": list_sha256([r["financebench_id"] for r in DATASET_ROWS]),
    }
    assert list(obj["pdfs"]) == ["repo", "commit"]
    assert obj["pdfs"] == {
        "repo": "patronus-ai/financebench",
        "commit": "cc39aeb4afdf33909ee1412188bf89035950c2eb",
    }
    assert list(obj["embedding"]) == ["repo", "revision"]
    assert obj["embedding"] == {
        "repo": "BAAI/bge-base-en-v1.5",
        "revision": "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a",
    }
    assert obj["mac_files"] == {rel: sha256_file(repo / rel) for rel in MAC_FILES}
    assert list(obj["host"]) == ["model", "vllm"]
    assert list(obj["host"]["model"]) == ["repo", "revision", "dir", "pins"]
    assert obj["host"]["model"] == {
        "repo": "nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8",
        "revision": "8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0",
        "dir": "~/work/models/nemotron-nano-9b-v2-fp8",
        "pins": PINS_REL,
    }
    assert list(obj["host"]["vllm"]) == ["version", "env", "pip_freeze_sha256"]
    assert obj["host"]["vllm"]["version"] == "0.35.0"
    assert obj["host"]["vllm"]["env"] == "~/work/llm-envs/vllm-0.35.0"
    assert obj["host"]["vllm"]["pip_freeze_sha256"] == record["pip_freeze_sha256"]
    assert record["pip_freeze_sha256"] == sha256_bytes(PIP_FREEZE)
    for key in ("schema", "frozen_utc"):
        assert isinstance(obj[key], str)
    for key in ("dataset", "pdfs", "embedding", "mac_files", "host"):
        assert isinstance(obj[key], dict)
    for table in (obj["dataset"], obj["pdfs"], obj["embedding"], obj["mac_files"]):
        assert all(isinstance(value, str) for value in table.values())
    for table in obj["host"].values():
        assert all(isinstance(value, str) for value in table.values())

    with pytest.raises(FreezeError) as info:
        freeze.build_freeze(
            repo, dataset, dict(record, pins_sha256="0" * 64), "2027-01-04T15:00:00Z"
        )
    assert names(info.value, PINS_REL)

    change_dataset_byte(dataset)
    with pytest.raises(FreezeError) as info:
        freeze.build_freeze(repo, dataset, record, "2027-01-04T15:00:00Z")
    assert names(info.value, "financebench_merged.jsonl")


# T14.13: each error of build_freeze. Each case changes the repository, the dataset or the
# record of T14.13, and returns the record to pass.


def _pins_sha256_differs(repo: Path, dataset: Path, record: dict) -> dict:
    return dict(record, pins_sha256="0" * 64)


def _vllm_version_differs(repo: Path, dataset: Path, record: dict) -> dict:
    return dict(record, vllm_version="0.35.1")


def _answer_prompt_missing(repo: Path, dataset: Path, record: dict) -> dict:
    (repo / "prompts" / "answer.txt").unlink()
    return record


def _dataset_missing(repo: Path, dataset: Path, record: dict) -> dict:
    dataset.unlink()
    return record


def _dataset_byte_changed(repo: Path, dataset: Path, record: dict) -> dict:
    change_dataset_byte(dataset)
    return record


def _question_list_differs(repo: Path, dataset: Path, record: dict) -> dict:
    path = repo / "config" / "eval.toml"
    text, count = re.subn(
        r'^question_list_sha256 = "[0-9a-f]{64}"$',
        f'question_list_sha256 = "{"0" * 64}"',
        path.read_text(encoding="utf-8"),
        flags=re.M,
    )
    assert count == 1
    write(path, text)
    assert tomllib.loads(text)["sources"]["question_list_sha256"] == "0" * 64
    return record


T14_13_ERRORS = [
    ("pins-sha256", _pins_sha256_differs, "2", PINS_REL),
    ("vllm-version", _vllm_version_differs, "2", "config/eval.toml"),
    ("answer-txt-missing", _answer_prompt_missing, "2", "prompts/answer.txt"),
    ("dataset-missing", _dataset_missing, "dataset", DATASET_REL),
    ("dataset-byte", _dataset_byte_changed, "dataset", DATASET_REL),
    ("question-list", _question_list_differs, "dataset", DATASET_REL),
]


@pytest.mark.parametrize(
    ("change", "rule", "rel"),
    [case[1:] for case in T14_13_ERRORS],
    ids=[case[0] for case in T14_13_ERRORS],
)
def test_t14_13_build_freeze_errors_and_their_rules(tmp_path, monkeypatch, change, rule, rel):
    """T14.13 (SPEC 14, Writing it): build_freeze raises FreezeError naming the file, with
    rule "2" for the pins file, config/eval.toml and a missing file of mac_files, and rule
    "dataset" for the dataset: missing, one byte changed, or a question list that differs
    from [sources]."""
    home = make_home(tmp_path)
    built = build_repo(tmp_path / "repo", frozen=False)
    repo, dataset = built.path, built.dataset
    monkeypatch.chdir(repo)
    record = change(repo, dataset, record_of_t14_13(repo, home))
    with pytest.raises(FreezeError) as info:
        freeze.build_freeze(repo, dataset, record, "2027-01-04T15:00:00Z")
    assert_rule(info.value, rule, rel)


# --- T14.14 ------------------------------------------------------------------------------

HOST_RECORD_REL = "data/host/host-record.json"  # SPEC 14, The host record


def test_t14_14_write_keeps_an_existing_freeze_file(tmp_path, monkeypatch):
    """T14.14 (SPEC 23.1): --write while config/freeze.json exists writes nothing."""
    home = make_home(tmp_path)
    built = build_repo(tmp_path / "repo", frozen=False)
    repo = built.path
    monkeypatch.chdir(repo)
    record = record_of_t14_13(repo, home)
    write(repo / HOST_RECORD_REL, json.dumps(record, indent=2) + "\n")
    ids = [row["financebench_id"] for row in DATASET_ROWS]
    existing = freeze_object(repo, sha256_file(built.dataset), list_sha256(ids))
    write(repo / FREEZE_REL, json.dumps(existing, indent=2) + "\n")
    before = (repo / FREEZE_REL).read_bytes()

    with pytest.raises(FileExistsError) as info:
        freeze.main(["--write", "--host-record", HOST_RECORD_REL])
    assert names(info.value, FREEZE_REL), f"the error does not name {FREEZE_REL}: {info.value!r}"
    assert (repo / FREEZE_REL).read_bytes() == before
