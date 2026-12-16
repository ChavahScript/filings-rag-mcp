"""The numbers block of README (SPEC 17, 23.1).

The block between the marker lines comes from `results/summary.json` and from nothing else.
This command does not call the gate: it reads only README and the summary.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

BEGIN = "<!-- results:begin -->"
END = "<!-- results:end -->"

NO_RESULTS = "No results yet."
X = "[X]"
TABLE_HEADER = (
    "| Run | Configuration | Accuracy [95 % interval] | Citations correct "
    "| Total time p50 / p90 | Cost per 1,000 questions |"
)
TABLE_RULE = "|---|---|---|---|---|---|"
# SPEC 11.3: the sentence that follows the numeric checker's while no blind labels exist.
NOT_VALIDATED = (
    "The grader was checked against the deterministic numeric checker on the 52 "
    "single-number questions only. The planned blind check of answers by a person was not "
    "done, so the grader is not validated on the other questions."
)
LAST_LINE = (
    "Times are taken where each engine runs: Nemotron's on the GPU host, Claude's from the "
    "Mac over the internet (SPEC 12.4). Costs: Claude's at list price, including retried "
    "attempts; Nemotron's from GPU hours (SPEC 12.6)."
)
RETRIEVAL_SETTINGS = ("single", "shared")

# --- Reading figures: a figure that is null or missing makes its place [X] (SPEC 17) -------


def _get(obj: object, *keys: str) -> object:
    """The value under `keys`, or None when a key is missing on the way."""
    for key in keys:
        if not isinstance(obj, dict) or key not in obj:
            return None
        obj = obj[key]
    return obj


def _pair(value: object) -> tuple[object, object] | None:
    """An interval [lo, hi] with both bounds, or None."""
    if not isinstance(value, list | tuple) or len(value) != 2:
        return None
    if value[0] is None or value[1] is None:
        return None
    return value[0], value[1]


def _present(*values: object) -> bool:
    return all(value is not None for value in values)


# --- Formats (SPEC 17) -------------------------------------------------------------------


def _fraction(x: float) -> str:
    return format(100 * x, ".1f") + " %"


def _interval(lo: float, hi: float) -> str:
    return "[" + format(100 * lo, ".1f") + ", " + format(100 * hi, ".1f") + "]"


def _run_cell(run: object) -> str:
    setting, name = _get(run, "setting"), _get(run, "run")
    return f"`{setting}/{name}`" if _present(setting, name) else X


def _label_cell(run: object) -> str:
    label = _get(run, "label")
    return str(label) if label is not None else X


def _accuracy_cell(run: object) -> str:
    value = _get(run, "accuracy", "value")
    ci95 = _pair(_get(run, "accuracy", "ci95"))
    correct, n = _get(run, "accuracy", "correct"), _get(run, "accuracy", "n")
    if not _present(value, ci95, correct, n):
        return X
    return f"{_fraction(value)} {_interval(*ci95)}, {correct} of {n}"


def _citations_cell(run: object) -> str:
    value, n = _get(run, "citation_correct", "value"), _get(run, "citation_correct", "n")
    return f"{_fraction(value)} of {n}" if _present(value, n) else X


def _time_cell(run: object) -> str:
    p50, p90 = _get(run, "latency_s", "total_p50"), _get(run, "latency_s", "total_p90")
    if not _present(p50, p90):
        return X
    return format(p50, ".2f") + " / " + format(p90, ".2f") + " s"


def _cost_cell(run: object) -> str:
    cost = _get(run, "cost_per_1000_usd", "list")
    return "$" + format(cost, ".2f") if cost is not None else X


def _retrieval_figure(x: object) -> str:
    return format(x, ".3f") if x is not None else X


def _agreement(check: object, what: str) -> str:
    """`<agree> of <n> <what> (<value>)`, or [X] (SPEC 17)."""
    agree, n, value = _get(check, "agree"), _get(check, "n"), _get(check, "value")
    if not _present(agree, n, value):
        return X
    return f"{agree} of {n} {what} ({_fraction(value)})"


# --- The block ---------------------------------------------------------------------------


def render_results(summary: dict | None) -> str:
    """The block of SPEC 17, without a final newline; `None`: no summary yet."""
    if summary is None:
        return NO_RESULTS
    paragraphs = []

    verdict_text = _get(summary, "main_comparison", "verdict_text")
    paragraphs.append(
        "**Main comparison.** " + (str(verdict_text) if verdict_text is not None else X)
    )

    rows = [TABLE_HEADER, TABLE_RULE]
    for run in summary.get("runs") or []:
        cells = (
            _run_cell(run),
            _label_cell(run),
            _accuracy_cell(run),
            _citations_cell(run),
            _time_cell(run),
            _cost_cell(run),
        )
        rows.append("| " + " | ".join(cells) + " |")
    paragraphs.append("\n".join(rows))

    retrieval = summary.get("retrieval")
    lines = []
    for setting in RETRIEVAL_SETTINGS:
        if isinstance(retrieval, dict) and setting in retrieval:
            recall = _retrieval_figure(_get(retrieval, setting, "recall_at_10"))
            mrr = _retrieval_figure(_get(retrieval, setting, "mrr_at_10"))
            lines.append(f"Retrieval, `{setting}` setting: page recall@10 {recall}, MRR@10 {mrr}.")
    if lines:
        paragraphs.append("\n".join(lines))

    checks = summary.get("grader_checks")
    numeric = _get(checks, "numeric_agreement")
    grader = (
        "The grader agrees with the numeric checker on "
        + _agreement(numeric, "single-number answers")
        + "."
    )
    blind = _get(checks, "blind_agreement")
    if blind is None:
        grader += " " + NOT_VALIDATED
    else:
        grader += " It agrees with the owner's blind labels on " + _agreement(blind, "items") + "."
    paragraphs.append(grader)

    paragraphs.append(LAST_LINE)
    return "\n\n".join(paragraphs)


# --- The markers -------------------------------------------------------------------------


def _marker_lines(lines: list[str]) -> tuple[int, int]:
    """The indexes of the begin and end lines; ValueError unless there is exactly one of
    each and the end line comes after the begin line (SPEC 17)."""
    begins = [i for i, line in enumerate(lines) if line.removesuffix("\r") == BEGIN]
    ends = [i for i, line in enumerate(lines) if line.removesuffix("\r") == END]
    if len(begins) != 1 or len(ends) != 1 or ends[0] < begins[0]:
        raise ValueError(
            f"README must have exactly one line {BEGIN} and, after it, exactly one line {END}: "
            f"found {len(begins)} begin line(s) and {len(ends)} end line(s)"
            + (", the end line first" if begins and ends and ends[0] < begins[0] else "")
        )
    return begins[0], ends[0]


def replace_block(text: str, block: str) -> str:
    """Everything up to and including the begin line, the block, a newline, and everything
    from the end line on."""
    lines = text.split("\n")
    begin, end = _marker_lines(lines)
    return "\n".join(lines[: begin + 1]) + "\n" + block + "\n" + "\n".join(lines[end:])


def _current_block(text: str) -> str:
    lines = text.split("\n")
    begin, end = _marker_lines(lines)
    return "\n".join(lines[begin + 1 : end])


def _load_summary(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_bytes().decode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    """`--write <path>` or `--check <path>`, with `--summary <path>`: 0 done or equal, 1
    differ (`--check`), 2 wrong markers (SPEC 17)."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.readme",
        description="Write or check the numbers block of README (SPEC 17).",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", type=Path, metavar="PATH", help="write the block into PATH")
    mode.add_argument("--check", type=Path, metavar="PATH", help="check the block of PATH")
    parser.add_argument(
        "--summary",
        type=Path,
        default=Path("results/summary.json"),
        help="the summary to read (default: results/summary.json)",
    )
    args = parser.parse_args(argv)

    readme = args.write if args.write is not None else args.check
    text = readme.read_bytes().decode("utf-8")
    block = render_results(_load_summary(args.summary))
    try:
        new_text = replace_block(text, block)
        current = _current_block(text)
    except ValueError as exc:
        log.error("%s: %s; nothing changed", readme, exc)
        return 2

    if args.check is not None:
        if current == block:
            log.info("%s: the numbers block matches %s", readme, args.summary)
            return 0
        log.error(
            "%s: the numbers block differs from %s; run `python -m filings.readme --write %s`."
            "\nREADME has:\n%s\nThe summary gives:\n%s",
            readme,
            args.summary,
            readme,
            current,
            block,
        )
        return 1

    readme.write_bytes(new_text.encode("utf-8"))
    log.info("%s: wrote the numbers block from %s", readme, args.summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
