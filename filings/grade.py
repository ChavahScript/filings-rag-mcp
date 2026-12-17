"""Grading by the grader through the Message Batches API (SPEC 11.1, 11.4, 15, 16, 23.1)."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
import re
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pydantic
from anthropic import Anthropic

from filings.backoff import acall_with_backoff, call_with_backoff, utc_now, utc_text
from filings.blind import blind_draw, read_answer_rows, read_grade_rows
from filings.budget import Budget, api_lock, ledger_total, open_reservations, request_bound_usd
from filings.claude import Usage, claude_failure, grader_request
from filings.config import load_eval
from filings.cost import claude_request_usd
from filings.files import append_jsonl, read_jsonl, write_json, write_jsonl
from filings.freeze import dev_info, gate, load_test_questions
from filings.meta import run_meta
from filings.prompt import render_grader_prompt
from filings.questions import load_dev_questions

if TYPE_CHECKING:
    from filings.questions import Question

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 6  # each API call through the backoff helper (SPEC 23.1)
# Group 1 of SPEC 11.1, step 2: the two runs of the main comparison.
GROUP_1 = (("single", "nemotron-off"), ("single", "haiku-1"))
REPEAT_PREFIX = "r__"
BATCH_FAILURES = ("errored", "canceled", "expired")
_CUSTOM_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_DATE_SUFFIX = re.compile(r"-[0-9]{8}")

REPO = Path(".")
LEDGER = Path("results/spend.jsonl")
GRADES = Path("results/grades")
ANSWERS = Path("results/answers")
DEV_QUESTIONS = Path("dev/questions.jsonl")
DEV_DOCUMENTS = Path("dev/documents.json")


@dataclass(frozen=True)
class Grade:
    label: str
    reason: str


class _GradeText(pydantic.BaseModel):
    """GRADE_SCHEMA of SPEC 11.1: both keys, both strings, the label one of three, no other
    key."""

    model_config = pydantic.ConfigDict(extra="forbid", strict=True)

    label: Literal["correct", "incorrect", "declined"]
    reason: str


def parse_grade(text: str) -> Grade:
    """The grade in the grader's text. A text that fails GRADE_SCHEMA, one that is not JSON
    included, raises pydantic.ValidationError (SPEC 11.1)."""
    parsed = _GradeText.model_validate_json(text)
    return Grade(parsed.label, parsed.reason)


def custom_id(setting: str, run: str, qid: str, repeat: bool = False) -> str:
    """`<setting>__<run>__<id>`, with the prefix `r__` for the grader repeat: letters,
    digits, `_` and `-` only, at most 64 characters (SPEC 11.1)."""
    text = f"{REPEAT_PREFIX if repeat else ''}{setting}__{run}__{qid}"
    if not _CUSTOM_ID.fullmatch(text):
        raise ValueError(
            f"the custom_id {text!r} is not 1 to 64 characters of letters, digits, _ and -"
        )
    return text


def grading_order(
    keys: list[tuple[str, str, str]], seed: int = 20261215
) -> list[tuple[str, str, str]]:
    """The keys sorted, then shuffled by a new `random.Random(seed)` (SPEC 11.1, step 2)."""
    ordered = sorted(keys)
    random.Random(seed).shuffle(ordered)
    return ordered


def grading_groups(
    keys: list[tuple[str, str, str]], seed: int = 20261215
) -> list[list[tuple[str, str, str]]]:
    """Group 1, the rows of single/nemotron-off and single/haiku-1, and group 2, the rest,
    each in `grading_order` (SPEC 11.1, step 2)."""
    first = [key for key in keys if key[:2] in GROUP_1]
    second = [key for key in keys if key[:2] not in GROUP_1]
    return [grading_order(first, seed), grading_order(second, seed)]


@dataclass(frozen=True)
class GradeResult:
    key: tuple[str, str, str]
    label: str
    reason: str | None
    attempts: int
    failures: list[str]
    usage: Usage


_NO_USAGE = Usage(0, 0, 0, 0, 0)


def _add(a: Usage, b: Usage) -> Usage:
    return Usage(
        a.input_tokens + b.input_tokens,
        a.output_tokens + b.output_tokens,
        a.cache_write_5m + b.cache_write_5m,
        a.cache_write_1h + b.cache_write_1h,
        a.cache_read + b.cache_read,
    )


def _tokens(obj, name: str) -> int:
    value = getattr(obj, name, None)
    return int(value) if value else 0


def _usage_of(message) -> Usage:
    """A message's usage (SPEC 10.2, 12.6); cache writes by duration when the split is
    given, else as 5-minute writes."""
    usage = getattr(message, "usage", None)
    if usage is None:
        return _NO_USAGE
    split = getattr(usage, "cache_creation", None)
    if split is not None:
        write_5m = _tokens(split, "ephemeral_5m_input_tokens")
        write_1h = _tokens(split, "ephemeral_1h_input_tokens")
    else:
        write_5m = _tokens(usage, "cache_creation_input_tokens")
        write_1h = 0
    return Usage(
        _tokens(usage, "input_tokens"),
        _tokens(usage, "output_tokens"),
        write_5m,
        write_1h,
        _tokens(usage, "cache_read_input_tokens"),
    )


def _settled_usd(model: str, usage: Usage, *, batch: bool) -> float:
    """An attempt's cost from its usage, at the price of the model the request named; 0 for
    an attempt that reported none (SPEC 12.6, 15)."""
    if usage == _NO_USAGE:
        return 0.0
    return claude_request_usd(
        model,
        usage.input_tokens,
        usage.output_tokens,
        usage.cache_write_5m,
        usage.cache_write_1h,
        usage.cache_read,
        batch=batch,
    )


def _model_matches(model, requested: str) -> bool:
    """The requested id, or that id followed by a date, `-YYYYMMDD` (SPEC 10.2)."""
    if not isinstance(model, str) or not model.startswith(requested):
        return False
    rest = model[len(requested) :]
    return rest == "" or _DATE_SUFFIX.fullmatch(rest) is not None


def _text_of(message) -> str:
    blocks = getattr(message, "content", None) or []
    return "".join(
        getattr(block, "text", "") for block in blocks if getattr(block, "type", None) == "text"
    )


def _judge(message, requested: str) -> tuple[str | None, Grade | None]:
    """The failure of a message, or its grade (SPEC 11.1, step 4)."""
    stop_reason = getattr(message, "stop_reason", None)
    if stop_reason in ("refusal", "max_tokens"):
        return stop_reason, None
    if not _model_matches(getattr(message, "model", None), requested):
        return "model_mismatch", None
    try:
        return None, parse_grade(_text_of(message))
    except pydantic.ValidationError:
        return "schema", None


@dataclass
class _Grading:
    """One grade while it is made: its tries' failures, attempts and summed usage."""

    key: tuple[str, str, str]
    custom_id: str
    params: dict
    bound: float
    attempts: int = 0
    failures: list[str] = field(default_factory=list)
    usage: Usage = _NO_USAGE
    grade: Grade | None = None

    def result(self) -> GradeResult:
        if self.grade is None:
            label, reason = "ungraded", None
        else:
            label, reason = self.grade.label, self.grade.reason
        return GradeResult(self.key, label, reason, self.attempts, list(self.failures), self.usage)


