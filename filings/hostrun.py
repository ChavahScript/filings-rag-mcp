"""The Nemotron runs on the GPU host (SPEC 10.1, 14, 15, 23.1).

Standard library, filings.backoff and filings.config only (T10.11).
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import logging
import os
import platform
import random
import re
import subprocess
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from filings.backoff import RetryAfterError, call_with_backoff, http_failure, utc_now, utc_text
from filings.config import load_eval, run_config

log = logging.getLogger(__name__)

# Paths from the repository root (SPEC 14, 16).
EVAL_TOML = Path("config/eval.toml")
FREEZE_JSON = Path("config/freeze.json")
HOST_RECORD = Path("data/host/host-record.json")
RUNS_DIR = Path("data/runs")
SERVER_LOG = RUNS_DIR / "server.log"

SETTINGS = ("single", "shared", "dev")
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
THINK_END = "</think>"
DRIVER_QUERY = ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"]
# SPEC 16: the start-up lines of the server that go into a run's meta.
SERVER_LINE_MARKS = ("KV cache", "Maximum concurrency")
STARTUP_COMPLETE = "Application startup complete."  # the line that ends the start-up
REQUEST_TIMEOUT_S = 60.0  # /v1/models and /tokenize
STREAM_TIMEOUT_S = 600.0  # the longest wait for one line of a completion

# The keys of a line of rows.jsonl, in the order of SPEC 16.
ROW_KEYS = (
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
)

# SPEC 10.1, the secondary check: each application clock against its default, and the
# event-reason field under either name the driver may print.
APPLICATION_CLOCKS = (
    ("clocks.applications.graphics", "clocks.default_applications.graphics"),
    ("clocks.applications.memory", "clocks.default_applications.memory"),
)
SETTING_FIELDS = (
    "clocks_event_reasons.applications_clocks_setting",
    "clocks_throttle_reasons.applications_clocks_setting",
)

_UNIT_SUFFIX = re.compile(r"(?P<name>.*) \[(?P<unit>[^\]]*)\]")
_NUMBER = re.compile(r"[0-9]+(\.[0-9]+)?")
_PINS_LINE = re.compile(r"(?P<sha256>[0-9a-f]{64}) [ *](?P<name>.+)")
_UTC_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

# What a failed request to the server raises: HTTPError and URLError are OSErrors.
_REQUEST_ERRORS = (OSError, http.client.HTTPException, RetryAfterError)


class PreflightError(RuntimeError):
    """A check before the run failed (SPEC 10.1); the message names what failed."""


class PacketError(RuntimeError):
    """A packet or host file does not hash as it should (SPEC 14); the message names it."""


class _StopLine(RuntimeError):
    """The stop line was reached (SPEC 15, 23.1): nothing more is sent."""


# --- Requests and streams (SPEC 10.1) ----------------------------------------------------


def _messages(run: dict, prompt: str) -> list[dict]:
    """The run's two chat messages: the mode's system message, then the prompt."""
    return [{"role": "system", "content": run["system"]}, {"role": "user", "content": prompt}]


def request_body(run: dict, prompt: str) -> dict:
    """The body of `POST /v1/chat/completions` for one prompt (SPEC 10.1, 23.1)."""
    body = {
        "model": run["model"],
        "messages": _messages(run, prompt),
        "temperature": run["temperature"],
    }
    if run["top_p"] is not None:
        body["top_p"] = run["top_p"]
    body["max_tokens"] = run["max_tokens"]
    body["seed"] = run["seed"]
    body["stream"] = True
    body["stream_options"] = {"include_usage": True}
    return body


@dataclass(frozen=True)
class StreamResult:
    text: str
    finish_reason: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    t_first_token: float | None
    t_first_answer: float | None
    t_end: float | None
    models: tuple[str, ...]


class _AnswerStart:
    """Finds the first answer token of SPEC 12.4 as the content arrives.

    Reasoning off: the first content with non-whitespace text. Reasoning on: the first
    chunk after which the completion so far has `</think>` followed by non-whitespace text.
    """

    def __init__(self, reasoning: bool) -> None:
        self.tag_seen = not reasoning
        self.tail = ""  # the last characters before the new content: a tag may be split

    def started_by(self, content: str) -> bool:
        if self.tag_seen:
            return bool(content.strip())
        window = self.tail + content
        at = window.find(THINK_END)
        if at < 0:
            self.tail = window[-(len(THINK_END) - 1) :]
            return False
        self.tag_seen = True
        return bool(window[at + len(THINK_END) :].strip())


def read_stream(
    lines: Iterable[bytes], reasoning: bool, *, clock: Callable[[], float] = time.monotonic
) -> StreamResult:
    """Reads the server-sent events of one completion (SPEC 10.1, The stream; T10.7).

    `clock()` is read once as each line arrives, empty lines included. The stream ends at
    `data: [DONE]`, which gives the end time; nothing after it is read.
    """
    parts: list[str] = []
    models: list[str] = []
    finish_reason = prompt_tokens = completion_tokens = None
    t_first_token = t_first_answer = t_end = None
    answer = _AnswerStart(reasoning)
    for raw in lines:
        arrived = clock()
        line = raw.decode("utf-8").rstrip("\r\n")
        if not line.startswith("data:"):
            continue  # the empty line after each event
        payload = line.removeprefix("data:").strip()
        if payload == "[DONE]":
            t_end = arrived
            break
        chunk = json.loads(payload)
        model = chunk.get("model")
        if model is not None and model not in models:
            models.append(model)
        usage = chunk.get("usage")
        if usage:
            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")
        choices = chunk.get("choices") or []
        if not choices:
            continue
        choice = choices[0]
        content = (choice.get("delta") or {}).get("content") or ""
        if content:
            parts.append(content)
            if t_first_token is None:
                t_first_token = arrived
            if t_first_answer is None and answer.started_by(content):
                t_first_answer = arrived
        if choice.get("finish_reason") is not None:
            finish_reason = choice["finish_reason"]
    return StreamResult(
        text="".join(parts),
        finish_reason=finish_reason,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        t_first_token=t_first_token,
        t_first_answer=t_first_answer,
        t_end=t_end,
        models=tuple(models),
    )


def _reason(exc: BaseException) -> str:
    """A row's reason for an error: its type, and its status for an HTTPError (SPEC 16)."""
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTPError {exc.code}"
    return type(exc).__name__


