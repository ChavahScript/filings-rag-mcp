"""H1 to H8: repository hygiene (TESTING H; SPEC 14, 18, 22; TESTING P for H7 and H8).

The checks read the tracked files (`git ls-files`). The wording patterns of H1 and the
key patterns of H2 are written with character classes, so this file does not contain
the phrases they look for. H7 reads the planted patches of `tests/planted/` and H8 the
file `results/planted.txt`, which `scripts/planted.sh` writes (TESTING P).
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from testsupport import TESTING, doc_section

ROOT = Path(__file__).resolve().parent.parent
SELF = Path(__file__).resolve()
SPEC = ROOT / "docs" / "SPEC.md"


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout
    return [path for path in out.decode("utf-8").split("\0") if path]


def tracked_texts(skip: set[str] = frozenset()) -> dict[str, str]:
    """The tracked files that are UTF-8 text, by path."""
    texts = {}
    for rel in tracked_files():
        if rel in skip:
            continue
        try:
            texts[rel] = (ROOT / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
    return texts


def one_spaced(text: str) -> str:
    return re.sub(r"\s+", " ", text)


# --- H1: wording -------------------------------------------------------------------------

# Claims about how the code was produced. They are matched without regard to case, in
# text whose runs of whitespace are made one space.
WORDING_PATTERNS = [
    # a co-author trailer, its address, and the footer and links of a coding tool
    r"[c]o-?[a]uthored-[b]y\s*:",
    r"[n]oreply@[a]nthropic",
    r"[g]enerated (?:with|by|using) \[?[c]laude",
    r"[c]laude\.(?:com/[c]laude-code|ai/[c]ode)",
    # "<tool>-generated", "<tool>-written" and the like
    r"\b(?:[a]i|[l]lm|[g]pt|[c]hatgpt|[c]laude|[c]opilot|[a]gent)-(?:generated|written|"
    r"authored|assisted|produced|coded)\b",
    # "<verb> by/with/using <a tool or model>"
    r"\b(?:written|generated|authored|coded|implemented|produced|created|built) "
    r"(?:entirely |mostly |largely |partly |fully |in part )?(?:by|with|using) "
    r"(?:the help of )?(?:an? )?(?:[a]i|[l]lm|large language model|language model|"
    r"[c]hatbot|[c]hatgpt|[c]opilot|coding (?:agent|assistant)|[a]i (?:agent|assistant|"
    r"model|tool)|[c]laude [c]ode)\b",
    # a sentence that names the code, a verb of making, and a model or an agent
    r"\b(?:code|tests?|files?|modules?|stubs?|functions?|implementation|repository|"
    r"commits?|scripts?|this) (?:was |were |is |are |has been |have been )?(?:entirely |"
    r"mostly |largely |partly |fully )?(?:written|generated|produced|authored|created|"
    r"implemented|coded) (?:by|with|using) (?:[c]laude|[o]pus|[s]onnet|[h]aiku|an? "
    r"(?:[a]i|[a]gent|[l]lm)|agents|the agents?|[a]i|[l]lm)\b",
    r"\b(?:authored|coded) by (?:[c]laude|an? (?:[a]i|[a]gent|[l]lm))\b",
    r"\bwith the help of (?:an? )?(?:[a]i|[l]lm|[c]laude|[c]hatgpt|[c]opilot|agents?)\b",
    r"\b(?:[c]laude|[c]hatgpt|[c]opilot|an? (?:[a]i|[l]lm|[a]gent)|the agents?) "
    r"(?:wrote|generated|authored|implemented) (?:the|this|these|all|most of the) "
    r"(?:code|tests?|files?|modules?|stubs?|implementation|repository)\b",
    r"\b[v]ibe[- ]cod(?:ed|ing)\b",
]
WORDING = [re.compile(pattern, re.IGNORECASE) for pattern in WORDING_PATTERNS]

# docs/AGENT-WORKFLOW.md describes the workflow; CLAUDE.md is addressed to coding agents;
# this file holds the patterns (TESTING H1).
WORDING_EXEMPT = {"docs/AGENT-WORKFLOW.md", "CLAUDE.md", "tests/test_hygiene.py"}

TRAILER = re.compile(r"^\s*[c]o-[a]uthored-[b]y\s*:", re.IGNORECASE)


def wording_matches(text: str) -> list[int]:
    """The indexes of the patterns that match the text."""
    flat = one_spaced(text)
    return [i for i, pattern in enumerate(WORDING) if pattern.search(flat)]


def test_h1_the_patterns_are_not_in_their_own_file():
    """H1: the patterns are written with character classes, so this file does not match."""
    assert wording_matches(SELF.read_text(encoding="utf-8")) == []


# Claims for the check of the patterns themselves. Each "#" is removed before the check,
# so that this file does not contain the claims.
CLAIMS = [
    "Co-#Authored-By: someone",
    "This module was written by #Claude.",
    "The tests were #generated with an #AI assistant.",
    "A#I-generated code",
    "Built using #Claude Code.",
]


@pytest.mark.parametrize("claim", CLAIMS)
def test_h1_the_patterns_catch_claims(claim):
    """H1: each kind of claim is caught (a check of the patterns themselves)."""
    assert wording_matches(claim.replace("#", ""))


def test_h1_wording_in_tracked_files():
    """H1: no tracked file, except the three exempt ones, matches a pattern."""
    found = {
        rel: wording_matches(text)
        for rel, text in tracked_texts(skip=WORDING_EXEMPT).items()
        if wording_matches(text)
    }
    assert found == {}


def test_h1_no_co_author_line_in_git_log():
    """H1: `git log` has no co-author trailer line."""
    log = subprocess.run(
        ["git", "log", "--format=%B"], cwd=ROOT, capture_output=True, check=True, text=True
    ).stdout
    assert [line for line in log.splitlines() if TRAILER.match(line)] == []


# --- H2: personal data and secrets -------------------------------------------------------

HOME_PATH = re.compile(r"/(Users|home)/[A-Za-z0-9._-]+/")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ALLOWED_EMAILS = {"test@example.com"}  # which any file may contain (TESTING H2)
KEY_PATTERNS = [
    re.compile(r"[s]k-ant-[A-Za-z0-9_-]{20,}"),  # Anthropic
    re.compile(r"\b[s]k-(?:proj-)?[A-Za-z0-9]{32,}"),  # OpenAI-style
    re.compile(r"\b(?:[A]KIA|[A]SIA)[0-9A-Z]{16}\b"),  # AWS access key ids
    re.compile(r"\b[g]h[pousr]_[A-Za-z0-9]{36,}"),  # GitHub tokens
    re.compile(r"\b[g]ithub_pat_[A-Za-z0-9_]{22,}"),
    re.compile(r"\b[h]f_[A-Za-z0-9]{30,}"),  # Hugging Face
    re.compile(r"\b[x]ox[abprs]-[A-Za-z0-9-]{10,}"),  # Slack
    re.compile(r"-----[B]EGIN [A-Z ]*PRIVATE KEY-----"),  # private keys
]


def tracked_text_all() -> dict[str, str]:
    """Every tracked file as text; bytes that are not UTF-8 are replaced, not skipped."""
    return {
        rel: (ROOT / rel).read_bytes().decode("utf-8", "replace")
        for rel in tracked_files()
        if (ROOT / rel).is_file()
    }


def test_h2_the_patterns_are_not_in_their_own_file():
    """H2: the home-path and key patterns do not match their own text."""
    text = SELF.read_text(encoding="utf-8")
    assert HOME_PATH.search(text) is None
    assert [p.pattern for p in KEY_PATTERNS if p.search(text)] == []


def test_h2_no_home_path():
    texts = tracked_text_all()
    assert sorted(rel for rel, text in texts.items() if HOME_PATH.search(text)) == []


def test_h2_no_email_address_other_than_test_example_com():
    """H2: no e-mail address in a tracked file other than test@example.com."""
    found = {
        rel: sorted(set(EMAIL.findall(text)) - ALLOWED_EMAILS)
        for rel, text in tracked_text_all().items()
    }
    assert {rel: emails for rel, emails in found.items() if emails} == {}


def test_h2_no_api_key():
    found = {
        rel: [p.pattern for p in KEY_PATTERNS if p.search(text)]
        for rel, text in tracked_text_all().items()
    }
    assert {rel: keys for rel, keys in found.items() if keys} == {}


def test_h2_no_data_models_private_or_env_tracked():
    """H2: nothing under data/, models/ or private/, and no .env, is tracked."""
    bad = [
        rel
        for rel in tracked_files()
        if rel.split("/", 1)[0] in {"data", "models", "private"} or rel.split("/")[-1] == ".env"
    ]
    assert bad == []


# --- H3: lint ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [["check", "--no-cache", "."], ["format", "--check", "--no-cache", "."]],
    ids=["ruff-check", "ruff-format-check"],
)
def test_h3_ruff_is_clean(args):
    """H3: `ruff check` and `ruff format --check` are clean (SPEC 22)."""
    result = subprocess.run(
        [sys.executable, "-m", "ruff", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


# --- H4: FinanceBench text in the committed files ----------------------------------------

RUN = 6  # words
MIN_ANSWER_CHARS = 8


def normalised(text: str) -> str:
    """Each run of whitespace becomes one space, the ends are stripped, lower case."""
    return re.sub(r"\s+", " ", text).strip().lower()


def word_runs(text: str, k: int = RUN) -> set[str]:
    words = normalised(text).split(" ")
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def committed_text_found(dataset: Path, paths: list[str]) -> dict[str, list[list[str]]]:
    """[id, path] for each finding of H4. Only ids and paths leave this function."""
    rows = [
        json.loads(line)
        for line in dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    files: dict[str, str] = {}
    for rel in paths:
        try:
            files[rel] = normalised((ROOT / rel).read_text(encoding="utf-8"))
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue  # a file that is not UTF-8 is skipped
    file_runs = {rel: word_runs(text) for rel, text in files.items()}
    found: dict[str, list[list[str]]] = {
        "question_text": [],
        "question_6_word_run": [],
        "answer_6_word_run": [],
        "answer_text_8_chars_or_more": [],
    }
    for row in rows:
        qid = row["financebench_id"]
        question, answer = normalised(row["question"]), normalised(row["answer"])
        question_runs, answer_runs = word_runs(row["question"]), word_runs(row["answer"])
        for rel, text in files.items():
            if question in text:
                found["question_text"].append([qid, rel])
            if question_runs & file_runs[rel]:
                found["question_6_word_run"].append([qid, rel])
            if answer_runs & file_runs[rel]:
                found["answer_6_word_run"].append([qid, rel])
            if len(answer) >= MIN_ANSWER_CHARS and answer in text:
                found["answer_text_8_chars_or_more"].append([qid, rel])
    return found


@pytest.mark.data
def test_h4_no_financebench_text_in_committed_files(financebench_file):
    """H4: no question, no 6-word run of a question or answer, no whole answer of 8+ chars.

    Only ids and paths are shown, never the text of a question or an answer.
    """
    paths = [rel for rel in tracked_files() if not rel.startswith("results/")]
    found = committed_text_found(financebench_file, paths)
    assert found == {
        "question_text": [],
        "question_6_word_run": [],
        "answer_6_word_run": [],
        "answer_text_8_chars_or_more": [],
    }


# --- H5: the pins in config/eval.toml ----------------------------------------------------


def spec_section_1() -> str:
    """SPEC from its heading `## 1. Sources and pins` to the next heading starting `## `."""
    lines = SPEC.read_text(encoding="utf-8").splitlines(keepends=True)
    start = lines.index("## 1. Sources and pins\n")
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("## "))
    return "".join(lines[start:end])


def test_h5_pins_in_eval_toml_repeat_spec_1():
    """H5: each pin of config/eval.toml appears verbatim in SPEC 1."""
    cfg = tomllib.loads((ROOT / "config" / "eval.toml").read_text(encoding="utf-8"))
    pins = [("sources", key) for key in cfg["sources"]]
    pins += [("embed", key) for key in ("model", "revision")]
    pins += [
        ("vllm", key)
        for key in ("version", "env", "model_dir", "model_repo", "model_revision", "model_pins")
    ]
    section = spec_section_1()
    missing = [f"[{table}].{key}" for table, key in pins if str(cfg[table][key]) not in section]
    assert missing == []


# --- H6: imports of the website export ---------------------------------------------------

# The frozen paths of SPEC 14. uv.lock and pyproject.toml hold no Python.
FROZEN_PATHS = ("filings/", "prompts/", "config/", "scripts/", "uv.lock", "pyproject.toml")


def is_export(name: object) -> bool:
    return isinstance(name, str) and (name == "export" or name.startswith("export."))


def is_import_call(func: ast.expr) -> bool:
    """importlib.import_module, import_module taken from importlib, and __import__."""
    if isinstance(func, ast.Name):
        return func.id in {"__import__", "import_module"}
    if isinstance(func, ast.Attribute):
        return func.attr in {"__import__", "import_module"}
    return False


def imports_export(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(is_export(a.name) for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.level == 0 and is_export(node.module):
            return True
        if isinstance(node, ast.Call) and is_import_call(node.func):
            first = node.args[0] if node.args else None
            if first is None:
                first = next((kw.value for kw in node.keywords if kw.arg == "name"), None)
            if isinstance(first, ast.Constant) and is_export(first.value):
                return True
    return False


def export_imports(root: Path) -> list[str]:
    """The .py files under the frozen paths of `root` that import the website export."""
    found = []
    for frozen in FROZEN_PATHS:
        base = root / frozen
        files = sorted(base.rglob("*.py")) if base.is_dir() else []
        if base.is_file() and base.suffix == ".py":
            files = [base]
        for path in files:
            tree = ast.parse(path.read_bytes(), filename=str(path))
            if imports_export(tree):
                found.append(path.relative_to(root).as_posix())
    return found


def test_h6_no_frozen_module_imports_the_export():
    """H6: nothing in the frozen paths imports `export` (SPEC 14, 18)."""
    assert export_imports(ROOT) == []


def test_h6_the_check_reports_an_import(tmp_path):
    """H6: a temporary filings/x.py holding `from export import website` is reported."""
    (tmp_path / "filings").mkdir()
    (tmp_path / "filings" / "x.py").write_text("from export import website\n", encoding="utf-8")
    assert export_imports(tmp_path) == ["filings/x.py"]


def test_h6_the_check_reports_each_form(tmp_path):
    """H6: each form of the rule is reported, and a module named otherwise is not."""
    forms = {
        "a.py": "import export\n",
        "b.py": "import export.website as site\n",
        "c.py": "from export.website import main\n",
        "d.py": "import importlib\n\nimportlib.import_module('export.website')\n",
        "e.py": "__import__('export')\n",
        "f.py": "import exporter\nimport importlib\n\nimportlib.import_module('exporter')\n",
    }
    for name, source in forms.items():
        folder = tmp_path / ("scripts" if name == "e.py" else "filings")
        folder.mkdir(exist_ok=True)
        (folder / name).write_text(source, encoding="utf-8")
    assert export_imports(tmp_path) == [
        "filings/a.py",
        "filings/b.py",
        "filings/c.py",
        "filings/d.py",
        "scripts/e.py",
    ]


# --- H7 and H8: the planted patches (TESTING P) ------------------------------------------

PLANTED_REL = "tests/planted/"
PLANTED = ROOT / PLANTED_REL
PLANTED_RESULTS = ROOT / "results" / "planted.txt"
PATCH_NAME = re.compile(r"P([1-9][0-9]*)\.patch")
FIRST_LINE = re.compile(r"Tests:((?: tests/[^\s:]+\.py::[A-Za-z_][A-Za-z0-9_]*)+)")
ENTRY = re.compile(r"T([0-9]+)\.([0-9]+)(?: \(([a-z])\))?|H([0-9]+)")
UNESCAPED_BAR = re.compile(r"(?<!\\)\|")
DIFF_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\S+')


def planted_rows() -> dict[str, list[str]]:
    """The rows of TESTING P, by id (P1, P2, ...), with the entries of their "Must fail"."""
    rows = {}
    for line in doc_section(TESTING, "P").splitlines():
        cells = [cell.strip() for cell in UNESCAPED_BAR.split(line)[1:-1]]
        if len(cells) == 3 and re.fullmatch(r"P[0-9]+", cells[0]):
            rows[cells[0]] = cells[2].split(", ")
    return rows


def row_prefix(entry: str) -> str:
    """The prefix of the names of the tests of a "Must fail" entry (TESTING, Test names):
    T7.1 gives test_t7_1_, T11.5 (d) gives test_t11_5d_, and H6 gives test_h6_."""
    match = ENTRY.fullmatch(entry)
    if match is None:
        raise ValueError(f"not a row of TESTING: {entry!r}")
    section, row, part, hygiene = match.groups()
    if hygiene is not None:
        return f"test_h{hygiene}_"
    return f"test_t{section}_{row}{part or ''}_"


def node_ids(line: str) -> list[str] | None:
    """The node ids of a first line `Tests: <node id> [<node id> ...]`, each after one
    space, or None when the line is not of that form."""
    match = FIRST_LINE.fullmatch(line)
    return match.group(1)[1:].split(" ") if match else None


def diff_git_paths(line: str) -> list[str]:
    """The paths of a `diff --git` line, without quotes and without their a/ or b/ prefix."""
    paths = []
    for token in DIFF_TOKEN.findall(line[len("diff --git ") :]):
        if len(token) >= 2 and token[0] == token[-1] == '"':
            token = token[1:-1]
        paths.append(token[2:] if token[:2] in ("a/", "b/") else token)
    return paths


def git_visible(root: Path, folder: str) -> list[str]:
    """The paths under `folder` that git sees in the repository at `root`, sorted: those
    that `git ls-files --cached --others --exclude-standard` lists, tracked or untracked,
    a hidden file and a file in a folder below included, but not a file that the ignore
    rules exclude (H7)."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", folder],
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout
    return sorted({path for path in out.decode("utf-8").split("\0") if path})


