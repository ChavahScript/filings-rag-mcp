"""The freeze and its gate (SPEC 14, 23.1).

Every command that reads a FinanceBench question or reference answer passes the gate first:
`load_test_questions` calls `gate` before it opens the dataset. The gate stays shut until the
freeze commit F adds `config/freeze.json`; after F, a change to a frozen path needs an
amendment (SPEC 14).
"""

from __future__ import annotations

import argparse
import errno
import json
import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from filings.backoff import utc_now, utc_text
from filings.config import load_eval
from filings.files import sha256_bytes, sha256_file
from filings.questions import Question, load_questions

log = logging.getLogger(__name__)

FROZEN_PATHS = ("filings/", "prompts/", "config/", "scripts/", "uv.lock", "pyproject.toml")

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

SCHEMA = "filings-rag-mcp/freeze/1"
FREEZE_REL = "config/freeze.json"
AMENDMENTS_REL = "docs/amendments.json"
EVAL_REL = "config/eval.toml"
SPEC_REL = "docs/SPEC.md"
LOG_REL = "LOG.md"

# SPEC 14: the keys of config/freeze.json, in its order, and of its objects.
FREEZE_KEYS = ("schema", "frozen_utc", "dataset", "pdfs", "embedding", "mac_files", "host")
_OBJECT_KEYS = {
    "dataset": ("repo", "revision", "file", "sha256", "question_list_sha256"),
    "pdfs": ("repo", "commit"),
    "embedding": ("repo", "revision"),
}
_HOST_KEYS = {
    "model": ("repo", "revision", "dir", "pins"),
    "vllm": ("version", "env", "pip_freeze_sha256"),
}
# SPEC 14, the host record that `hostrun --record-host` writes.
RECORD_KEYS = ("recorded_utc", "pins_sha256", "vllm_version", "pip_freeze_sha256")
# SPEC 14, an entry of docs/amendments.json.
AMENDMENT_KEYS = ("id", "date", "sections", "reason", "files")

_SHA256 = re.compile(r"[0-9a-f]{64}")
_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

_HOW_TO_AMEND = (
    "put the file back as it was at the freeze, or make the change an amendment: its text in "
    "docs/SPEC.md, its entry in docs/amendments.json and a LOG entry (SPEC 14)"
)


class FreezeError(RuntimeError):
    """A rule of the gate failed (SPEC 14): `rule`, `path` and `message`."""

    def __init__(self, rule: str, path: str | None, message: str) -> None:
        super().__init__(message)
        self.rule = rule
        self.path = path
        self.message = message


def question_list_sha256(ids: list[str]) -> str:
    """The ids in file order, joined with "\\n", plus a final "\\n" (SPEC 1)."""
    return sha256_bytes(("\n".join(ids) + "\n").encode("utf-8"))


@dataclass(frozen=True)
class GateInfo:
    freeze_commit: str | None
    head: str
    freeze_sha256: str | None
    amendments: tuple[str, ...]


# --- git -------------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)


def _stdout(done: subprocess.CompletedProcess[bytes]) -> str:
    return done.stdout.decode("utf-8", "surrogateescape")


def _stderr(done: subprocess.CompletedProcess[bytes]) -> str:
    return done.stderr.decode("utf-8", "replace").strip()


def _head(repo: Path) -> str | None:
    done = _git(repo, "rev-parse", "--verify", "HEAD")
    return _stdout(done).strip() if done.returncode == 0 else None


def _shown(repo: Path, path: Path) -> str:
    """A path as messages show it: from the repository root when it lies inside it."""
    try:
        return Path(path).resolve().relative_to(Path(repo).resolve()).as_posix()
    except ValueError:
        return str(path)


# --- Rule 1: config/freeze.json and the freeze commit F ----------------------------------


