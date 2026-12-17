"""Collecting the runs into results/answers/ (SPEC 16, 23.1).

`collect` reads the setting's packet in `results/packets/`, its
`data/runs/<setting>/prompts.jsonl` and the files of a GPU session, makes the checks of
SPEC 16, and only then writes the answer rows and the meta of the run.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path

from filings.answer import citations, final_answer, is_declined, passage_count, visible_answer
from filings.backoff import utc_now
from filings.files import read_jsonl, sha256_bytes, write_json, write_jsonl
from filings.freeze import dev_info, gate
from filings.meta import run_meta

log = logging.getLogger(__name__)

SETTINGS = ("single", "shared", "dev")

# SPEC 10.1, the rule for reading the clock files and gpu.csv.
_UNIT_SUFFIX = re.compile(r"(?P<name>.*) \[(?P<unit>[^\]]*)\]")
_NUMBER = re.compile(r"[0-9]+(\.[0-9]+)?")


def check_prompt_hashes(runs: dict[str, dict[str, str]]) -> None:
    """Every run has each question, with the same prompt SHA-256 (SPEC 16, T16.1).

    `runs` maps each run to its question ids and their prompt SHA-256. The ids of all the
    runs together are taken in sorted order; ValueError comes at the first fault.
    """
    names = list(runs)
    ids = sorted({qid for hashes in runs.values() for qid in hashes})
    for qid in ids:
        for name in names:
            if qid not in runs[name]:
                raise ValueError(f"{qid}: run {name} has no row for this question")
        first = names[0]
        for name in names[1:]:
            if runs[name][qid] != runs[first][qid]:
                raise ValueError(
                    f"{qid}: the prompt SHA-256 of run {name}, {runs[name][qid]}, differs from "
                    f"that of run {first}, {runs[first][qid]}"
                )


# --- nvidia-smi files (SPEC 10.1, 16) ----------------------------------------------------


def _value(text: str, unit: str | None) -> int | float | str:
    """A value by the rule of SPEC 10.1: its unit dropped, then a number parsed if it is one."""
    if unit is not None:
        text = text.removesuffix(f" {unit}")
    if _NUMBER.fullmatch(text):
        return float(text) if "." in text else int(text)
    return text


def read_nvidia_csv(text: str, where: str) -> list[dict]:
    """The lines under the header of an nvidia-smi CSV, each a dict of name → value, by the
    rule of SPEC 10.1. `where` names the file in errors."""
    lines = [line for line in text.split("\n") if line.strip()]
    if not lines:
        raise ValueError(f"{where} has no header line")
    names: list[str] = []
    units: list[str | None] = []
    for field in lines[0].split(", "):
        match = _UNIT_SUFFIX.fullmatch(field)
        name, unit = (match["name"], match["unit"]) if match else (field, None)
        names.append("clocks.sm" if name == "clocks.current.sm" else name)
        units.append(unit)
    rows = []
    for number, line in enumerate(lines[1:], start=2):
        values = line.split(", ")
        if len(values) != len(names):
            raise ValueError(
                f"{where}, line {number}: {len(values)} values under a header of {len(names)}"
            )
        rows.append(
            {name: _value(v, unit) for name, unit, v in zip(names, units, values, strict=True)}
        )
    return rows


def read_clock_file(path: Path, where: str) -> dict:
    """A clock file of SPEC 10.1: the header, then one line."""
    rows = read_nvidia_csv(path.read_text(encoding="utf-8"), where)
    if len(rows) != 1:
        raise ValueError(f"{where} has {len(rows)} lines under its header, not 1 (SPEC 10.1)")
    return rows[0]


def _numbers(busy: list[tuple[int, dict]], name: str, where: str) -> list[int | float]:
    values = []
    for number, row in busy:
        value = row.get(name)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"{where}, line {number}: {name} is {value!r}, not a number")
        values.append(value)
    return values


def gpu_samples(rows: list[dict], where: str) -> dict:
    """`gpu_samples` of SPEC 16, over the busy lines: those whose utilization.gpu is above 0."""
    busy = []
    for number, row in enumerate(rows, start=2):
        utilization = row.get("utilization.gpu")
        numeric = isinstance(utilization, int | float) and not isinstance(utilization, bool)
        if numeric and utilization > 0:
            busy.append((number, row))
    samples = {
        "n": len(busy),
        "idle_lines": len(rows) - len(busy),
        "utilization_gpu_mean": None,
        "power_draw_mean_w": None,
        "memory_used_max_mib": None,
        "clocks_sm_min_mhz": None,
        "clocks_sm_max_mhz": None,
        "clock_event_reasons": [],
    }
    if not busy:
        return samples
    utilization = _numbers(busy, "utilization.gpu", where)
    power = _numbers(busy, "power.draw", where)
    clocks = _numbers(busy, "clocks.sm", where)
    reasons: list[object] = []
    for _, row in busy:
        if row.get("clocks_event_reasons.active") not in reasons:
            reasons.append(row.get("clocks_event_reasons.active"))
    samples.update(
        utilization_gpu_mean=sum(utilization) / len(utilization),
        power_draw_mean_w=sum(power) / len(power),
        memory_used_max_mib=max(_numbers(busy, "memory.used", where)),
        clocks_sm_min_mhz=min(clocks),
        clocks_sm_max_mhz=max(clocks),
        clock_event_reasons=reasons,
    )
    return samples


# --- Answer rows (SPEC 10.1, 10.3, 16) ---------------------------------------------------


def _seconds_after(sent: float | None, t: float | None) -> float | None:
    return t - sent if sent is not None and t is not None else None


def answer_row(host_row: dict, n_passages: int, reasoning: bool) -> dict:
    """The answer row of SPEC 16 from a line of rows.jsonl. An `answered` row whose visible
    answer is empty, or missing because reasoning was on and no `</think>` came, is
    `no_answer` (SPEC 10.1)."""
    status = host_row["status"]
    visible = None
    if status == "answered":
        visible = visible_answer(host_row["completion"] or "", reasoning)
        if visible is None:
            status = "no_answer"
    final = final_answer(visible) if visible is not None else None
    cited, bad = citations(visible, n_passages) if visible is not None else ([], 0)
    models = host_row["models"] or []
    sent = host_row["sent"]
    return {
        "id": host_row["id"],
        "prompt_sha256": host_row["prompt_sha256"],
        "status": status,
        "reason": host_row["reason"],
        "attempts": host_row["attempts"],
        "visible_answer": visible,
        "final_answer": final,
        "citations": cited,
        "bad_citations": bad,
        "declined": is_declined(final),
        "flags": ["truncated"] if host_row["finish_reason"] == "length" else [],
        "stop_reason": host_row["finish_reason"],
        "refusal_category": None,
        "model": models[0] if len(models) == 1 else None,
        "response_id": None,
        "input_tokens": host_row["prompt_tokens"],
        "output_tokens": host_row["completion_tokens"],
        "cache_write_5m": 0,
        "cache_write_1h": 0,
        "cache_read": 0,
        "ttfa": _seconds_after(sent, host_row["t_first_answer"]),
        "total": _seconds_after(sent, host_row["t_end"]),
        "cost_usd": None,
    }


def wall_seconds(host_rows: list[dict]) -> float | None:
    """The span of SPEC 12.6 in clock seconds: the largest `t_end` of the lines of rows.jsonl
    less their smallest `sent`, each over the lines where it is not null; None when no line
    has a `sent` or none has a `t_end` (SPEC 16)."""
    sent = [row["sent"] for row in host_rows if row["sent"] is not None]
    ends = [row["t_end"] for row in host_rows if row["t_end"] is not None]
    if not sent or not ends:
        return None
    return float(max(ends) - min(sent))


def _hashes(rows: list[dict], name: str) -> dict[str, str]:
    """Question id → prompt SHA-256; ValueError, naming the run, for an id given twice."""
    hashes: dict[str, str] = {}
    for row in rows:
        if row["id"] in hashes:
            raise ValueError(f"{row['id']}: run {name} has more than one row for this question")
        hashes[row["id"]] = row["prompt_sha256"]
    return hashes


# --- collect ------------------------------------------------------------------------------


def collect(setting: str, run: str, repo: Path, *, now=utc_now) -> None:
    """Checks the files of a GPU run against its packet and prompts, then writes
    `results/answers/<setting>/<run>.jsonl` and `<run>-meta.json` (SPEC 16)."""
    started = now()
    repo = Path(repo)
    # SPEC 14: the gate first, for the collected meta; the development set needs none.
    info = dev_info(repo) if setting == "dev" else gate(repo)

    packet_rel = f"results/packets/{setting}.json"
    packet_bytes = (repo / packet_rel).read_bytes()
    packet = json.loads(packet_bytes.decode("utf-8"))
    prompts_rel = f"data/runs/{setting}/prompts.jsonl"
    prompts_bytes = (repo / prompts_rel).read_bytes()
    if sha256_bytes(prompts_bytes) != packet["prompts_sha256"]:
        raise ValueError(
            f"run {run}: {prompts_rel} has SHA-256 {sha256_bytes(prompts_bytes)}, not the "
            f"prompts_sha256 {packet['prompts_sha256']} of {packet_rel}"
        )
    prompts = read_jsonl(repo / prompts_rel)

    run_dir = repo / "data" / "runs" / setting / run
    host_rows = read_jsonl(run_dir / "rows.jsonl")
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    if meta["packet_sha256"] != sha256_bytes(packet_bytes):
        raise ValueError(
            f"run {run}: its meta.json has packet_sha256 {meta['packet_sha256']}, but "
            f"{packet_rel} has SHA-256 {sha256_bytes(packet_bytes)}: the run was made with "
            "another packet"
        )

    # SPEC 16: every run of the setting has a row for each question of prompts.jsonl, with
    # the same prompt SHA-256; the runs already collected are checked with this one.
    runs = {prompts_rel: _hashes(prompts, prompts_rel), run: _hashes(host_rows, run)}
    answers_dir = repo / "results" / "answers" / setting
    for path in sorted(answers_dir.glob("*.jsonl")):
        if path.stem != run:
            runs[path.stem] = _hashes(read_jsonl(path), path.stem)
    check_prompt_hashes(runs)

    reasoning = meta["run_config"]["reasoning"]
    by_id = {row["id"]: row for row in host_rows}
    rows = [
        answer_row(by_id[prompt["id"]], passage_count(prompt["prompt"]), reasoning)
        for prompt in prompts
    ]

    runs_dir = repo / "data" / "runs"
    gpu_rel = f"data/runs/{setting}/{run}/gpu.csv"
    gpu_rows = read_nvidia_csv((run_dir / "gpu.csv").read_text(encoding="utf-8"), gpu_rel)
    collected_meta = dict(meta)
    collected_meta["gpu_clocks"] = {
        side: read_clock_file(runs_dir / f"clocks-{side}.csv", f"data/runs/clocks-{side}.csv")
        for side in ("before", "after")
    }
    collected_meta["gpu_samples"] = gpu_samples(gpu_rows, gpu_rel)
    collected_meta["wall_seconds"] = wall_seconds(host_rows)
    command = ["filings.collect", "--setting", setting, "--run", run]
    collected_meta["collected"] = run_meta(command, info, started, now())

    write_jsonl(answers_dir / f"{run}.jsonl", rows)
    write_json(answers_dir / f"{run}-meta.json", collected_meta)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    log.info(
        "collected %s/%s: %d rows (%s)",
        setting,
        run,
        len(rows),
        ", ".join(f"{status} {n}" for status, n in sorted(counts.items())),
    )


def main(argv: list[str] | None = None) -> int:
    """`python -m filings.collect --setting <setting> --run <run>` (SPEC 16)."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.collect",
        description="Check a GPU run against its packet and prompts, then write its answer "
        "rows and meta (SPEC 16).",
    )
    parser.add_argument("--setting", required=True, choices=SETTINGS)
    parser.add_argument("--run", required=True)
    args = parser.parse_args(argv)
    collect(args.setting, args.run, Path.cwd())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
