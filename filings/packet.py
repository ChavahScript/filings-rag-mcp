"""The run packets (SPEC 14, 23.1).

A packet pins what `hostrun` reads on the GPU host: `prompts.jsonl` and the seven files below
(six for the development set, before the freeze). `hostrun` stops before any request unless
they hash as the packet says.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from filings.files import read_jsonl, sha256_bytes, sha256_file, write_json
from filings.freeze import FREEZE_REL, dev_info, gate

log = logging.getLogger(__name__)

SETTINGS = ("single", "shared", "dev")

# SPEC 14: every file that hostrun imports or reads on the host apart from prompts.jsonl.
PACKET_FILES = (
    "config/eval.toml",
    "config/freeze.json",
    "filings/__init__.py",
    "filings/backoff.py",
    "filings/config.py",
    "filings/hostrun.py",
    "pins/nemotron-nano-9b-v2-fp8.sha256",
)


def packet_files(setting: str) -> tuple[str, ...]:
    """The packet's files: without config/freeze.json for the development set (SPEC 14)."""
    if setting == "dev":
        return tuple(rel for rel in PACKET_FILES if rel != FREEZE_REL)
    return PACKET_FILES


def write_packet(setting: str, repo: Path) -> dict:
    """Writes `data/runs/<setting>/packet.json` and its copy `results/packets/<setting>.json`
    (SPEC 14), and returns the packet. The test set passes the gate first."""
    if setting not in SETTINGS:
        raise ValueError(f"unknown setting {setting!r}: one of {', '.join(SETTINGS)}")
    repo = Path(repo)
    info = dev_info(repo) if setting == "dev" else gate(repo)

    prompts = repo / "data" / "runs" / setting / "prompts.jsonl"
    packet = {
        "setting": setting,
        "commit": info.head,
        "freeze_commit": info.freeze_commit,
        "freeze_sha256": info.freeze_sha256,
        "amendments": list(info.amendments),
        "prompts_sha256": sha256_bytes(prompts.read_bytes()),
        "n_prompts": len(read_jsonl(prompts)),
        "files": {rel: sha256_file(repo / rel) for rel in packet_files(setting)},
    }
    write_json(repo / "data" / "runs" / setting / "packet.json", packet)
    write_json(repo / "results" / "packets" / f"{setting}.json", packet)
    log.info(
        "wrote data/runs/%s/packet.json and results/packets/%s.json: %d prompts, commit %s",
        setting,
        setting,
        packet["n_prompts"],
        packet["commit"],
    )
    return packet


def main(argv: list[str] | None = None) -> int:
    """`python -m filings.packet --setting <setting>`, from the repository root."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        prog="python -m filings.packet",
        description="Write the run packet of a setting (SPEC 14).",
    )
    parser.add_argument("--setting", required=True, choices=SETTINGS)
    args = parser.parse_args(argv)
    write_packet(args.setting, Path.cwd())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
