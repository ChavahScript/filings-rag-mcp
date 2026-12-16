"""The Claude runs (SPEC 10.2, 15, 16, 23.1).

`python -m filings.run_claude --setting single --run haiku-1 --budget-usd 1` sends the
prompts of `data/runs/<setting>/prompts.jsonl` and writes
`results/answers/<setting>/<run>.jsonl` with `<run>-meta.json`.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
import sys
import time
from collections import Counter
from pathlib import Path

import anthropic

from filings import freeze
from filings.answer import citations, final_answer, is_declined, passage_count
from filings.backoff import utc_now
from filings.budget import Budget, api_lock, body_bytes, open_reservations, request_bound_usd
from filings.claude import ClaudeResult, answer_one, answer_request
from filings.config import load_eval, run_config
from filings.files import read_jsonl, sha256_bytes, write_json, write_jsonl
from filings.meta import run_meta

log = logging.getLogger(__name__)

COMMAND = "filings.run_claude"
LOCK = Path("data/api.lock")  # SPEC 15: taken before any file is read
SETTINGS = ("single", "shared", "dev")


def _answer_row(qid: str, prompt: str, n_passages: int, result: ClaudeResult) -> dict:
    """One answer row of SPEC 16, with exactly its keys. The final answer, the citations and
    whether it is declined are read from the visible answer (SPEC 10.3)."""
    visible = result.visible_answer
    final = None if visible is None else final_answer(visible)
    cited, bad = ([], 0) if visible is None else citations(visible, n_passages)
    flags = [name for name, on in (("truncated", result.truncated), ("cache", result.cache)) if on]
    return {
        "id": qid,
        "prompt_sha256": sha256_bytes(prompt.encode("utf-8")),
        "status": result.status,
        "reason": result.reason,
        "attempts": result.attempts,
        "visible_answer": visible,
        "final_answer": final,
        "citations": cited,
        "bad_citations": bad,
        "declined": is_declined(final),
        "flags": flags,
        "stop_reason": result.stop_reason,
        "refusal_category": result.refusal_category,
        "model": result.model,
        "response_id": result.response_id,
        "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens,
        "cache_write_5m": result.usage.cache_write_5m,
        "cache_write_1h": result.usage.cache_write_1h,
        "cache_read": result.usage.cache_read,
        "ttfa": result.ttfa,
        "total": result.total,
        "cost_usd": result.cost_usd,
    }


async def run_prompts(
    prompts: list[tuple[str, str]],
    run: dict,
    client,
    budget: Budget,
    *,
    setting: str,
    clock=time.monotonic,
    now=utc_now,
    sleep=asyncio.sleep,
    rand=random.random,
    concurrency: int = 8,
) -> tuple[list[dict], dict]:
    """Sends each (id, prompt) with `answer_one` and returns its answer rows, in order, and
    the flags of the run's meta (SPEC 15, 16, 23.1).

    The requests are started in prompt order, with at most `concurrency` in flight, so their
    first attempts are reserved in that order. Each is reserved at the bound of its body's
    bytes under `<setting>/<run>/<id>`. Once the budget has refused a reservation, it refuses
    every later one: those requests are `not_run`, with the reason `budget`.
    """
    if concurrency < 1:
        raise ValueError(f"concurrency must be at least 1, not {concurrency}")
    # n of each prompt (SPEC 10.3), counted before any request is sent: a prompt whose
    # passage headers are out of order raises ValueError here.
    passages = [passage_count(prompt) for _, prompt in prompts]
    results: list[ClaudeResult | None] = [None] * len(prompts)
    slots = asyncio.Semaphore(concurrency)

    async def send(index: int, qid: str, prompt: str) -> None:
        key = f"{setting}/{run['name']}/{qid}"
        try:
            body = answer_request(run["model"], run["effort"], prompt, run["max_tokens"])
            result = await answer_one(
                client,
                body,
                clock=clock,
                now=now,
                sleep=sleep,
                rand=rand,
                max_attempts=run["max_attempts"],
                budget=budget,
                key=key,
                bound_usd=request_bound_usd(run["model"], body_bytes(body), run["max_tokens"]),
            )
        finally:
            slots.release()
        results[index] = result
        log.info("%s: %s, attempts sent: %d", key, result.status, result.attempts)

    async with asyncio.TaskGroup() as group:
        for index, (qid, prompt) in enumerate(prompts):
            await slots.acquire()
            group.create_task(send(index, qid, prompt))

    rows = [
        _answer_row(qid, prompt, n_passages, result)
        for (qid, prompt), n_passages, result in zip(prompts, passages, results, strict=True)
    ]
    return rows, {"budget_stopped": budget.stopped}


async def _send_all(
    prompts: list[tuple[str, str]], run: dict, budget: Budget, setting: str
) -> tuple[list[dict], dict]:
    """`run_prompts` with the SDK's client, which finds the credentials itself (SPEC 10.2)."""
    async with anthropic.AsyncAnthropic(max_retries=0) as client:
        return await run_prompts(
            prompts, run, client, budget, setting=setting, concurrency=run["concurrency"]
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m filings.run_claude",
        description="Send a setting's prompts to a Claude run and write its answer rows.",
    )
    parser.add_argument("--setting", required=True, choices=SETTINGS)
    parser.add_argument(
        "--run", required=True, help="a Claude run of config/eval.toml, or its -repeat"
    )
    parser.add_argument("--budget-usd", required=True, type=float, help="the spending limit L")
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = _parser().parse_args(argv)
    command = [COMMAND, *(sys.argv[1:] if argv is None else argv)]
    # SPEC 15: the lock comes right after the arguments, before the gate and any file.
    with api_lock(LOCK):
        repo = Path(".")
        gate = freeze.dev_info(repo) if args.setting == "dev" else freeze.gate(repo)
        started = utc_now()
        eval_cfg = load_eval()
        run = run_config(eval_cfg, args.run)
        if run["engine"] != "claude":
            raise ValueError(f"--run {args.run} is not a Claude run of config/eval.toml")
        prompts_path = Path("data/runs") / args.setting / "prompts.jsonl"
        prompts = [(row["id"], row["prompt"]) for row in read_jsonl(prompts_path)]

        ledger = Path(eval_cfg["budget"]["ledger"])
        for line in open_reservations(ledger):
            log.warning(
                "%s: the reservation of %s by %r at %s, %s USD, is not settled",
                ledger,
                line["key"],
                line["command"],
                line["time"],
                line["usd"],
            )
        budget = Budget(args.budget_usd, ledger, COMMAND, float(eval_cfg["budget"]["cap_usd"]))
        log.info(
            "%s/%s: %d prompts; ledger total %s USD, limit %s USD",
            args.setting,
            args.run,
            len(prompts),
            budget.start_total,
            budget.limit,
        )

        rows, flags = asyncio.run(_send_all(prompts, run, budget, args.setting))
        ended = utc_now()

        out_dir = Path("results/answers") / args.setting
        write_jsonl(out_dir / f"{args.run}.jsonl", rows)
        meta = run_meta(
            command,
            gate,
            started,
            ended,
            setting=args.setting,
            run=args.run,
            run_config=run,
            budget_usd=args.budget_usd,
            ledger_total_start=budget.start_total,
            budget_stopped=flags["budget_stopped"],
        )
        write_json(out_dir / f"{args.run}-meta.json", meta)
    counts = Counter(row["status"] for row in rows)
    log.info(
        "%s/%s: %s; wrote %s",
        args.setting,
        args.run,
        ", ".join(f"{status} {count}" for status, count in sorted(counts.items())),
        out_dir / f"{args.run}.jsonl",
    )
    if flags["budget_stopped"]:
        log.warning("%s/%s: the budget stopped the run", args.setting, args.run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
