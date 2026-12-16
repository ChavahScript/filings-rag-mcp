"""The retrieval runs and their prompts (SPEC 7, 9, 12.2, 16, 23.1).

For each question, in the order of its question list, `retrieve` searches with the question's
text in the scope of its setting, writes the prompt of the passages it finds, and scores the
pages it finds against the question's gold pages. At its end it writes the run packet.
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from filings.backoff import utc_now
from filings.chunk import parse_chunk_key
from filings.config import load_eval
from filings.db import connect
from filings.embed import Embedder
from filings.files import sha256_bytes, write_json, write_jsonl
from filings.freeze import GateInfo, dev_info, gate, load_test_questions
from filings.meta import run_meta
from filings.metrics import page_recall, reciprocal_rank
from filings.packet import write_packet
from filings.prompt import render_answer_prompt
from filings.questions import Question, load_dev_questions
from filings.search import Scope, hybrid_search

log = logging.getLogger(__name__)

SETTINGS = ("single", "shared", "dev")
MODEL_DIR = Path("models/bge-base-en-v1.5")
DEV_QUESTIONS = "dev/questions.jsonl"
DEV_DOCUMENTS = "dev/documents.json"
RECALL_KS = (1, 3, 5, 10)
# SPEC 16: the lists of a retrieval row, as `recall_at` names them.
LISTS = ("fused", "vector", "fulltext")


def scope_of(setting: str, question: Question) -> Scope:
    """The scope of SPEC 7: the question's own document for `single` and `dev`, the whole
    FinanceBench corpus for `shared`."""
    if setting == "single":
        return Scope("financebench", doc_id=question.doc_id)
    if setting == "shared":
        return Scope("financebench")
    if setting == "dev":
        return Scope("dev", doc_id=question.doc_id)
    raise ValueError(f"unknown setting {setting!r}: one of {', '.join(SETTINGS)}")


def retrieval_row(question: Question, result, prompt_sha256: str) -> dict:
    """A line of `results/retrieval/<setting>.jsonl` (SPEC 16)."""
    return {
        "id": question.id,
        "gold_pages": [[doc_id, page] for doc_id, page in question.gold_pages],
        "vector": [[key, distance] for key, distance in result.vector],
        "fulltext": [[key, rank] for key, rank in result.fts],
        "fused": [[key, score] for key, score in result.fused],
        "prompt_sha256": prompt_sha256,
    }


def _pages(ranked: Sequence[Sequence]) -> list[tuple[str, int]]:
    """The retrieved pages of a ranked chunk list: (doc_id, page) of each chunk, in rank
    order (SPEC 12.2)."""
    pages = []
    for key, _ in ranked:
        doc_id, page, _index = parse_chunk_key(key)
        pages.append((doc_id, page))
    return pages


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def figures(rows: list[dict]) -> dict:
    """R of SPEC 23.1 over retrieval rows: `recall_at_10` and `mrr_at_10` of the fused list,
    `recall_at` of each list at k = 1, 3, 5 and 10 (means over the questions), and `n`."""
    if not rows:
        raise ValueError("retrieval figures need at least one question")
    gold = [[(doc_id, page) for doc_id, page in row["gold_pages"]] for row in rows]
    recall_at = {}
    for name in LISTS:
        pages = [_pages(row[name]) for row in rows]
        recall_at[name] = {
            str(k): _mean([page_recall(p, g, k) for p, g in zip(pages, gold, strict=True)])
            for k in RECALL_KS
        }
    fused = [_pages(row["fused"]) for row in rows]
    mrr = _mean([reciprocal_rank(p, g, 10) for p, g in zip(fused, gold, strict=True)])
    return {
        "recall_at_10": recall_at["fused"]["10"],
        "mrr_at_10": mrr,
        "recall_at": recall_at,
        "n": len(rows),
    }


def retrieval_summary(
    meta: dict, setting: str, questions: list[Question], rows: list[dict]
) -> dict:
    """`results/retrieval/<setting>-summary.json` (SPEC 23.1): overall, and by question and
    document type, each map in sorted order of the types the questions have."""
    if [q.id for q in questions] != [row["id"] for row in rows]:
        raise ValueError("the retrieval rows are not those of the question list, in its order")

    def by(attribute: str) -> dict:
        groups: dict[str, list[dict]] = {}
        for question, row in zip(questions, rows, strict=True):
            groups.setdefault(getattr(question, attribute), []).append(row)
        return {name: figures(groups[name]) for name in sorted(groups)}

    return {
        "meta": meta,
        "setting": setting,
        "overall": figures(rows),
        "by_question_type": by("question_type"),
        "by_doc_type": by("doc_type"),
    }


def load(setting: str, repo: Path) -> tuple[list[Question], GateInfo]:
    """The questions and the GateInfo: behind the gate for the test set (SPEC 14), from
    dev/ without it for the development set (SPEC 21)."""
    if setting == "dev":
        questions = load_dev_questions(repo / DEV_QUESTIONS, repo / DEV_DOCUMENTS)
        return questions, dev_info(repo)
    gate(repo)  # SPEC 14: the gate comes before any other file is opened
    dataset = repo / load_eval(repo / "config/eval.toml")["sources"]["dataset_file"]
    return load_test_questions(repo, dataset)


def main(argv: list[str] | None = None) -> int:
    """`python -m filings.retrieve --setting <setting>`, from the repository root."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.retrieve",
        description="Search for each question, write its prompt and score the pages found "
        "(SPEC 7, 12.2, 16), then write the run packet (SPEC 14).",
    )
    parser.add_argument("--setting", required=True, choices=SETTINGS)
    args = parser.parse_args(argv)
    setting = args.setting
    repo = Path.cwd()
    started = utc_now()

    questions, info = load(setting, repo)
    prompts: list[dict] = []
    rows: list[dict] = []
    embedder = Embedder(MODEL_DIR)
    with connect() as conn:
        for number, question in enumerate(questions, start=1):
            result = hybrid_search(conn, embedder, question.question, scope_of(setting, question))
            prompt = render_answer_prompt(question.question, result.passages)
            prompt_sha256 = sha256_bytes(prompt.encode("utf-8"))
            prompts.append({"id": question.id, "prompt_sha256": prompt_sha256, "prompt": prompt})
            rows.append(retrieval_row(question, result, prompt_sha256))
            if number % 25 == 0:
                log.info("%s: %d of %d questions searched", setting, number, len(questions))

    meta = run_meta(["filings.retrieve", "--setting", setting], info, started, utc_now())
    summary = retrieval_summary(meta, setting, questions, rows)
    write_jsonl(repo / "data" / "runs" / setting / "prompts.jsonl", prompts)
    out = repo / "results" / "retrieval"
    write_jsonl(out / f"{setting}.jsonl", rows)
    write_json(out / f"{setting}-meta.json", meta)
    write_json(out / f"{setting}-summary.json", summary)
    overall = summary["overall"]
    log.info(
        "%s: %d questions, page recall@10 %.3f, MRR@10 %.3f",
        setting,
        overall["n"],
        overall["recall_at_10"],
        overall["mrr_at_10"],
    )
    write_packet(setting, repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