def _structure_problem(content: object) -> str | None:
    """What is wrong with the keys and types of config/freeze.json, or None (SPEC 14)."""
    if not isinstance(content, dict):
        return "it is not a JSON object"
    if set(content) != set(FREEZE_KEYS):
        return f"its keys are {sorted(content)}, not {list(FREEZE_KEYS)}"
    if content["schema"] != SCHEMA:
        return f"schema is {content['schema']!r}, not {SCHEMA!r}"
    if not isinstance(content["frozen_utc"], str) or not _UTC.fullmatch(content["frozen_utc"]):
        return "frozen_utc is not a UTC time of the form YYYY-MM-DDTHH:MM:SSZ"
    for name, keys in _OBJECT_KEYS.items():
        problem = _object_problem(name, content[name], keys)
        if problem:
            return problem
    for name in ("sha256", "question_list_sha256"):
        if not _SHA256.fullmatch(content["dataset"][name]):
            return f"dataset.{name} is not 64 lowercase hex characters"
    mac_files = content["mac_files"]
    if not isinstance(mac_files, dict) or set(mac_files) != set(MAC_FILES):
        return f"mac_files does not list exactly the ten files {list(MAC_FILES)}"
    for rel, sha in mac_files.items():
        if not isinstance(sha, str) or not _SHA256.fullmatch(sha):
            return f"mac_files[{rel!r}] is not 64 lowercase hex characters"
    host = content["host"]
    if not isinstance(host, dict) or set(host) != set(_HOST_KEYS):
        return f"host does not have exactly the keys {list(_HOST_KEYS)}"
    for name, keys in _HOST_KEYS.items():
        problem = _object_problem(f"host.{name}", host[name], keys)
        if problem:
            return problem
    if not _SHA256.fullmatch(host["vllm"]["pip_freeze_sha256"]):
        return "host.vllm.pip_freeze_sha256 is not 64 lowercase hex characters"
    return None


def _object_problem(name: str, value: object, keys: tuple[str, ...]) -> str | None:
    if not isinstance(value, dict) or set(value) != set(keys):
        return f"{name} does not have exactly the keys {list(keys)}"
    for key in keys:
        if not isinstance(value[key], str):
            return f"{name}.{key} is not a string"
    return None