def _gradings(requests: dict, *, repeat: bool, batch: bool) -> dict:
    """Each key's grading, with the bound of its request at the batch or the live price
    (SPEC 15)."""
    gradings = {}
    for key, params in requests.items():
        size = len(json.dumps(params).encode("utf-8"))
        bound = request_bound_usd(params["model"], size, params["max_tokens"], batch=batch)
        gradings[key] = _Grading(key, custom_id(*key, repeat=repeat), params, bound)
    return gradings


@dataclass
class _Batch:
    batch_id: str
    gradings: list[_Grading]
    attempt: int
    created_utc: str


class _BatchGrading:
    """Steps 3 and 4 of SPEC 11.1 for one call of grade_all: the batches in flight, the
    budget's reservations and settlements, and the stop."""

    def __init__(self, client, budget, *, now, sleep, rand, batch_size, poll_seconds, batch_log):
        self.client = client
        self.budget = budget
        self.now = now
        self.sleep = sleep
        self.rand = rand
        self.batch_size = batch_size
        self.poll_seconds = poll_seconds
        self.batch_log = Path(batch_log)
        self.in_flight: list[_Batch] = []
        self.stopped = False

    def _call(self, fn):
        return call_with_backoff(
            fn,
            max_attempts=MAX_ATTEMPTS,
            classify=claude_failure,
            now=self.now,
            sleep=self.sleep,
            rand=self.rand,
        )

    def run_pass(self, gradings: list[_Grading], attempt: int) -> None:
        """Sends a group's first pass (attempt 1) or its retry batch (attempt 2), in order,
        and waits until every batch in flight has ended."""
        queue = deque(gradings)
        while queue and not self.stopped:
            batch = [queue.popleft() for _ in range(min(self.batch_size, len(queue)))]
            if self.budget.fits(sum(grading.bound for grading in batch)):
                self._create(batch, attempt, queue)
            elif self.in_flight:
                queue.extendleft(reversed(batch))  # wait for one to end, then try again
                self._wait_for_one()
            else:
                fitting = self._fitting_prefix(batch)
                queue.extendleft(reversed(batch[fitting:]))  # first in the next batch
                if fitting == 0:
                    self.stopped = True
                    log.warning("the budget stops grading: %s does not fit", batch[0].custom_id)
                else:
                    self._create(batch[:fitting], attempt, queue)
        for grading in queue:  # not sent, as the budget stopped grading
            grading.failures.append("budget")
        while self.in_flight:
            self._wait_for_one()

    def _fitting_prefix(self, batch: list[_Grading]) -> int:
        """The length of the largest prefix of the batch whose bounds fit the budget."""
        total = 0.0
        for n, grading in enumerate(batch):
            if not self.budget.fits(total + grading.bound):
                return n
            total += grading.bound
        return len(batch)

    def _create(self, batch: list[_Grading], attempt: int, queue: deque) -> None:
        """Reserves each request of the batch, then creates the batch."""
        sent = []
        for grading in batch:
            if not self.budget.reserve(f"{grading.custom_id}#{attempt}", grading.bound):
                self.stopped = True
                log.warning("the budget refused the reservation of %s", grading.custom_id)
                queue.extendleft(reversed(batch[len(sent) :]))
                break
            sent.append(grading)
        if not sent:
            return
        requests = [{"custom_id": grading.custom_id, "params": grading.params} for grading in sent]
        created = self._call(lambda: self.client.messages.batches.create(requests=requests))
        created_utc = utc_text(self.now())
        for grading in sent:
            grading.attempts = attempt
        self.in_flight.append(_Batch(created.id, sent, attempt, created_utc))
        log.info("batch %s created: %d requests, attempt %d", created.id, len(sent), attempt)

    def _wait_for_one(self) -> None:
        """Polls the batches in flight every poll_seconds until one has ended, then reads
        and settles its results."""
        while True:
            for batch in list(self.in_flight):
                status = self._call(
                    lambda batch_id=batch.batch_id: self.client.messages.batches.retrieve(batch_id)
                ).processing_status
                if status == "ended":
                    ended_utc = utc_text(self.now())
                    self.in_flight.remove(batch)
                    self._settle(batch, ended_utc)
                    return
            self.sleep(self.poll_seconds)

    def _settle(self, batch: _Batch, ended_utc: str) -> None:
        append_jsonl(
            self.batch_log,
            {
                "batch_id": batch.batch_id,
                "custom_ids": [grading.custom_id for grading in batch.gradings],
                "created_utc": batch.created_utc,
                "ended_utc": ended_utc,
            },
        )
        entries = self._call(lambda: list(self.client.messages.batches.results(batch.batch_id)))
        results = {entry.custom_id: entry.result for entry in entries}
        for grading in batch.gradings:
            result = results.get(grading.custom_id)
            usage, failure, grade = _batch_result(result, grading, batch.batch_id)
            model = grading.params["model"]
            self.budget.settle(
                f"{grading.custom_id}#{batch.attempt}", _settled_usd(model, usage, batch=True)
            )
            grading.usage = _add(grading.usage, usage)
            if failure is None:
                grading.grade = grade
            else:
                grading.failures.append(failure)
        log.info("batch %s ended", batch.batch_id)