def preflight(
    prompts: list[tuple[str, str]],
    run: dict,
    *,
    get_json,
    post_json,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
) -> list[int]:
    """The checks before a run (SPEC 10.1, Before the run); each prompt's token count.

    `/v1/models` must list the run's model before any `/tokenize` request. Each prompt's
    count + the run's max_tokens must fit the server's max_model_len, which must be the
    run's. A failed check raises PreflightError naming the first prompt that fails.
    """

    def request(call):
        return call_with_backoff(
            call,
            max_attempts=run["max_attempts"],
            classify=http_failure,
            now=now,
            sleep=sleep,
            rand=rand,
        )

    try:
        listing = request(lambda: get_json("/v1/models"))
    except _REQUEST_ERRORS as exc:
        raise PreflightError(
            f"GET /v1/models failed ({_reason(exc)}): start the server as SPEC 10.1 gives it"
        ) from exc
    served = [entry.get("id") for entry in listing.get("data", [])]
    if run["model"] not in served:
        raise PreflightError(
            f"/v1/models lists {served}, not {run['model']}: "
            "start the server with the command of SPEC 10.1"
        )

    limit = run["max_model_len"]
    counts: list[int] = []
    for qid, prompt in prompts:
        body = {
            "model": run["model"],
            "messages": _messages(run, prompt),
            "add_generation_prompt": True,
        }
        try:
            answer = request(lambda body=body: post_json("/tokenize", body))
        except _REQUEST_ERRORS as exc:
            raise PreflightError(f"{qid}: POST /tokenize failed ({_reason(exc)})") from exc
        count, max_model_len = answer["count"], answer["max_model_len"]
        if max_model_len != limit:
            raise PreflightError(
                f"{qid}: the server's max_model_len is {max_model_len}, not {limit}: "
                "start the server with the command of SPEC 10.1"
            )
        if count + run["max_tokens"] > limit:
            raise PreflightError(
                f"{qid}: {count} prompt tokens + max_tokens {run['max_tokens']} = "
                f"{count + run['max_tokens']}, above {limit}"
            )
        counts.append(count)
    log.info(
        "preflight: %d prompts fit, the longest %d tokens", len(counts), max(counts, default=0)
    )
    return counts


