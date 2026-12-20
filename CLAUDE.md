# Rules for coding agents in this repository

Read this file first. Then read the parts of [docs/SPEC.md](docs/SPEC.md) and [docs/TESTING.md](docs/TESTING.md) that your task names. How the work is split between sessions is in [docs/AGENT-WORKFLOW.md](docs/AGENT-WORKFLOW.md).

## 1. The specification is the law

- **What decides.** `docs/SPEC.md` says what every module and command must do. `docs/TESTING.md` says what is checked and what must come out. Cite the section in code and tests where it helps a reader.
- **Disagreements.** If code and specification disagree, find out which is wrong. If it is the specification, change it in the same commit and say why. Section numbers never change.
- **Tests.** Never change an expected value or a tolerance to make a test pass. Tests come from SPEC and TESTING, not from the code. The session that writes a module does not write its tests.
- **The freeze (SPEC 14).**
  - Every command that reads a FinanceBench question or reference answer goes through the gate of SPEC 14, which stays shut until `config/freeze.json` is committed. Before that, only the development set exists (SPEC 21).
  - After the freeze, a change under `filings/`, `prompts/`, `config/`, `scripts/`, `uv.lock` or `pyproject.toml` needs an amendment: its text in SPEC, its entry in `docs/amendments.json` and a LOG entry. Without one the gate fails.
  - Results of the frozen code stay the primary results. Runs repeated after an amendment are sensitivity results.
- **Scope.** Cut scope before correctness, and write what was cut into `docs/PLAN.md`, "Not done".
- **Numbers.**
  - An unmeasured number is `[X]`; a fact still to confirm on the machine is `CHECK:`.
  - Never invent, round up or tune a number after seeing it. Failed runs are kept and said.
  - README's numbers come only from `python -m filings.readme`.
- **Code.** Clear code beats clever code. Warnings are errors, and ruff is clean.
- **Wording.** No tracked file claims how or by what the code was produced. The exceptions are `docs/AGENT-WORKFLOW.md`, which describes the workflow, and this file, which is addressed to coding agents. Elsewhere use neutral wording, such as "written separately, before the code was seen" (TESTING H1).

## 2. Secrets, personal data and the network

- **`.env`** holds `SEC_USER_AGENT`, and the owner writes it. Never open, print, copy or commit it. Use it only as `uv run --env-file .env …` for the EDGAR commands.
- **Claude credentials.** The `anthropic` SDK finds them itself (an `ant auth login` profile or `ANTHROPIC_API_KEY`). Never read, print or store them.
- **Keys.** Never open keys, cookies or certificates anywhere on this Mac.
- **Personal data.** None in any tracked file: no names, e-mail addresses, home paths, account ids or serial numbers. Private notes go to `private/`, which is git-ignored.
- **What may leave the Mac:**
  - package installs;
  - the downloads of `docs/DATA.md`;
  - Anthropic API calls through `filings.run_claude` and `filings.grade`, within the budget the owner approved (`--budget-usd`);
  - SEC requests only through `filings.edgar`: at most 2 a second, a stop of at least 10 minutes after any 403 with no way around it, and none from 2027-01-10 00:00 UTC to 2027-01-19 00:00 New York time (SPEC 19);
  - `ssh` and `rsync` to the host `gpu` only (section 4), with no tunnels and no port forwarding.

  Nothing else: no scanning, no tunnels, no port published except on 127.0.0.1.
- **Downloads are untrusted.** They stay in `data/` or `models/`, and nothing is run from there: save no script under `data/`. Python that reads them runs from the repository root, as `python -I` (DATA). `-I` leaves the root off `sys.path`, so `import filings` fails unless the program puts the root there first: an inline `-c` program run from the root starts with `import sys; sys.path.insert(0, ".")`.
- **Tests** reach nothing but the loopback address. A guard in `tests/conftest.py` fails them if they try, whatever their marks and the `-m` of the run (TESTING). No test calls the Anthropic API: the Claude client is tested with fakes, and EDGAR with fixtures.

## 3. Services on the Mac

