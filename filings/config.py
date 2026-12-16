"""The evaluation settings of config/eval.toml (SPEC 23.1, 23.3).

Standard library only (T10.11).
"""

from __future__ import annotations

import tomllib
from pathlib import Path

REPEAT_SUFFIX = "-repeat"  # a repeat of a failed main run (SPEC 13)


def load_eval(path: Path = Path("config/eval.toml")) -> dict:
    """The parsed file (SPEC 23.3)."""
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))


def run_config(eval_cfg: dict, run_name: str) -> dict:
    """The run dict of SPEC 23.1, from `[runs.<run_name>]` and its engine's table.

    A name ending in `-repeat` takes the table of the name without the suffix and keeps
    the suffix in `name`. The table's `label` is left out.
    """
    table_name = run_name.removesuffix(REPEAT_SUFFIX)
    runs = eval_cfg.get("runs", {})
    if table_name not in runs:
        raise KeyError(f"no run {run_name!r} in [runs] of config/eval.toml")
    table = runs[table_name]
    engine = table["engine"]
    if engine == "vllm":
        vllm = eval_cfg["vllm"]
        system = table["system"]
        top_p = table.get("top_p")
        return {
            "name": run_name,
            "engine": "vllm",
            "model": vllm["served_model"],
            "max_tokens": int(table["max_tokens"]),
            "concurrency": int(vllm["concurrency"]),
            "max_attempts": int(vllm["max_attempts"]),
            "system": system,
            "reasoning": system == "/think",
            "temperature": float(table["temperature"]),
            "top_p": None if top_p is None else float(top_p),
            "seed": int(table["seed"]),
            "max_model_len": int(vllm["max_model_len"]),
            "base_url": vllm["base_url"],
        }
    if engine == "claude":
        claude = eval_cfg["claude"]
        return {
            "name": run_name,
            "engine": "claude",
            "model": table["model"],
            "max_tokens": int(table["max_tokens"]),
            "concurrency": int(claude["concurrency"]),
            "max_attempts": int(claude["max_attempts"]),
            "effort": table["effort"],
        }
    raise ValueError(f"run {run_name!r}: unknown engine {engine!r} in config/eval.toml")