def _new_row(qid: str, prompt: str) -> dict:
    """A row of rows.jsonl for a request not sent yet (SPEC 16)."""
    row = dict.fromkeys(ROW_KEYS)
    row["id"] = qid
    row["prompt_sha256"] = _sha256_bytes(prompt.encode("utf-8"))
    row["status"] = "not_run"
    row["attempts"] = 0
    row["models"] = []
    return row


def _watch_stop_line(
    lines: Iterable[bytes], clock: Callable[[], float], stop_at: float | None
) -> Iterator[bytes]:
    """The lines of a stream; after each line is read, the stop line is checked (23.1)."""
    for line in lines:
        yield line
        if stop_at is not None and clock() >= stop_at:
            raise _StopLine("the stop line was reached")


def _close(stream) -> None:
    close = getattr(stream, "close", None)
    if callable(close):
        close()


def _request_row(
    qid: str,
    prompt: str,
    run: dict,
    *,
    open_stream,
    clock,
    now,
    sleep,
    rand,
    stop_at: float | None,
) -> dict:
    """Sends one completion, with retries, and returns its row (SPEC 10.1, 16)."""
    row = _new_row(qid, prompt)
    body = request_body(run, prompt)

    def attempt() -> StreamResult:
        sent = clock()
        if stop_at is not None and sent >= stop_at:
            raise _StopLine("the stop line was reached")
        row["attempts"] += 1
        row["sent"] = sent
        stream = open_stream(body)
        lines = _watch_stop_line(stream, clock, stop_at)
        try:
            result = read_stream(lines, run["reasoning"], clock=clock)
        finally:
            lines.close()
            _close(stream)
        if result.t_end is None:
            raise ConnectionError("the stream ended before data: [DONE]")
        return result

    try:
        result = call_with_backoff(
            attempt,
            max_attempts=run["max_attempts"],
            classify=http_failure,
            now=now,
            sleep=sleep,
            rand=rand,
        )
    except _StopLine:
        row["status"], row["reason"] = "not_run", "stop_line"
        return row
    except Exception as exc:
        row["status"], row["reason"] = "error", _reason(exc)
        log.warning("%s: %s after %d attempts", qid, row["reason"], row["attempts"])
        return row

    row["t_first_token"] = result.t_first_token
    row["t_first_answer"] = result.t_first_answer
    row["t_end"] = result.t_end
    row["completion"] = result.text
    row["finish_reason"] = result.finish_reason
    row["prompt_tokens"] = result.prompt_tokens
    row["completion_tokens"] = result.completion_tokens
    row["models"] = list(result.models)
    if any(model != run["model"] for model in result.models):
        # SPEC 10.1: every chunk must name the run's model; such a row is not retried.
        row["status"], row["reason"] = "error", "model_mismatch"
        log.warning("%s: model_mismatch, the chunks name %s", qid, row["models"])
    else:
        row["status"] = "answered"
    return row


