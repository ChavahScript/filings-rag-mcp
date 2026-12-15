"""TESTING section 17: the numbers block of README (SPEC 17).

The fixture F (a made-up results/summary.json) and the block B are read from TESTING 17,
where they are given.
"""

from __future__ import annotations

import copy
import json
import shutil

import pytest
from testsupport import TESTING, code_blocks, doc_section, exit_status

from filings.readme import main, render_results

SECTION = doc_section(TESTING, "17")
F = json.loads(code_blocks(SECTION, "json")[0])
B = code_blocks(SECTION, "text")[0].removesuffix("\n")
BEGIN_LINE = "<!-- results:begin -->"
END_LINE = "<!-- results:end -->"


def replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


def run_entry(summary: dict, name: str) -> dict:
    return next(entry for entry in summary["runs"] if entry["run"] == name)


def test_t17_1_render_results():
    """T17.1 (SPEC 17): render_results(F) is exactly B, with no newline at its end."""
    assert render_results(copy.deepcopy(F)) == B


def test_t17_2_missing_figures_are_x():
    """T17.2 (SPEC 17, [X]): four figures missing change four places of B and no other."""
    summary = copy.deepcopy(F)
    del run_entry(summary, "haiku-1")["accuracy"]["ci95"]
    run_entry(summary, "nemotron-off")["latency_s"]["total_p90"] = None
    del summary["retrieval"]["single"]["mrr_at_10"]
    del summary["main_comparison"]

    lines = B.split("\n")
    assert lines[0].startswith("**Main comparison.** ")
    expected = "\n".join(["**Main comparison.** [X]", *lines[1:]])
    expected = replace_once(expected, "| 3.21 / 7.80 s |", "| [X] |")
    expected = replace_once(expected, "| 62.0 % [54.0, 69.4], 93 of 150 |", "| [X] |")
    expected = replace_once(expected, "MRR@10 0.712.", "MRR@10 [X].")
    assert render_results(summary) == expected


def test_t17_3_blind_agreement_and_no_summary():
    """T17.3 (SPEC 17): the grader paragraph with blind labels; then no summary."""
    summary = copy.deepcopy(F)
    summary["grader_checks"]["blind_agreement"] = {
        "value": 0.85,
        "ci95": [0.7389, 0.919],
        "agree": 51,
        "n": 60,
    }
    grader = [line for line in B.split("\n") if line.startswith("The grader agrees")]
    assert len(grader) == 1
    expected = replace_once(
        B,
        grader[0],
        "The grader agrees with the numeric checker on 48 of 52 single-number answers (92.3 %). "
        "It agrees with the owner's blind labels on 51 of 60 items (85.0 %).",
    )
    assert render_results(summary) == expected
    assert render_results(None) == "No results yet."


def test_t17_4_check_without_a_summary(repo_root, monkeypatch):
    """T17.4 (SPEC 17): README holds No results yet. while results/summary.json is absent."""
    if (repo_root / "results" / "summary.json").exists():
        pytest.skip("results/summary.json exists; T17.4 holds only while it does not")
    monkeypatch.chdir(repo_root)
    before = (repo_root / "README.md").read_bytes()
    lines = before.decode("utf-8").split("\n")
    assert lines.count(BEGIN_LINE) == 1
    assert lines.count(END_LINE) == 1
    assert lines[lines.index(BEGIN_LINE) + 1 : lines.index(END_LINE)] == ["No results yet."]
    assert exit_status(main, ["--check", "README.md"]) == 0
    assert (repo_root / "README.md").read_bytes() == before


def with_block(text: str, block: str) -> str:
    """SPEC 17: everything up to the begin line, the block, a newline, the end line on."""
    lines = text.splitlines(keepends=True)
    assert "".join(lines) == text
    begin = [i for i, line in enumerate(lines) if line.rstrip("\n") == BEGIN_LINE]
    end = [i for i, line in enumerate(lines) if line.rstrip("\n") == END_LINE]
    assert len(begin) == 1 and len(end) == 1 and begin[0] < end[0]
    return "".join(lines[: begin[0] + 1]) + block + "\n" + "".join(lines[end[0] :])


def broken_copies(text: str) -> dict[str, str]:
    """README with broken markers: no begin line, two begin lines, the end line first."""
    lines = text.splitlines(keepends=True)
    begin = next(i for i, line in enumerate(lines) if line.rstrip("\n") == BEGIN_LINE)
    end = next(i for i, line in enumerate(lines) if line.rstrip("\n") == END_LINE)
    no_begin = lines[:begin] + lines[begin + 1 :]
    two_begins = lines[: begin + 1] + [lines[begin]] + lines[begin + 1 :]
    swapped = list(lines)
    swapped[begin], swapped[end] = lines[end], lines[begin]
    return {
        "no begin line": "".join(no_begin),
        "two begin lines": "".join(two_begins),
        "end line before the begin line": "".join(swapped),
    }


def test_t17_5_write_and_check(repo_root, tmp_path, monkeypatch):
    """T17.5 (SPEC 17, markers and exit codes): --write and --check on copies of README."""
    monkeypatch.chdir(tmp_path)
    original = (repo_root / "README.md").read_text(encoding="utf-8")
    readme = tmp_path / "README.md"
    shutil.copyfile(repo_root / "README.md", readme)
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps(F, indent=2) + "\n", encoding="utf-8")
    args = [str(readme), "--summary", str(summary)]

    assert exit_status(main, ["--write", *args]) == 0
    expected = with_block(original, B)
    assert readme.read_bytes() == expected.encode("utf-8")
    assert exit_status(main, ["--check", *args]) == 0

    changed = replace_once(expected, "90 of 150", "91 of 150")
    readme.write_text(changed, encoding="utf-8")
    assert exit_status(main, ["--check", *args]) == 1
    assert readme.read_bytes() == changed.encode("utf-8")

    for name, broken in broken_copies(original).items():
        for mode in ("--write", "--check"):
            readme.write_text(broken, encoding="utf-8")
            assert exit_status(main, [mode, *args]) == 2, (name, mode)
            assert readme.read_bytes() == broken.encode("utf-8"), (name, mode)
