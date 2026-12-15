"""The evaluation settings of config/eval.toml (SPEC 23.1, 23.3).

Standard library only (T10.11).
"""

from __future__ import annotations

from pathlib import Path


def load_eval(path: Path = Path("config/eval.toml")) -> dict:
    raise NotImplementedError


def run_config(eval_cfg: dict, run_name: str) -> dict:
    raise NotImplementedError