def run_requests(
    prompts: list[tuple[str, str]],
    run: dict,
    *,
    get_json,
    post_json,
    open_stream,
    clock=time.monotonic,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
    stop_at: float | None = None,
    concurrency: int = 8,
) -> list[dict]:
    """`preflight`, then the completions in prompt order, at most `concurrency` in flight.

    One row per prompt, in order, with exactly the keys of rows.jsonl (SPEC 16, 23.1).
    Before each request is sent and after each line is read, `clock()` is compared with
    `stop_at`; from the stop line nothing more is sent, the streams in flight are closed,
    and their rows and those never sent are `not_run`, reason `stop_line` (T15.7).
    """
    preflight(prompts, run, get_json=get_json, post_json=post_json, now=now, sleep=sleep, rand=rand)

    def one(item: tuple[str, str]) -> dict:
        qid, prompt = item
        return _request_row(
            qid,
            prompt,
            run,
            open_stream=open_stream,
            clock=clock,
            now=now,
            sleep=sleep,
            rand=rand,
            stop_at=stop_at,
        )

    # The pool takes the prompts in the order they are given (SPEC 10.1: file order).
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        rows = list(pool.map(one, prompts))
    statuses = Counter(row["status"] for row in rows)
    log.info(
        "%d rows: %d answered, %d error, %d not_run",
        len(rows),
        statuses["answered"],
        statuses["error"],
        statuses["not_run"],
    )
    return rows


# --- GPU clocks (SPEC 10.1, GPU clocks) --------------------------------------------------


def _value(text: str, unit: str | None) -> int | float | str:
    """A value by the reading rule of SPEC 10.1: its unit dropped, a number parsed."""
    if unit is not None and text.endswith(f" {unit}"):
        text = text[: -len(unit) - 1]
    if _NUMBER.fullmatch(text):
        return float(text) if "." in text else int(text)
    return text