def _batch_result(result, grading: _Grading, batch_id: str):
    """(usage, failure, grade) of one entry of a batch's results (SPEC 11.1, step 3)."""
    kind = getattr(result, "type", None)
    if kind == "succeeded":
        failure, grade = _judge(result.message, grading.params["model"])
        return _usage_of(result.message), failure, grade
    if kind in BATCH_FAILURES:
        return _NO_USAGE, kind, None
    log.warning("batch %s gave no result for %s; taken as errored", batch_id, grading.custom_id)
    return _NO_USAGE, "errored", None


def grade_all(
    client,
    requests: dict[tuple[str, str, str], dict],
    budget: Budget,
    *,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
    repeat: bool = False,
    batch_size: int = 100,
    poll_seconds: float = 60.0,
    batch_log: Path = Path("results/grades/batches.jsonl"),
) -> dict[tuple[str, str, str], GradeResult]:
    """Steps 2 to 4 of SPEC 11.1 through the Message Batches API. `requests` maps each key
    to its params; each request is reserved at its bound at the batch price under
    `<custom_id>#1`, or `#2` in the retry batch, before its batch is created, and settled
    from its result (SPEC 15)."""
    if batch_size < 1:
        raise ValueError(f"batch_size must be at least 1, not {batch_size}")
    gradings = _gradings(requests, repeat=repeat, batch=True)
    runner = _BatchGrading(
        client,
        budget,
        now=now,
        sleep=sleep,
        rand=rand,
        batch_size=batch_size,
        poll_seconds=poll_seconds,
        batch_log=batch_log,
    )
    for group in grading_groups(list(gradings)):
        first = [gradings[key] for key in group]
        runner.run_pass(first, 1)
        runner.run_pass([g for g in first if g.grade is None and g.attempts == 1], 2)
    return {key: grading.result() for key, grading in gradings.items()}


