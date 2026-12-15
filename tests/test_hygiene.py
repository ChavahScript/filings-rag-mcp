"""H1 to H6: repository hygiene (TESTING H; SPEC 14, 18, 22).

The checks read the tracked files (`git ls-files`). The wording patterns of H1 and the
key patterns of H2 are written with character classes, so this file does not contain
the phrases they look for.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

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
ALLOWED_EMAILS = {"test@example.com"}  # the address of the test fixtures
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


def test_h2_no_email_address_but_the_fixtures_one():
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
