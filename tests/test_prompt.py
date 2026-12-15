"""TESTING section 9: the answer and grader prompts (SPEC 9, 10.1, 11.1)."""

from __future__ import annotations

from testsupport import TESTING, code_blocks, doc_section, spec_block

from filings.prompt import nemotron_messages, render_answer_prompt, render_grader_prompt
from filings.search import Passage


def _answer_template() -> str:
    """The text block of SPEC 9: the template prompts/answer.txt holds."""
    return spec_block("9", "text", 0)


def test_t9_1_answer_template_file(repo_root):
    """T9.1: prompts/answer.txt equals the SPEC 9 block, byte for byte, with one final newline."""
    block = _answer_template()
    assert block.endswith("\n") and not block.endswith("\n\n")
    assert (repo_root / "prompts" / "answer.txt").read_bytes() == block.encode("utf-8")


def test_t9_2_answer_prompt_rendering():
    """T9.2: the template is split at its placeholders, so text inside the values stays as it is.

    Expected: the template up to the line "Passages:", then the block of TESTING T9.2
    (from "Passages:" to the end), then "\\n" (the block's last line ends with it here).
    """
    p1 = Passage(
        doc_id="ACME_2022_10K",
        page=3,
        index=0,
        company="Acme",
        form="Form 10-K",
        text="Revenue was $5 million.",
    )
    p2 = Passage(
        doc_id="ACME_2022_10K",
        page=7,
        index=0,
        company="Acme",
        form="Form 10-K",
        text="Costs {question} rose.",
    )
    template = _answer_template()
    head = template[: template.index("\nPassages:\n") + 1]
    tail = code_blocks(doc_section(TESTING, "9"), "text")[0]
    assert tail.startswith("Passages:\n") and tail.endswith("{passages}\n")
    expected = head + tail
    assert render_answer_prompt("What was revenue? {passages}", [p1, p2]) == expected


def test_t9_3_nemotron_messages():
    """T9.3: the system message is exactly /no_think or /think (SPEC 9, 10.1)."""
    p = "A prompt with {passages} and {question} left as they are."
    assert nemotron_messages(p, False) == [
        {"role": "system", "content": "/no_think"},
        {"role": "user", "content": p},
    ]
    assert nemotron_messages(p, True) == [
        {"role": "system", "content": "/think"},
        {"role": "user", "content": p},
    ]


def test_t9_4_grader_template_file(repo_root):
    """T9.4: prompts/grader.txt equals the text block of SPEC 11.1.

    TESTING does not say whether the file ends with a newline after the block's last line
    (T9.1 says so for answer.txt), so both forms of the same block are accepted here.
    """
    block = spec_block("11.1", "text", 0)
    assert block.endswith("\n") and not block.endswith("\n\n")
    text = (repo_root / "prompts" / "grader.txt").read_bytes()
    assert text in (block.encode("utf-8"), block[:-1].encode("utf-8"))


def test_t9_5_grader_prompt_with_empty_justification():
    """T9.5: an empty justification leaves the analyst's note empty (SPEC 11.1)."""
    rendered = render_grader_prompt("Q", "A", "", "C")
    assert "Analyst's note:\n\n\nCandidate answer:\nC\n" in rendered