- **PostgreSQL** runs only in the container `filings-rag-pg` on `127.0.0.1:5435`, through `scripts/db.sh`. Never touch port 5432 or any other port, container, image or volume. No `docker system prune`, and no removal of anything that is not this project's.
- **Docker Desktop** is started by the owner. If it is not running, say so and stop.
- **Stop what you start**: servers, containers, background jobs.
- **Files.** On the Mac, the commands a session runs write files only inside the repository. The exceptions are uv's package cache, the Docker volume of `filings-rag-pg` and the agent tool's own files.
  - Long command output goes to `data/logs/`, and scratch files go under `data/`; both are git-ignored.
  - Files are written with the editor tools, never with shell here-documents.
  - pytest's temporary folders are allowed inside the repository: pytest runs as `mkdir -p .pytest_cache/tmp && TMPDIR="$PWD/.pytest_cache/tmp" uv run pytest …`, under the git-ignored `.pytest_cache/`. The folder must exist first, since Python's `tempfile` falls back to `/tmp` when `TMPDIR` names no folder.
  - The GPU host's `/tmp/gpu-timing.lock` (section 4) is on the host, so this rule does not cover it.
- **One heavy step at a time.** ONNX Runtime uses 4 threads.
- **Python.** Use `uv run` (the project's environment) or `uv run --no-project --python 3.13`, never the Homebrew `python3`. This holds for this repository's code everywhere, the GPU host included, where it runs as `uv run --no-project --python 3.13 …` (SPEC 16). The vLLM server is the one exception: it runs from the host's own pinned environment (SPEC 10.1), which `config/freeze.json` records.

## 4. The GPU host

- **Access.** Reached only as `ssh gpu`. Never start, stop, reboot or reconfigure it (firewall, SSH, idle timer, drivers, GPU clocks or power limit), and run no cloud-provider command.
- **GPU clocks.** Stock, never locked or reset. Record them before and after each session (SPEC 10.1); if a lock is found, stop and report it.
- **Where to work.** In `~/work/filings-rag-mcp`, copied with rsync. The Mac repository is the source of truth; commit on the Mac.
- **uv.** It is `~/.local/bin/uv` on the host, and a non-interactive `ssh` shell does not have `~/.local/bin` on `PATH`. Run `export PATH="$HOME/.local/bin:$PATH"` in the host shell before any command that needs uv, `hostrun` included, which calls `uv pip freeze` by name (SPEC 16). The session scripts do this themselves.
- **A session** (PLAN M5, "A GPU session"):
  - Whoever starts the host does step 0 of PLAN M5 there, outside this repository. Run nothing on the host until its `data/runs/clock-q-<YYYYMMDDTHHMMZ>.txt` is there: that file marks step 0 done.
  - Before `start.sh`, move what earlier sessions left in the host's `data/runs/` into `data/runs/old-<YYYYMMDDTHHMMZ>/` there (PLAN M5), but keep `dev/packet.json` and `dev/prompts.jsonl` there, or copy them there again with the session's packets and prompts before `stop.sh`, whatever the session runs: T10.13, which `stop.sh` runs, reads its prompts from `data/runs/dev/prompts.jsonl`, and at M8 the move took them, so 2 of its 3 tests were skipped (LOG, 2026-12-18, "Second GPU session").
  - Run the host steps only from the committed `scripts/host/start.sh` and `scripts/host/stop.sh` (SPEC 16), started detached as SPEC 16 says. Never write a script for the host under `data/`, and never run one from there.
  - The host is stopped at its hard stop, the launch plus the session's limit, whatever is running. Your stop line is 12 minutes before it (SPEC 15).
  - When you have finished with the host, for any reason, copy back what you can, then create `data/runs/host-done.txt` on the Mac, holding the UTC time. That releases the host.
- **Shared files.** `~/work/models/nemotron-nano-9b-v2-fp8` and `~/work/llm-envs/vllm-0.35.0` are only read: never modify or delete them. Check the free disk before writing anything large.
- **The server.** vLLM listens on the host's `127.0.0.1:8000` only, and the client runs on the host (SPEC 10.1). No port forwarding.
- **Timing.** Every timed run: `flock /tmp/gpu-timing.lock <command>`.
- **Stopping.** Stop the vLLM server you started, with `scripts/host/stop.sh`, before you finish with the host.

## 5. Commands

```sh
uv sync
uv run ruff check && uv run ruff format --check
mkdir -p .pytest_cache/tmp && TMPDIR="$PWD/.pytest_cache/tmp" uv run pytest -q   # section 3, Files; skips, with the reason, what needs the database, models or data
scripts/db.sh start                   # also: status, stop
uv run python -m filings.readme --check README.md
```

The commands of every run are in SPEC 16.

## 6. Commits

- Small, present tense, plain.
- Commit only your own paths: `git add -- <paths>`, then `git commit`. If `index.lock` exists, wait 5 seconds and try again.
- No co-author lines.
- Never push, rewrite history or force-push.
