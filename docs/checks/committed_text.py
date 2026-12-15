"""Data check of 2026-12-15: no repository file holds FinanceBench question or answer text.

A check of the data, not part of the pipeline. For each of the 150 questions it looks in every
file given for the question's text, any 6-word run of the question, any 6-word run of its
reference answer, and the whole reference answer when it has at least 8 characters. Texts are
compared in lower case with runs of whitespace made one space. It prints ids, paths and counts
only, never a question or an answer. TESTING T22.4 runs the same check on the committed files
outside `results/`.

Run from the repository root (the question file is untrusted input, so Python runs isolated):

    uv run --no-project --python 3.13 python -I docs/checks/committed_text.py \
        data/financebench/financebench_merged.jsonl $(git ls-files)
"""

import json
import re
import sys
from pathlib import Path

RUN = 6
MIN_ANSWER_CHARS = 8


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def runs(text: str, k: int = RUN) -> set[str]:
    words = norm(text).split(" ")
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def main(dataset: Path, paths: list[Path]) -> None:
    rows = [json.loads(line) for line in dataset.read_text("utf-8").splitlines() if line.strip()]
    files: dict[str, str] = {}
    for p in paths:
        try:
            files[str(p)] = norm(p.read_text("utf-8"))
        except UnicodeDecodeError:
            continue
    file_runs = {p: runs(t) for p, t in files.items()}
    found: dict[str, list[list[str]]] = {
        "question_text": [],
        "question_6_word_run": [],
        "answer_6_word_run": [],
        "answer_text_8_chars_or_more": [],
    }
    for r in rows:
        qid, question, answer = r["financebench_id"], norm(r["question"]), norm(r["answer"])
        q_runs, a_runs = runs(r["question"]), runs(r["answer"])
        for p, text in files.items():
            if question in text:
                found["question_text"].append([qid, p])
            if q_runs & file_runs[p]:
                found["question_6_word_run"].append([qid, p])
            if a_runs & file_runs[p]:
                found["answer_6_word_run"].append([qid, p])
            if len(answer) >= MIN_ANSWER_CHARS and answer in text:
                found["answer_text_8_chars_or_more"].append([qid, p])
    report = {"questions": len(rows), "files_read": len(files), **found}
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), [Path(a) for a in sys.argv[2:]])