class _BudgetStop(Exception):
    """The budget refused an attempt's reservation; not retried (SPEC 15, 23.4)."""


class _LiveStop:
    stopped = False


def _snapshot_usage(stream) -> Usage:
    """The usage a stream reported before it failed, if any (SPEC 15)."""
    try:
        snapshot = stream.current_message_snapshot
    except Exception:
        return _NO_USAGE
    return _usage_of(snapshot)


async def _live_try(
    client, grading: _Grading, budget, stop: _LiveStop, *, now, sleep, rand
) -> None:
    """One try of a live grade, its attempts through acall_with_backoff, each reserved
    under `<custom_id>#<n>`, n counted across both tries, and settled (SPEC 11.1, 15)."""
    if stop.stopped:
        grading.failures.append("budget")
        return
    model = grading.params["model"]

    async def attempt():
        n = grading.attempts + 1
        key = f"{grading.custom_id}#{n}"
        if stop.stopped or not budget.reserve(key, grading.bound):
            stop.stopped = True
            raise _BudgetStop(key)
        grading.attempts = n
        usage = _NO_USAGE
        try:
            async with client.messages.stream(**grading.params) as stream:
                try:
                    message = await stream.get_final_message()
                except Exception:
                    usage = _snapshot_usage(stream)
                    raise
                usage = _usage_of(message)
        finally:
            budget.settle(key, _settled_usd(model, usage, batch=False))
            grading.usage = _add(grading.usage, usage)
        return message

    try:
        message = await acall_with_backoff(
            attempt,
            max_attempts=MAX_ATTEMPTS,
            classify=claude_failure,
            now=now,
            sleep=sleep,
            rand=rand,
        )
    except _BudgetStop:
        grading.failures.append("budget")
        return
    except Exception as exc:
        log.warning("%s failed after its last attempt: %s", grading.custom_id, type(exc).__name__)
        grading.failures.append("errored")
        return
    failure, grade = _judge(message, model)
    if failure is None:
        grading.grade = grade
    else:
        grading.failures.append(failure)