def planted_paths() -> list[str]:
    """What git sees in tests/planted/ (H7). Finder's .DS_Store, which .gitignore excludes,
    is not among them. FileNotFoundError while the folder does not exist."""
    if not PLANTED.is_dir():
        raise FileNotFoundError(f"{PLANTED_REL} does not exist yet (TESTING P)")
    return git_visible(ROOT, PLANTED_REL)


def planted_patches() -> list[tuple[int, Path]]:
    """The patches P<n>.patch that git sees in tests/planted/, in the order of n."""
    found = []
    for rel in planted_paths():
        match = PATCH_NAME.fullmatch(rel.removeprefix(PLANTED_REL))
        if match:
            found.append((int(match.group(1)), ROOT / rel))
    return sorted(found)


def first_line(path: Path) -> str:
    return path.read_bytes().split(b"\n", 1)[0].decode("utf-8", "replace")


def top_level_functions(rel: str) -> set[str]:
    """The functions defined at the top level of a file of the repository, read with ast."""
    tree = ast.parse((ROOT / rel).read_bytes(), filename=rel)
    return {
        node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def test_h7_the_rows_of_p():
    """H7: the table of TESTING P is read as rows P1 to P33, and each entry of a "Must
    fail" column is a row of TESTING (a check of the reading itself)."""
    rows = planted_rows()
    assert list(rows) == [f"P{n}" for n in range(1, 34)]
    assert rows["P5"] == ["T11.5 (d)"]
    assert rows["P10"] == ["T20.3", "T19.4"]
    assert rows["P15"] == ["T6.4", "T7.7"]
    assert rows["P30"] == ["T13.9"]  # its middle cell holds escaped bars
    assert rows["P33"] == ["H6"]
    for entries in rows.values():
        for entry in entries:
            assert row_prefix(entry).startswith("test_")


def test_h7_the_rule_of_the_test_names():
    """H7: a function matches an entry by the prefix of TESTING's test names, and an entry
    with a part only by the functions of that part (a check of the rule itself)."""
    assert row_prefix("T7.1") == "test_t7_1_"
    assert row_prefix("T11.5 (d)") == "test_t11_5d_"
    assert row_prefix("H6") == "test_h6_"
    assert "test_t7_1_rrf_two_lists".startswith(row_prefix("T7.1"))
    assert "test_t11_5d_candidate_number".startswith(row_prefix("T11.5 (d)"))
    assert not "test_t11_5b_candidate_number".startswith(row_prefix("T11.5 (d)"))
    assert not "test_t11_5_numeric_checker".startswith(row_prefix("T11.5 (d)"))
    assert not "test_t1_31_x".startswith(row_prefix("T1.3"))
    with pytest.raises(ValueError):
        row_prefix("T11.5 d")


def test_h7_the_reading_of_a_patch(tmp_path):
    """H7: the reading of a first line and of a `diff --git` line (a check of the reading)."""
    one = "tests/test_search.py::test_t7_1_rrf_two_lists"
    two = "tests/test_edgar.py::test_t19_4_a_403_stops_every_client"
    assert node_ids(f"Tests: {one}") == [one]
    assert node_ids(f"Tests: {one} {two}") == [one, two]
    for line in ("Tests:", f"Tests:  {one}", f"Tests: {one} ", f"Tests: {one}[x]", one):
        assert node_ids(line) is None
    # A first line that ends in a carriage return, as in a file with \r\n line ends, fails.
    assert node_ids(f"Tests: {one}\r") is None
    crlf = tmp_path / "P1.patch"
    crlf.write_bytes(f"Tests: {one}\r\ndiff --git a/x b/x\r\n".encode())
    assert first_line(crlf) == f"Tests: {one}\r"
    assert node_ids(first_line(crlf)) is None
    assert diff_git_paths("diff --git a/tests/test_x.py b/tests/test_x.py") == [
        "tests/test_x.py",
        "tests/test_x.py",
    ]
    assert diff_git_paths('diff --git "a/filings/a b.py" "b/filings/a b.py"') == [
        "filings/a b.py",
        "filings/a b.py",
    ]


def test_h7_the_reading_of_the_folder(tmp_path, monkeypatch):
    """H7: what git sees in a folder, in a repository made here with the project's
    .gitignore and no global or system git configuration: a tracked file, untracked ones,
    a hidden one and one in a folder below, but not .DS_Store (a check of the reading)."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))  # no global ignore file
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    repo = tmp_path / "repo"
    files = {
        ".gitignore": (ROOT / ".gitignore").read_text(encoding="utf-8"),
        f"{PLANTED_REL}P1.patch": "tracked\n",
        f"{PLANTED_REL}P2.patch": "untracked\n",
        f"{PLANTED_REL}.DS_Store": "ignored\n",
        f"{PLANTED_REL}.notes": "hidden\n",
        f"{PLANTED_REL}more/P3.patch": "in a folder below\n",
        "tests/test_other.py": "outside the folder\n",
    }
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    for args in (["init", "-q", "-b", "main"], ["add", "--", f"{PLANTED_REL}P1.patch"]):
        subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)
    assert git_visible(repo, PLANTED_REL) == [
        f"{PLANTED_REL}.notes",
        f"{PLANTED_REL}P1.patch",
        f"{PLANTED_REL}P2.patch",
        f"{PLANTED_REL}more/P3.patch",
    ]


def test_h7_one_patch_for_each_row_of_p():
    """H7: of what git sees in tests/planted/, the paths that `git ls-files --cached
    --others --exclude-standard` lists, there are exactly P1.patch to P33.patch, one for
    each row of P, and nothing else: another file, a hidden one included, or a file in a
    folder below fails, while a file that .gitignore excludes, such as Finder's .DS_Store,
    is not counted."""
    assert planted_paths() == sorted(f"{PLANTED_REL}{row}.patch" for row in planted_rows())


def test_h7_the_first_line_names_tests():
    """H7: the first line of each patch is `Tests:` and at least one node id, each after one
    space, `tests/<file>.py::<function>`, of a tracked file that defines the function at
    its top level (read with ast)."""
    tracked = set(tracked_files())
    problems = []
    for _, path in planted_patches():
        ids = node_ids(first_line(path))
        if ids is None:
            problems.append(f"{path.name}: the first line is not `Tests:` and node ids")
            continue
        for node in ids:
            rel, function = node.split("::")
            if rel not in tracked:
                problems.append(f"{path.name}: {rel} is not tracked")
            elif function not in top_level_functions(rel):
                problems.append(f"{path.name}: {rel} does not define {function}")
    assert problems == []


def test_h7_each_test_checks_a_must_fail_entry():
    """H7: by the test names, every function of a patch's first line is a test of one of
    its row's "Must fail" entries, and every entry has at least one function."""
    rows = planted_rows()
    problems = []
    for n, path in planted_patches():
        functions = [node.split("::")[1] for node in node_ids(first_line(path)) or []]
        prefixes = {entry: row_prefix(entry) for entry in rows.get(f"P{n}", [])}
        for function in functions:
            if not any(function.startswith(prefix) for prefix in prefixes.values()):
                problems.append(f"{path.name}: {function} is not a test of {list(prefixes)}")
        for entry, prefix in prefixes.items():
            if not any(function.startswith(prefix) for function in functions):
                problems.append(f"{path.name}: no test of {entry}")
    assert problems == []


def test_h7_no_patch_changes_a_file_under_tests():
    """H7: no `diff --git` line of a patch names a file under tests/."""
    problems = []
    for _, path in planted_patches():
        for line in path.read_bytes().decode("utf-8", "replace").splitlines():
            if line.startswith("diff --git ") and any(
                rel == "tests" or rel.startswith("tests/") for rel in diff_git_paths(line)
            ):
                problems.append(f"{path.name}: {line}")
    assert problems == []


def test_h7_git_apply_accepts_each_patch():
    """H7: `git apply --check` accepts each patch (it skips the first line)."""
    refused = []
    for _, path in planted_patches():
        result = subprocess.run(
            ["git", "apply", "--check", path.relative_to(ROOT).as_posix()],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            refused.append(f"{path.name}: {result.stderr.strip()}")
    assert refused == []


def test_h8_the_planted_results():
    """H8: results/planted.txt has, in the order of n, the line `P<n> caught with=1 after=0`
    and the node ids of each patch, then `<m> of <m> caught`, nothing else, and every line
    ends with a newline; skipped while the file does not exist."""
    if not PLANTED_RESULTS.exists():
        pytest.skip(
            "results/planted.txt does not exist yet: scripts/planted.sh writes it in the run "
            "at the end of PLAN M3 (TESTING P)"
        )
    patches = planted_patches()
    lines = []
    for n, path in patches:
        ids = node_ids(first_line(path))
        assert ids is not None, f"{path.name}: the first line is not `Tests:` and node ids"
        lines.append(f"P{n} caught with=1 after=0 " + " ".join(ids) + "\n")
    lines.append(f"{len(patches)} of {len(patches)} caught\n")
    assert PLANTED_RESULTS.read_bytes().decode("utf-8") == "".join(lines)