def _read_nvidia_csv(text: str) -> list[dict]:
    """The lines under the header of an nvidia-smi CSV, by the reading rule of SPEC 10.1."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("an nvidia-smi CSV with no header line")
    names: list[str] = []
    units: list[str | None] = []
    for field in lines[0].split(", "):
        match = _UNIT_SUFFIX.fullmatch(field)
        name, unit = (match["name"], match["unit"]) if match else (field, None)
        names.append("clocks.sm" if name == "clocks.current.sm" else name)
        units.append(unit)
    rows = []
    for line in lines[1:]:
        values = line.split(", ")
        if len(values) != len(names):
            raise ValueError(f"{len(values)} values under a header of {len(names)}: {line!r}")
        rows.append(
            {
                name: _value(value, unit)
                for name, unit, value in zip(names, units, values, strict=True)
            }
        )
    return rows


def clock_lock(csv_text: str) -> list[str]:
    """The fields of a clock file that show an application-clock setting (SPEC 10.1).

    The application graphics and memory clocks against their defaults, then the
    event-reason field under the name the header gives it.
    """
    rows = _read_nvidia_csv(csv_text)
    if len(rows) != 1:
        raise ValueError(f"a clock file has one line under its header, not {len(rows)}")
    values = rows[0]
    missing = [name for pair in APPLICATION_CLOCKS for name in pair if name not in values]
    setting = next((name for name in SETTING_FIELDS if name in values), None)
    if setting is None:
        missing.append(" or ".join(SETTING_FIELDS))
    if missing:
        raise ValueError(f"the clock file lacks {', '.join(missing)}: query [gpu].clock_fields")
    found = [
        applied for applied, default in APPLICATION_CLOCKS if values[applied] != values[default]
    ]
    if values[setting] == "Active":
        found.append(setting)
    return found


def record_clocks(path: Path, *, run_cmd, fields: str) -> list[str]:
    """Writes what nvidia-smi prints for `fields` to `path`; returns its `clock_lock`."""
    output = run_cmd(["nvidia-smi", f"--query-gpu={fields}", "--format=csv"])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(output)
    return clock_lock(output.decode("utf-8"))


# --- The run packet and the host checks (SPEC 14) ----------------------------------------


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    """Read in blocks: a model shard is several GB."""
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _check_hash(path: Path, expected: str, *, shown: str, source: str, fix: str) -> None:
    """PacketError naming `shown` unless the file exists and hashes as `source` says."""
    try:
        actual = _sha256_file(path)
    except FileNotFoundError as exc:
        raise PacketError(f"{shown} is missing, which {source} lists: {fix}") from exc
    if actual != expected:
        raise PacketError(
            f"{shown}: its SHA-256 is {actual}, not {expected} as {source} says: {fix}"
        )


def _shown(path: Path, repo: Path) -> str:
    """A path for a message: from the repository root when it is inside it."""
    try:
        return path.relative_to(repo).as_posix()
    except ValueError:
        return str(path)


def verify_packet(packet: Path, repo: Path) -> dict:
    """PacketError naming the file unless prompts.jsonl, beside the packet, and every file
    the packet lists, from `repo`, hash as it says (SPEC 14, The run packet).

    Returns `{"packet": <the packet>, "sha256": <the SHA-256 of its bytes>}`.
    """
    packet, repo = Path(packet), Path(repo)
    data = packet.read_bytes()
    obj = json.loads(data)
    fix = "copy the repository and data/runs/<setting>/ to the host again (SPEC 10.1)"
    prompts = packet.parent / "prompts.jsonl"
    _check_hash(
        prompts, obj["prompts_sha256"], shown=_shown(prompts, repo), source="the packet", fix=fix
    )
    for rel, expected in obj["files"].items():
        _check_hash(repo / rel, expected, shown=rel, source="the packet", fix=fix)
    return {"packet": obj, "sha256": _sha256_bytes(data)}


def _expand(text: str, home: Path) -> Path:
    """A host path of config/eval.toml or freeze.json, with `~` as `home` (SPEC 23.1)."""
    if text == "~":
        return Path(home)
    if text.startswith("~/"):
        return Path(home) / text[2:]
    return Path(text)


def _check_model_files(pins: Path, model_dir: str, *, home: Path, pins_shown: str) -> None:
    """Host check 2: every file the pins file lists, in the model folder, hashes as listed."""
    try:
        text = pins.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise PacketError(f"{pins_shown} is missing: it lists the model files") from exc
    folder = _expand(model_dir, home)
    fix = "put the model folder back as it was (SPEC 14)"
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        match = _PINS_LINE.fullmatch(line)
        if match is None:
            raise PacketError(f"{pins_shown}, line {number}: not a line that sha256sum prints")
        name = match["name"]
        _check_hash(
            folder / name, match["sha256"], shown=f"{model_dir}/{name}", source=pins_shown, fix=fix
        )


def _pip_freeze(env: str, *, home: Path, run_cmd) -> bytes:
    """What `uv pip freeze` prints for the vLLM environment `env` (SPEC 14, 16)."""
    python = _expand(env, home) / "bin" / "python"
    return run_cmd(["uv", "pip", "freeze", "--python", str(python)])


def _vllm_version(pip_freeze: bytes, env: str) -> str:
    """The version on the `vllm==` line of `uv pip freeze` (SPEC 14, 16)."""
    for line in pip_freeze.decode("utf-8").splitlines():
        if line.startswith("vllm=="):
            return line.removeprefix("vllm==").strip()
    raise PacketError(f"the vLLM environment {env}: uv pip freeze prints no vllm== line")


def verify_host(freeze: Path, repo: Path, *, home: Path, run_cmd) -> None:
    """The three host checks of SPEC 14 (Checked on the GPU host), in order.

    PacketError, naming the file or the vLLM environment, unless the pins file hashes as
    `mac_files` says, every model file it lists hashes as listed, and the SHA-256 of
    `uv pip freeze` of the vLLM environment is `host.vllm.pip_freeze_sha256`.
    """
    repo = Path(repo)
    obj = json.loads(Path(freeze).read_text(encoding="utf-8"))
    model, vllm = obj["host"]["model"], obj["host"]["vllm"]
    pins_rel = model["pins"]
    if pins_rel not in obj["mac_files"]:
        raise PacketError(f"{pins_rel} is not in mac_files of {FREEZE_JSON}")
    _check_hash(
        repo / pins_rel,
        obj["mac_files"][pins_rel],
        shown=pins_rel,
        source=f"mac_files of {FREEZE_JSON}",
        fix="the pins file is never amended: restore it from the freeze commit (SPEC 14)",
    )
    _check_model_files(repo / pins_rel, model["dir"], home=home, pins_shown=pins_rel)
    output = _pip_freeze(vllm["env"], home=home, run_cmd=run_cmd)
    actual = _sha256_bytes(output)
    if actual != vllm["pip_freeze_sha256"]:
        raise PacketError(
            f"the vLLM environment {vllm['env']} differs from {FREEZE_JSON}: the SHA-256 of "
            f"uv pip freeze is {actual}, not {vllm['pip_freeze_sha256']}: put the environment "
            "back as it was (SPEC 14)"
        )
    log.info("host checks passed: %s, the model files and the vLLM environment", pins_rel)


def record_host(repo: Path, *, home: Path, run_cmd, now=utc_now) -> dict:
    """The host record of SPEC 14, after host check 2 with `[vllm]` of config/eval.toml."""
    repo = Path(repo)
    vllm = load_eval(repo / EVAL_TOML)["vllm"]
    pins = repo / vllm["model_pins"]
    _check_model_files(pins, vllm["model_dir"], home=home, pins_shown=vllm["model_pins"])
    output = _pip_freeze(vllm["env"], home=home, run_cmd=run_cmd)
    return {
        "recorded_utc": utc_text(now()),
        "pins_sha256": _sha256_file(pins),
        "vllm_version": _vllm_version(output, vllm["env"]),
        "pip_freeze_sha256": _sha256_bytes(output),
    }


# --- One run (SPEC 14, 16, 23.1) ---------------------------------------------------------


def _read_prompts(path: Path) -> list[tuple[str, str]]:
    """The (id, prompt) pairs of prompts.jsonl, in file order (SPEC 16)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [(row["id"], row["prompt"]) for row in map(json.loads, filter(str.strip, lines))]