async def grade_live(
    client,
    requests: dict[tuple[str, str, str], dict],
    budget: Budget,
    *,
    now=utc_now,
    sleep=asyncio.sleep,
    rand=random.random,
    repeat: bool = False,
    concurrency: int = 8,
) -> dict[tuple[str, str, str], GradeResult]:
    """The live way of SPEC 11.1: the order, failures and retry of grade_all, each grade
    streamed, at most `concurrency` at a time, each attempt reserved at the live price."""
    if concurrency < 1:
        raise ValueError(f"concurrency must be at least 1, not {concurrency}")
    gradings = _gradings(requests, repeat=repeat, batch=False)
    stop = _LiveStop()
    slots = asyncio.Semaphore(concurrency)

    async def one(grading: _Grading) -> None:
        async with slots:
            await _live_try(client, grading, budget, stop, now=now, sleep=sleep, rand=rand)

    for group in grading_groups(list(gradings)):
        first = [gradings[key] for key in group]
        await asyncio.gather(*(one(grading) for grading in first))
        retry = [g for g in first if g.grade is None and g.failures and g.failures[-1] != "budget"]
        await asyncio.gather(*(one(grading) for grading in retry))
    return {key: grading.result() for key, grading in gradings.items()}


class _SettledSums:
    """The Budget given to grade_all by main, which also sums each request's settled
    amounts, the grade rows' `usd` (SPEC 16)."""

    def __init__(self, budget: Budget) -> None:
        self._budget = budget
        self.usd: dict[str, float] = {}

    def reserve(self, key: str, usd: float) -> bool:
        return self._budget.reserve(key, usd)

    def settle(self, key: str, usd: float) -> None:
        self._budget.settle(key, usd)
        request = key.rpartition("#")[0]
        self.usd[request] = self.usd.get(request, 0.0) + usd

    def fits(self, usd: float) -> bool:
        return self._budget.fits(usd)

    @property
    def stopped(self) -> bool:
        return self._budget.stopped


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m filings.grade",
        description="Grade the answer rows through the Message Batches API (SPEC 11.1).",
    )
    parser.add_argument("--budget-usd", type=float, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--setting", choices=["dev"])
    mode.add_argument("--repeat", action="store_true")
    return parser


def _row_key(row: dict) -> tuple[str, str, str]:
    return (row["setting"], row["run"], row["id"])


def _earlier_rows(path: Path) -> list[dict]:
    return read_jsonl(path) if path.exists() else []


def _answered(setting: str, runs: dict[str, list[dict]]) -> list[tuple[tuple, dict]]:
    """The key and row of each answered row of a setting's runs (SPEC 11.1, step 1)."""
    return [
        ((setting, run, row["id"]), row)
        for run, rows in runs.items()
        for row in rows
        if row["status"] == "answered"
    ]


def _requests(
    rows: list[tuple[tuple, dict]], questions: dict[str, Question], max_tokens: int
) -> dict[tuple[str, str, str], dict]:
    """Each row's params: grader_request of render_grader_prompt of its question, reference
    answer and note, and its visible answer (SPEC 11.1)."""
    requests = {}
    for key, row in rows:
        setting, run, qid = key
        where = ANSWERS / setting / f"{run}.jsonl"
        question = questions.get(qid)
        if question is None:
            raise ValueError(f"{where}: {qid} is not one of the questions")
        visible = row.get("visible_answer")
        if not isinstance(visible, str):
            raise ValueError(f"{where}: the answered row {qid} has no visible answer")
        prompt = render_grader_prompt(
            question.question, question.answer, question.justification or "", visible
        )
        requests[key] = grader_request(prompt, max_tokens)
    return requests


def _grade_row(result: GradeResult, cid: str, usd: float) -> dict:
    """A grade row of SPEC 16."""
    setting, run, qid = result.key
    return {
        "setting": setting,
        "run": run,
        "id": qid,
        "custom_id": cid,
        "label": result.label,
        "reason": result.reason,
        "attempts": result.attempts,
        "failures": list(result.failures),
        "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens,
        "usd": usd,
    }


def main(
    argv: list[str] | None = None,
    *,
    client=None,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
) -> int:
    """`python -m filings.grade --budget-usd L [--setting dev | --repeat]` (SPEC 11.1)."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = _parser().parse_args(argv)
    command = ["filings.grade", *(sys.argv[1:] if argv is None else argv)]
    with api_lock():
        started = now()
        if args.setting != "dev":
            gate(REPO)  # SPEC 14: the gate first, before any other file is opened
        cfg = load_eval()
        if args.setting == "dev":
            questions = load_dev_questions(DEV_QUESTIONS, DEV_DOCUMENTS)
            info = dev_info(REPO)
        else:
            dataset = Path(cfg["sources"]["dataset_file"])
            questions, info = load_test_questions(REPO, dataset)
        by_id = {question.id: question for question in questions}
        max_tokens = int(cfg["grader"]["max_tokens"])
        if args.setting == "dev":
            out, name, earlier = GRADES / "dev", "grader", []
            rows = _answered("dev", read_answer_rows(ANSWERS / "dev"))
        elif args.repeat:
            out, name = GRADES, "grader-repeat"
            earlier = _earlier_rows(out / f"{name}.jsonl")
            done = {_row_key(row) for row in earlier}
            single = read_answer_rows(ANSWERS / "single")
            sample, stand_in = blind_draw(read_grade_rows(GRADES / "grader.jsonl"), single, by_id)
            index = {(run, row["id"]): row for run, run_rows in single.items() for row in run_rows}
            keys = [("single", stand_in[run], qid) for _, run, qid in sample]
            rows = [(key, index.get(key[1:], {})) for key in keys if key not in done]
        else:
            out, name = GRADES, "grader"
            earlier = _earlier_rows(out / f"{name}.jsonl")
            done = {_row_key(row) for row in earlier}
            rows = [
                (key, row)
                for setting in ("single", "shared")
                for key, row in _answered(setting, read_answer_rows(ANSWERS / setting))
                if key not in done
            ]
        requests = _requests(rows, by_id, max_tokens)

        total_start = ledger_total(LEDGER)
        for line in open_reservations(LEDGER):
            log.warning(
                "an open reservation in %s: %s, by %s at %s, %s USD",
                LEDGER,
                line.get("key"),
                line.get("command") or "no command",
                line.get("time"),
                line.get("usd"),
            )
        budget = _SettledSums(
            Budget(limit_usd=args.budget_usd, ledger=LEDGER, command="filings.grade", now=now)
        )
        if client is None and requests:
            client = Anthropic(max_retries=0)
        grader = cfg["grader"]
        results = grade_all(
            client,
            requests,
            budget,
            now=now,
            sleep=sleep,
            rand=rand,
            repeat=args.repeat,
            batch_size=int(grader["batch_size"]),
            poll_seconds=float(grader["poll_seconds"]),
            batch_log=out / "batches.jsonl",
        )
        new_rows = []
        for result in results.values():
            cid = custom_id(*result.key, repeat=args.repeat)
            new_rows.append(_grade_row(result, cid, budget.usd.get(cid, 0.0)))
        write_jsonl(out / f"{name}.jsonl", sorted(earlier + new_rows, key=_row_key))
        stopped = any("budget" in result.failures for result in results.values())
        meta = run_meta(
            command,
            info,
            started,
            now(),
            budget_usd=args.budget_usd,
            ledger_total_start=total_start,
            budget_stopped=stopped,
        )
        write_json(out / f"{name}-meta.json", meta)
        ungraded = sum(result.label == "ungraded" for result in results.values())
        log.info(
            "graded %d rows, %d of them ungraded; wrote %s", len(results), ungraded, out / name
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