def _rule_1(repo: Path, freeze_path: Path) -> tuple[dict, str]:
    """freeze.json exists and has the keys and types of SPEC 14; F, the only commit that
    touches it, is an ancestor of HEAD. Returns the content and F."""
    if not freeze_path.is_file():
        raise FreezeError(
            "1",
            FREEZE_REL,
            f"{FREEZE_REL} does not exist: no FinanceBench question is read before the freeze "
            "commit, which `python -m filings.freeze --write` prepares (SPEC 14, PLAN M6)",
        )
    try:
        content = json.loads(freeze_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FreezeError("1", FREEZE_REL, f"{FREEZE_REL} is not JSON: {exc}") from exc
    problem = _structure_problem(content)
    if problem is not None:
        raise FreezeError(
            "1",
            FREEZE_REL,
            f"{FREEZE_REL}: {problem}; it is written once, by "
            "`python -m filings.freeze --write`, and never changed (SPEC 14)",
        )
    done = _git(repo, "log", "--format=%H", "--", FREEZE_REL)
    if done.returncode != 0:
        raise FreezeError(
            "1", FREEZE_REL, f"`git log -- {FREEZE_REL}` failed in {repo}: {_stderr(done)}"
        )
    commits = _stdout(done).split()
    if not commits:
        raise FreezeError(
            "1",
            FREEZE_REL,
            f"{FREEZE_REL} is not committed: the freeze commit F adds it together with "
            f"{AMENDMENTS_REL} (SPEC 14)",
        )
    if len(commits) > 1:
        raise FreezeError(
            "1",
            FREEZE_REL,
            f"{FREEZE_REL} was changed after the freeze commit {commits[-1]}: "
            f"{len(commits) - 1} later commit(s) touch it, and the file is never changed "
            "after F (SPEC 14); put it back as F has it",
        )
    freeze_commit = commits[0]
    done = _git(repo, "merge-base", "--is-ancestor", freeze_commit, "HEAD")
    if done.returncode != 0:
        raise FreezeError(
            "1",
            FREEZE_REL,
            f"the freeze commit {freeze_commit} is not an ancestor of HEAD (SPEC 14)",
        )
    return content, freeze_commit


# --- The amendments ----------------------------------------------------------------------


def _load_amendments(repo: Path) -> list[dict]:
    """docs/amendments.json: a list of entries in the format of SPEC 14, oldest first. It
    is first needed by rule 2, which fails when the file is missing or malformed."""
    path = repo / AMENDMENTS_REL
    if not path.is_file():
        raise FreezeError(
            "2",
            AMENDMENTS_REL,
            f"{AMENDMENTS_REL} does not exist: the freeze commit adds it, as an empty list, "
            "and each amendment adds its entry (SPEC 14)",
        )
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FreezeError("2", AMENDMENTS_REL, f"{AMENDMENTS_REL} is not JSON: {exc}") from exc
    if not isinstance(entries, list):
        raise FreezeError("2", AMENDMENTS_REL, f"{AMENDMENTS_REL} is not a JSON list (SPEC 14)")
    seen: set[str] = set()
    for number, entry in enumerate(entries, start=1):
        problem = _amendment_problem(entry, seen)
        if problem is not None:
            raise FreezeError(
                "2", AMENDMENTS_REL, f"{AMENDMENTS_REL}, entry {number}: {problem} (SPEC 14)"
            )
        seen.add(entry["id"])
    return entries


def _amendment_problem(entry: object, seen: set[str]) -> str | None:
    if not isinstance(entry, dict) or set(entry) != set(AMENDMENT_KEYS):
        return f"it does not have exactly the keys {list(AMENDMENT_KEYS)}"
    if not isinstance(entry["id"], str) or not entry["id"].strip():
        return "its id is not a non-empty string"
    if entry["id"] in seen:
        return f"the id {entry['id']} is used twice"
    if not isinstance(entry["date"], str) or not isinstance(entry["reason"], str):
        return "its date or reason is not a string"
    sections = entry["sections"]
    if not isinstance(sections, list) or not all(isinstance(s, str) for s in sections):
        return "its sections are not a list of strings"
    files = entry["files"]
    if not isinstance(files, dict):
        return "its files are not an object"
    for rel, sha in files.items():
        if sha is not None and not (isinstance(sha, str) and _SHA256.fullmatch(sha)):
            return f"the SHA-256 of {rel} is neither null nor 64 lowercase hex characters"
    return None


def _latest_listing(amendments: list[dict]) -> dict[str, tuple[str, str | None]]:
    """Each path that an amendment lists → (the id, the SHA-256) of the latest that lists it."""
    latest: dict[str, tuple[str, str | None]] = {}
    for entry in amendments:
        for rel, sha in entry["files"].items():
            latest[rel] = (entry["id"], sha)
    return latest


# --- Rules 2 to 5 ------------------------------------------------------------------------


def _rule_2(repo: Path, content: dict, amendments: list[dict]) -> None:
    """Each file of mac_files hashes in the working tree as mac_files says, or as the latest
    amendment that lists it says (null: the file must not exist)."""
    latest = _latest_listing(amendments)
    for rel in MAC_FILES:
        if rel in latest:
            source, want = f"amendment {latest[rel][0]}", latest[rel][1]
        else:
            source, want = "mac_files of config/freeze.json", content["mac_files"][rel]
        path = repo / rel
        if want is None:
            if path.exists():
                raise FreezeError(
                    "2", rel, f"{rel} exists, but {source} says it must not; {_HOW_TO_AMEND}"
                )
            continue
        if not path.is_file():
            raise FreezeError("2", rel, f"{rel} is missing; {source} pins it; {_HOW_TO_AMEND}")
        got = sha256_file(path)
        if got != want:
            raise FreezeError(
                "2", rel, f"{rel} has SHA-256 {got}, not {want} as {source} says; {_HOW_TO_AMEND}"
            )


def _rule_3(repo: Path, freeze_commit: str, amendments: list[dict]) -> None:
    """Every frozen path changed between F and HEAD is listed in an amendment, with the
    SHA-256 the file has now (null for a deleted file)."""
    done = _git(
        repo,
        "diff",
        "--name-only",
        "--no-renames",
        "-z",
        freeze_commit,
        "HEAD",
        "--",
        *FROZEN_PATHS,
    )
    if done.returncode != 0:
        raise FreezeError("3", None, f"`git diff {freeze_commit} HEAD` failed: {_stderr(done)}")
    latest = _latest_listing(amendments)
    for rel in (path for path in _stdout(done).split("\0") if path):
        if rel not in latest:
            raise FreezeError(
                "3",
                rel,
                f"{rel} changed after the freeze commit {freeze_commit} and no amendment lists "
                f"it; {_HOW_TO_AMEND}",
            )
        amendment, want = latest[rel]
        path = repo / rel
        if want is None:
            if path.exists():
                raise FreezeError(
                    "3", rel, f"{rel} exists, but amendment {amendment} lists it as deleted"
                )
            continue
        got = sha256_file(path) if path.is_file() else None
        if got != want:
            raise FreezeError(
                "3",
                rel,
                f"{rel} has SHA-256 {got}, not {want} as amendment {amendment} lists it: a "
                "later change needs an amendment of its own (SPEC 14)",
            )


def _mentions(text: str, amendment_id: str) -> bool:
    """Whether the id appears in the text as a word of its own (A1, not A10)."""
    pattern = rf"(?<!\w){re.escape(amendment_id)}(?!\w)"
    return re.search(pattern, text) is not None


def _rule_4(repo: Path, amendments: list[dict]) -> None:
    """Each amendment's id appears in docs/SPEC.md, in its text, and in LOG.md."""
    if not amendments:
        return
    texts = {}
    for rel in (SPEC_REL, LOG_REL):
        path = repo / rel
        texts[rel] = path.read_text(encoding="utf-8") if path.is_file() else ""
    for entry in amendments:
        for rel, where in (
            (SPEC_REL, "its text in the section it changes"),
            (LOG_REL, "a LOG entry"),
        ):
            if not _mentions(texts[rel], entry["id"]):
                raise FreezeError(
                    "4",
                    rel,
                    f"amendment {entry['id']} is not in {rel}: add {where}, with its id (SPEC 14)",
                )


def _rule_5(repo: Path) -> None:
    """`git status --porcelain -- <frozen paths>` prints nothing."""
    done = _git(repo, "status", "--porcelain", "--untracked-files=all", "-z", "--", *FROZEN_PATHS)
    if done.returncode != 0:
        raise FreezeError("5", None, f"`git status` failed in {repo}: {_stderr(done)}")
    items = _stdout(done).split("\0")
    paths = []
    i = 0
    while i < len(items):
        item = items[i]
        i += 1
        if not item:
            continue
        status, path = item[:2], item[3:]
        paths.append(path)
        if "R" in status or "C" in status:
            i += 1  # the original path of a rename or copy
    if paths:
        raise FreezeError(
            "5",
            paths[0],
            f"the frozen paths are not clean: {', '.join(paths)} has a staged, changed or "
            f"untracked file; {_HOW_TO_AMEND}, and commit it",
        )


# --- The gate ----------------------------------------------------------------------------


def _rules_1_and_2(repo: Path, freeze_path: Path) -> tuple[dict, str, list[dict]]:
    content, freeze_commit = _rule_1(repo, freeze_path)
    amendments = _load_amendments(repo)
    _rule_2(repo, content, amendments)
    return content, freeze_commit, amendments


def _checked(repo: Path) -> tuple[GateInfo, dict]:
    """The five rules of SPEC 14, in order; the GateInfo and the content of freeze.json."""
    repo = Path(repo)
    freeze_path = repo / FREEZE_REL
    content, freeze_commit, amendments = _rules_1_and_2(repo, freeze_path)
    _rule_3(repo, freeze_commit, amendments)
    _rule_4(repo, amendments)
    _rule_5(repo)
    head = _head(repo)
    if head is None:
        raise FreezeError("1", None, f"git finds no HEAD in {repo}")
    info = GateInfo(
        freeze_commit=freeze_commit,
        head=head,
        freeze_sha256=sha256_file(freeze_path),
        amendments=tuple(entry["id"] for entry in amendments),
    )
    return info, content


def gate(repo: Path) -> GateInfo:
    """Raises FreezeError at the first rule of SPEC 14 that fails; returns what results
    record: F, HEAD, the SHA-256 of freeze.json and the ids of the amendments in force."""
    info, _ = _checked(repo)
    return info


def verify_freeze(path: Path) -> dict:
    """The content of freeze.json once rules 1 and 2 hold; `path` is
    `<repository>/config/freeze.json`."""
    path = Path(path)
    content, _, _ = _rules_1_and_2(path.parent.parent, path)
    return content


def dev_info(repo: Path) -> GateInfo:
    """The GateInfo of the development set, which needs no gate (SPEC 14, 16)."""
    head = _head(Path(repo))
    if head is None:
        raise RuntimeError(f"git finds no HEAD in {repo}: the commands run from the repository")
    return GateInfo(freeze_commit=None, head=head, freeze_sha256=None, amendments=())


def load_test_questions(repo: Path, dataset: Path) -> tuple[list[Question], GateInfo]:
    """The questions, behind the gate: `gate` runs before the dataset is opened, and the
    dataset and its question list are checked against freeze.json before any question is
    returned (rule "dataset", SPEC 14)."""
    info, content = _checked(repo)
    pinned = content["dataset"]
    shown = _shown(repo, dataset)
    try:
        data = Path(dataset).read_bytes()
    except OSError as exc:
        raise FreezeError("dataset", shown, f"the dataset {shown} cannot be read: {exc}") from exc
    got = sha256_bytes(data)
    if got != pinned["sha256"]:
        raise FreezeError(
            "dataset",
            shown,
            f"the dataset {shown} has SHA-256 {got}, but {FREEZE_REL} pins {pinned['sha256']}: "
            "put back the pinned file (docs/DATA.md)",
        )
    questions = load_questions(Path(dataset))
    got = question_list_sha256([question.id for question in questions])
    if got != pinned["question_list_sha256"]:
        raise FreezeError(
            "dataset",
            shown,
            f"the question list of {shown} has SHA-256 {got}, but {FREEZE_REL} pins "
            f"{pinned['question_list_sha256']}",
        )
    return questions, info


# --- Writing the freeze ------------------------------------------------------------------


def build_freeze(repo: Path, dataset: Path, host_record: dict, frozen_utc: str) -> dict:
    """config/freeze.json from config/eval.toml, the files and the host record (SPEC 14).

    FreezeError names the file: the rule is "dataset" for the dataset, and "2" (the files
    checked on the Mac) for a missing file of mac_files and for a host record that differs
    from the pins file or from `[vllm].version` of config/eval.toml. A record without its
    four strings raises ValueError.
    """
    repo = Path(repo)
    for rel in MAC_FILES:
        if not (repo / rel).is_file():
            raise FreezeError(
                "2", rel, f"{rel} is missing: the freeze pins the ten files of mac_files (SPEC 14)"
            )
    cfg = load_eval(repo / EVAL_REL)
    sources, embed, vllm = cfg["sources"], cfg["embed"], cfg["vllm"]

    shown = _shown(repo, dataset)
    if not Path(dataset).is_file():
        raise FreezeError("dataset", shown, f"the dataset {shown} is missing (docs/DATA.md)")
    dataset_sha = sha256_file(dataset)
    if dataset_sha != sources["dataset_sha256"]:
        raise FreezeError(
            "dataset",
            shown,
            f"the dataset {shown} has SHA-256 {dataset_sha}, but [sources] of {EVAL_REL} pins "
            f"{sources['dataset_sha256']}",
        )
    list_sha = question_list_sha256([question.id for question in load_questions(Path(dataset))])
    if list_sha != sources["question_list_sha256"]:
        raise FreezeError(
            "dataset",
            shown,
            f"the question list of {shown} has SHA-256 {list_sha}, but [sources] of {EVAL_REL} "
            f"pins {sources['question_list_sha256']}",
        )

    for key in RECORD_KEYS:
        if not isinstance(host_record.get(key), str):
            raise ValueError(
                f"the host record has no {key} string: write data/host/host-record.json again "
                "with `hostrun --record-host` (SPEC 14)"
            )
    if not _SHA256.fullmatch(host_record["pip_freeze_sha256"]):
        raise ValueError(
            "the host record's pip_freeze_sha256 is not 64 lowercase hex characters (SPEC 14)"
        )
    pins_rel = vllm["model_pins"]
    pins_sha = sha256_file(repo / pins_rel)
    if host_record["pins_sha256"] != pins_sha:
        raise FreezeError(
            "2",
            pins_rel,
            f"the host record's pins_sha256 {host_record['pins_sha256']} is not the SHA-256 "
            f"{pins_sha} of {pins_rel}: the model files were checked against another pins file",
        )
    if host_record["vllm_version"] != vllm["version"]:
        raise FreezeError(
            "2",
            EVAL_REL,
            f"the host record's vllm_version {host_record['vllm_version']} is not "
            f"[vllm].version {vllm['version']} of {EVAL_REL}",
        )
    return {
        "schema": SCHEMA,
        "frozen_utc": frozen_utc,
        "dataset": {
            "repo": sources["dataset_repo"],
            "revision": sources["dataset_revision"],
            "file": sources["dataset_file"],
            "sha256": dataset_sha,
            "question_list_sha256": list_sha,
        },
        "pdfs": {"repo": sources["pdfs_repo"], "commit": sources["pdfs_commit"]},
        "embedding": {"repo": embed["model"], "revision": embed["revision"]},
        "mac_files": {rel: sha256_file(repo / rel) for rel in MAC_FILES},
        "host": {
            "model": {
                "repo": vllm["model_repo"],
                "revision": vllm["model_revision"],
                "dir": vllm["model_dir"],
                "pins": vllm["model_pins"],
            },
            "vllm": {
                "version": vllm["version"],
                "env": vllm["env"],
                "pip_freeze_sha256": host_record["pip_freeze_sha256"],
            },
        },
    }


def main(argv: list[str] | None = None) -> int:
    """`python -m filings.freeze --write --host-record data/host/host-record.json`."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.freeze",
        description="Write config/freeze.json, once, before any test question is read "
        "(SPEC 14, PLAN M6).",
    )
    parser.add_argument("--write", action="store_true", required=True, help="write the file")
    parser.add_argument(
        "--host-record", required=True, type=Path, help="the record of `hostrun --record-host`"
    )
    args = parser.parse_args(argv)

    repo = Path.cwd()
    target = repo / FREEZE_REL
    if target.exists():
        raise FileExistsError(
            errno.EEXIST,
            f"{FREEZE_REL} exists: it is written once and never changed (SPEC 14)",
            FREEZE_REL,
        )
    record = json.loads(args.host_record.read_text(encoding="utf-8"))
    dataset = repo / load_eval(repo / EVAL_REL)["sources"]["dataset_file"]
    content = build_freeze(repo, dataset, record, utc_text(utc_now()))
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(content, indent=2) + "\n")
    log.info(
        "wrote %s; commit it with %s, an empty list, as the freeze commit (SPEC 14)",
        FREEZE_REL,
        AMENDMENTS_REL,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