def _server_lines(server_log: Path) -> list[str]:
    """The server's start-up lines that give the KV-cache size or the concurrency (16).

    Only the lines before the first that contains `Application startup complete.` are
    read, or all of them if none does: the periodic `GPU KV cache usage` lines of the
    running server come after it, and are left out.
    """
    lines = Path(server_log).read_text(encoding="utf-8", errors="replace").splitlines()
    for number, line in enumerate(lines):
        if STARTUP_COMPLETE in line:
            lines = lines[:number]
            break
    return [line for line in lines if any(m in line for m in SERVER_LINE_MARKS)]


def _clock_as_utc(value: float, *, clock, now) -> str:
    """A clock value as a UTC time, by one reading of each clock, rounded to the second:
    the inverse of main's conversion of --stop-at."""
    moment = now() + timedelta(seconds=value - clock())
    return utc_text((moment + timedelta(milliseconds=500)).replace(microsecond=0))


def _machine() -> dict:
    """As filings.meta gives it: no host name, user name or path (SPEC 16)."""
    return {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "cpus": os.cpu_count(),
    }


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def run_setting(
    packet: Path,
    repo: Path,
    run_name: str,
    out_dir: Path,
    *,
    get_json,
    post_json,
    open_stream,
    run_cmd,
    sampler,
    server_log: Path,
    clock=time.monotonic,
    now=utc_now,
    sleep=time.sleep,
    rand=random.random,
    stop_at: float | None = None,
) -> dict:
    """One run of a setting's prompts: rows.jsonl and meta.json in `out_dir` (SPEC 16).

    The packet is checked before anything else. Every path comes from `repo`, `packet`
    and `out_dir`, never from the working folder. The sampler runs from before the
    first request to after the last. Returns the meta.
    """
    packet, repo, out_dir = Path(packet), Path(repo), Path(out_dir)
    checked = verify_packet(packet, repo)
    obj = checked["packet"]
    cfg = load_eval(repo / EVAL_TOML)
    run = run_config(cfg, run_name)
    if run["engine"] != "vllm":
        raise ValueError(f"{run_name} is a {run['engine']} run: hostrun makes the vLLM runs")
    prompts = _read_prompts(packet.parent / "prompts.jsonl")
    stop_at_utc = None if stop_at is None else _clock_as_utc(stop_at, clock=clock, now=now)
    env = cfg["vllm"]["env"]
    pip_freeze = _pip_freeze(env, home=Path.home(), run_cmd=run_cmd)
    vllm_version = _vllm_version(pip_freeze, env)
    driver = run_cmd(DRIVER_QUERY).decode("utf-8").strip()
    server_lines = _server_lines(server_log)

    started = now()
    out_dir.mkdir(parents=True, exist_ok=True)
    stop_sampler = sampler(out_dir / "gpu.csv")
    try:
        rows = run_requests(
            prompts,
            run,
            get_json=get_json,
            post_json=post_json,
            open_stream=open_stream,
            clock=clock,
            now=now,
            sleep=sleep,
            rand=rand,
            stop_at=stop_at,
            concurrency=run["concurrency"],
        )
    finally:
        stop_sampler()
    ended = now()

    command = ["filings.hostrun", "--setting", obj["setting"], "--run", run_name]
    if stop_at_utc is not None:
        command += ["--stop-at", stop_at_utc]
    meta = {
        # The keys of every meta, as filings.meta.run_meta gives them (SPEC 16).
        "command": command,
        "freeze_commit": obj["freeze_commit"],
        "head": obj["commit"],
        "freeze_sha256": obj["freeze_sha256"],
        "amendments": list(obj["amendments"]),
        "started_utc": utc_text(started),
        "ended_utc": utc_text(ended),
        "python": platform.python_version(),
        "packages": {},
        "machine": _machine(),
        # The keys a GPU run adds.
        "setting": obj["setting"],
        "run": run_name,
        "run_config": run,
        "packet_sha256": checked["sha256"],
        "stop_at_utc": stop_at_utc,
        "stopped_at_line": any(row["reason"] == "stop_line" for row in rows),
        "driver": driver,
        "vllm_version": vllm_version,
        "vllm_pip_freeze": pip_freeze.decode("utf-8").splitlines(),
        "vllm_pip_freeze_sha256": _sha256_bytes(pip_freeze),
        "server_command": list(cfg["vllm"]["serve"]),
        "server_lines": server_lines,
    }
    (out_dir / "rows.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    _write_json(out_dir / "meta.json", meta)
    log.info("%s/%s: wrote rows.jsonl and meta.json", obj["setting"], run_name)
    return meta


# --- The command (SPEC 16, 23.1) ---------------------------------------------------------

# A direct opener: the server is on the loopback address, never behind a proxy.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _run_cmd(args: list[str]) -> bytes:
    """The standard output of a command (SPEC 23.1, run_cmd)."""
    return subprocess.run(args, capture_output=True, check=True).stdout


def _json_request(url: str, body: dict) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )


def _not_200(request: urllib.request.Request, response) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        request.full_url, response.status, response.reason, response.headers, None
    )


def _server_io(base_url: str):
    """get_json, post_json and open_stream on the vLLM server (SPEC 23.1, injected I/O)."""

    def call_json(request: urllib.request.Request) -> dict:
        with _OPENER.open(request, timeout=REQUEST_TIMEOUT_S) as response:
            if response.status != 200:
                raise _not_200(request, response)
            return json.loads(response.read())

    def get_json(path: str) -> dict:
        return call_json(urllib.request.Request(base_url + path, method="GET"))

    def post_json(path: str, body: dict) -> dict:
        return call_json(_json_request(base_url + path, body))

    def open_stream(body: dict):
        request = _json_request(base_url + "/v1/chat/completions", body)
        response = _OPENER.open(request, timeout=STREAM_TIMEOUT_S)
        if response.status != 200:
            response.close()
            raise _not_200(request, response)
        return response  # its lines, as bytes with their line ends

    return get_json, post_json, open_stream


def _nvidia_smi_sampler(fields: str):
    """The sampler of run_setting: nvidia-smi writes a line a second into the file."""

    def start(path: Path) -> Callable[[], None]:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("wb")
        try:
            process = subprocess.Popen(
                ["nvidia-smi", f"--query-gpu={fields}", "--format=csv", "-lms", "1000"],
                stdout=handle,
            )
        except BaseException:
            handle.close()
            raise

        def stop() -> None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            handle.close()

        return stop

    return start


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m filings.hostrun",
        description="The Nemotron runs and the host checks on the GPU host (SPEC 10.1, 14).",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--record-host",
        action="store_true",
        help=f"check the model files against the pins file and write {HOST_RECORD}",
    )
    action.add_argument(
        "--verify-host", action="store_true", help=f"the three host checks of {FREEZE_JSON}"
    )
    action.add_argument(
        "--clocks",
        type=Path,
        metavar="PATH",
        help="write the GPU clocks to PATH; exit with 3 on an application-clock setting",
    )
    action.add_argument(
        "--setting", choices=SETTINGS, help="run the prompts of data/runs/SETTING/ (with --run)"
    )
    parser.add_argument("--run", help="a vLLM run of config/eval.toml, such as nemotron-off")
    parser.add_argument("--stop-at", metavar="YYYY-MM-DDTHH:MM:SSZ", help="the stop line (UTC)")
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = _parser()
    args = parser.parse_args(argv)
    if args.setting is None and (args.run is not None or args.stop_at is not None):
        parser.error("--run and --stop-at go with --setting")
    if args.setting is not None and args.run is None:
        parser.error("--setting needs --run")
    stop_moment = None
    if args.stop_at is not None:
        if not _UTC_TEXT.fullmatch(args.stop_at):
            parser.error("--stop-at takes a UTC time YYYY-MM-DDTHH:MM:SSZ")
        try:
            stop_moment = datetime.strptime(args.stop_at, UTC_FORMAT).replace(tzinfo=UTC)
        except ValueError:
            parser.error(f"--stop-at {args.stop_at} is not a valid time")

    repo = Path.cwd()
    home = Path.home()
    if args.record_host:
        record = record_host(repo, home=home, run_cmd=_run_cmd)
        _write_json(repo / HOST_RECORD, record)
        log.info("wrote %s", HOST_RECORD)
        return 0
    if args.verify_host:
        verify_host(repo / FREEZE_JSON, repo, home=home, run_cmd=_run_cmd)
        return 0

    cfg = load_eval(repo / EVAL_TOML)
    if args.clocks is not None:
        found = record_clocks(args.clocks, run_cmd=_run_cmd, fields=cfg["gpu"]["clock_fields"])
        if found:
            log.error("application-clock setting found: %s", ", ".join(found))
            return 3
        log.info("wrote %s: no application-clock setting", args.clocks)
        return 0

    stop_at = None
    if stop_moment is not None:
        # One reading of each clock (SPEC 23.1, the stop line).
        stop_at = time.monotonic() + (stop_moment - utc_now()).total_seconds()
    setting_dir = repo / RUNS_DIR / args.setting
    get_json, post_json, open_stream = _server_io(cfg["vllm"]["base_url"])
    run_setting(
        setting_dir / "packet.json",
        repo,
        args.run,
        setting_dir / args.run,
        get_json=get_json,
        post_json=post_json,
        open_stream=open_stream,
        run_cmd=_run_cmd,
        sampler=_nvidia_smi_sampler(cfg["vllm"]["sample_fields"]),
        server_log=repo / SERVER_LOG,
        stop_at=stop_at,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
