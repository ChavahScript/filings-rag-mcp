"""TESTING T16.4 and T16.5: the session scripts, scripts/host/start.sh and stop.sh (SPEC 16,
"Session scripts").

Each case runs `bash scripts/host/<script>` (bash 3.2, the Mac's, here) as the session does:
detached, in a session of its own, from a copy of the repository's tracked files under a
temporary HOME, with its input /dev/null and its output to a file. The stub commands of
TESTING come first on PATH, then the system's folders, which hold no uv; uv is alone in
<HOME>/.local/bin. Each stub appends one line, in JSON, to the file of the calls: its name,
its arguments and the folder it runs in; the stub server appends the line TERM when it gets
TERM. The stubs only log, print what TESTING gives and run their arguments: nothing reaches
the network or a GPU, and no stub opens the lock's path under /tmp. Every sleep of the
scripts returns at once, so no case waits on the clock; the test itself waits only for the
processes that it watches. The test stops any stub server still up at its end.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from test_freeze import FOUR_LINE_LOG
from testsupport import ROOT, TESTING

STOP_AT = "2026-12-18T07:25:03Z"  # the stop line of T16.4, and the deadline of T16.5
STOP_MOMENT = datetime(2026, 12, 18, 7, 25, 3, tzinfo=UTC)
FORM = "%Y-%m-%dT%H:%M:%SZ"
LOCK = "/tmp/gpu-timing.lock"  # an argument only: no stub opens it
REPO_REL = "work/filings-rag-mcp"
MODEL_REL = "work/models/nemotron-nano-9b-v2-fp8"
SERVER_REL = "work/llm-envs/vllm-0.35.0/bin/vllm"
PINS_REL = "pins/nemotron-nano-9b-v2-fp8.sha256"
STUB_NAMES = ("sha256sum", "nvidia-smi", "flock", "setsid", "timeout", "date", "sleep")
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"  # after the stubs; no uv there
SCRIPT_TIMEOUT = 120  # seconds; no case comes near it, since every sleep returns at once
SERVE = tomllib.loads((ROOT / "config" / "eval.toml").read_text(encoding="utf-8"))["vllm"]["serve"]
DEV_RUNS = (("dev", "nemotron-off"), ("dev", "nemotron-on"))
SINGLE_RUNS = (("single", "nemotron-off"), ("single", "nemotron-on"), ("single", "nemotron-off-2"))
GPU_TEST = [
    "uv",
    "run",
    "--no-project",
    "--python",
    "3.13",
    "--with",
    "pytest==9.2.0",
    "python",
    "-m",
    "pytest",
    "-q",
    "-m",
    "gpu",
    "tests/test_gpu.py",
]
NVIDIA_SMI_QUERY = ["--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"]
# SPEC 16: the keys of a line of rows.jsonl, in their order.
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

# The stub commands, run as `python -I stub.py <config> <name> <arguments>`.
STUB = r'''"""A stub command of TESTING T16.4: logs its call, then acts as TESTING gives it."""

import json
import os
import re
import sys
from datetime import UTC, datetime

config_path, name, *args = sys.argv[1:]
with open(config_path, encoding="utf-8") as file:
    config = json.load(file)
with open(config["calls"], "a", encoding="utf-8") as file:
    file.write(json.dumps({"name": name, "args": args, "cwd": os.getcwd()}) + "\n")

FORM = "%Y-%m-%dT%H:%M:%SZ"


def fail(status, message):
    sys.stderr.write(f"{name}: {message}\n")
    sys.exit(status)


def run(argv):
    if not argv:
        fail(64, "nothing to run")
    os.execvp(argv[0], argv)


if name == "date":
    utc, given, form, rest = False, None, None, list(args)
    while rest:
        arg = rest.pop(0)
        if arg == "-u":
            utc = True
        elif arg == "-d" and rest and given is None:
            given = rest.pop(0)
        elif arg.startswith("+") and form is None:
            form = arg[1:]
        else:
            fail(64, f"the stub takes -u, -d <time> and one +<format>, not {arg!r}")
    if not utc or form not in ("%s", FORM):
        fail(64, f"the stub takes -u, with +%s or +{FORM}")
    if given is None:
        moment = datetime.fromtimestamp(config["now"], UTC)
    else:
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", given):
            fail(1, f"invalid date '{given}'")
        try:
            moment = datetime.strptime(given, FORM).replace(tzinfo=UTC)
        except ValueError:
            fail(1, f"invalid date '{given}'")
    print(int(moment.timestamp()) if form == "%s" else moment.strftime(FORM))
elif name == "sha256sum":
    for k in range(1, 17):
        print(f"model-{k:05d}-of-00016.safetensors: OK")
elif name == "uv":
    sys.exit(config["uv_clocks_status"] if "--clocks" in args else 0)
elif name == "flock":
    if not args or args[0].startswith("-"):
        fail(64, "the stub takes the lock's path, then a command")
    run(args[1:])
elif name == "timeout":
    rest = list(args)
    while rest and rest[0].startswith("-"):
        rest.pop(0)
    run(rest[1:])
elif name == "setsid":
    try:
        os.setsid()
    except PermissionError:
        fail(1, "the caller leads a process group, so util-linux's setsid would fork")
    run(args)
# sleep returns at once, nvidia-smi prints nothing, and the server's call is only logged.
'''


# --- The temporary host -----------------------------------------------------------------


@dataclass(frozen=True)
class Host:
    """The temporary host of a case: its HOME, the copy of the repository, the stubs and the
    files of the test."""

    root: Path  # the case's folder, which holds HOME, the stubs and the files of the test
    home: Path
    repo: Path
    calls: Path  # the file of the calls
    pids: Path  # the PIDs that the stub server writes, one a line
    now: datetime  # the time that the stub date gives
    env: dict[str, str]


def executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def on_host(item: str, home: Path) -> str:
    """An item of [vllm].serve, with ~ as the host's home."""
    return str(home) + item[1:] if item.startswith("~/") else item


def stub_wrapper(stub: Path, config: Path, name: str) -> str:
    """The stub command `name`, as a bash script that runs the stub in its own process."""
    python, stub_, config_ = (shlex.quote(str(p)) for p in (sys.executable, stub, config))
    return f'#!/bin/bash\nexec {python} -I {stub_} {config_} {name} "$@"\n'


def server_script(host_root: Path, stub: Path, config: Path, lines: list[str], ends: bool) -> str:
    """The stub server: logs its call, writes its PID, prints the lines of its log, and waits,
    calling the system's sleep by its path; on TERM it appends TERM to the file of the calls,
    then ends, or stays up when `ends` is false."""
    quote = shlex.quote
    on_term = f"echo TERM >> {quote(str(host_root / 'calls.txt'))}" + ("; exit 0" if ends else "")
    return "\n".join(
        [
            "#!/bin/bash",
            f'{quote(sys.executable)} -I {quote(str(stub))} {quote(str(config))} vllm "$@"',
            f"echo $$ >> {quote(str(host_root / 'server-pids.txt'))}",
            f"trap {quote(on_term)} TERM",
            "printf '%s\\n' " + " ".join(quote(line) for line in lines),
            "while :; do /bin/sleep 1; done",
            "",
        ]
    )


def host_row(i: int, status: str) -> dict:
    """A synthetic row of rows.jsonl (SPEC 16) for prompt i, with the status given."""
    row = dict.fromkeys(ROW_KEYS)
    row |= {
        "id": f"financebench_id_{90000 + i}",
        "prompt_sha256": f"{i:064x}",
        "status": status,
        "attempts": 0,
        "models": [],
    }
    if status == "answered":
        row |= {
            "attempts": 1,
            "sent": 10.0 * i,
            "t_first_token": 10.0 * i + 0.5,
            "t_first_answer": 10.0 * i + 0.5,
            "t_end": 10.0 * i + 3.0,
            "completion": "Final answer: 1",
            "finish_reason": "stop",
            "prompt_tokens": 5000,
            "completion_tokens": 5,
            "models": ["nemotron-fp8"],
        }
    elif status == "error":
        row |= {"reason": "HTTPError 500", "attempts": 3, "sent": 10.0 * i}
    else:
        assert status == "not_run", status
        row["reason"] = "stop_line"
    return row


def rows_text(error: int, not_run: int) -> str:
    """rows.jsonl of 150 lines, as hostrun writes them (one json.dumps a line): `error` rows
    with the status error, `not_run` not_run, and the rest answered."""
    statuses = ["answered"] * 150
    for k in range(error):
        statuses[10 + 50 * k] = "error"
    for k in range(not_run):
        statuses[149 - k] = "not_run"
    text = "".join(json.dumps(host_row(i, s)) + "\n" for i, s in enumerate(statuses, start=1))
    failed = [
        line
        for line in text.splitlines()
        if '"status": "error"' in line or '"status": "not_run"' in line
    ]
    assert len(text.splitlines()) == 150 and len(failed) == error + not_run  # the premise
    return text


def make_host(
    root: Path,
    tracked: Path,
    *,
    frozen: bool = False,
    uv_clocks_status: int = 0,
    server: str = "ends",
    minutes_before: int = 20,
    rows: str | None = None,
) -> Host:
    """T16.4's host: HOME with the copy of the tracked files at work/filings-rag-mcp, without
    config/freeze.json (unless `frozen`) and with an empty data/runs/ (but `rows`), the empty
    model folder and the stub server; the stubs first on PATH, and uv in HOME/.local/bin."""
    root.mkdir(parents=True)
    root = root.resolve()
    home = root / "home"
    repo = home / REPO_REL
    shutil.copytree(tracked, repo)
    (repo / "data" / "runs").mkdir(parents=True)
    if frozen:
        frozen_text = json.dumps({"schema": "filings-rag-mcp/freeze/1"}, indent=2) + "\n"
        (repo / "config" / "freeze.json").write_text(frozen_text, encoding="utf-8")
    if rows is not None:
        rows_path = repo / "data" / "runs" / "single" / "nemotron-off" / "rows.jsonl"
        rows_path.parent.mkdir(parents=True)
        rows_path.write_text(rows, encoding="utf-8")
    (home / MODEL_REL).mkdir(parents=True)

    now = STOP_MOMENT - timedelta(minutes=minutes_before)
    stub = root / "stub" / "stub.py"
    config = root / "stub" / "config.json"
    stub.parent.mkdir()
    stub.write_text(STUB, encoding="utf-8")
    settings = {
        "calls": str(root / "calls.txt"),
        "now": int(now.timestamp()),
        "uv_clocks_status": uv_clocks_status,
    }
    config.write_text(json.dumps(settings), encoding="utf-8")
    for name in STUB_NAMES:
        executable(root / "stubs" / name, stub_wrapper(stub, config, name))
    executable(home / ".local" / "bin" / "uv", stub_wrapper(stub, config, "uv"))

    lines = list(FOUR_LINE_LOG)
    if server == "traceback":
        assert "Application startup complete." in lines[2]
        lines[2] = lines[2].replace("Application startup complete.", "Traceback")
    elif server == "low-concurrency":
        assert "per request: 13.50x" in lines[1]
        lines[1] = lines[1].replace("13.50x", "7.50x")
    else:
        assert server in ("ends", "no-end"), server
    script = server_script(root, stub, config, lines, ends=server != "no-end")
    executable(home / SERVER_REL, script)

    (root / "tmp").mkdir()  # TMPDIR: anything that bash writes there stays in the case
    env = {
        "HOME": str(home),
        "PATH": f"{root / 'stubs'}:{SYSTEM_PATH}",
        "TMPDIR": str(root / "tmp"),
    }
    return Host(root, home, repo, root / "calls.txt", root / "server-pids.txt", now, env)


@pytest.fixture(scope="module")
def tracked_copy(tmp_path_factory) -> Path:
    """The repository's tracked files (`git ls-files`), without config/freeze.json, copied
    once; each host copies this copy."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    copy = tmp_path_factory.mktemp("t16_4_tracked") / "tracked"
    for rel in listed.split("\0"):
        source = ROOT / rel
        if not rel or rel == "config/freeze.json" or not source.is_file():
            continue
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, copy / rel)
    return copy


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def ended(pid: int, within: float = 10.0) -> bool:
    """Whether the process has ended, waiting up to `within` seconds for it."""
    deadline = time.monotonic() + within
    while alive(pid):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


def server_pids(host: Host) -> list[int]:
    """The PIDs that the stub server wrote, once for each time it started."""
    if not host.pids.exists():
        return []
    return [int(word) for word in host.pids.read_text(encoding="utf-8").split()]


def the_server_pid(host: Host) -> int:
    pids = server_pids(host)
    assert len(pids) == 1, f"the stub server started {len(pids)} times"
    return pids[0]


def kill_stub_server(pid: int, host: Host) -> None:
    """SIGKILL to the stub server of this host and its process group, if it is still up."""
    shown = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, check=False
    ).stdout
    if str(host.home / SERVER_REL) not in shown:
        return  # ended, or a process that is not this stub server
    for kill in (os.killpg, os.kill):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            kill(pid, signal.SIGKILL)
    ended(pid)


@pytest.fixture
def new_host(tmp_path, tracked_copy) -> Iterator[Callable[..., Host]]:
    """Makes the hosts of a test; at its end, stops any stub server of theirs still up."""
    made: list[Host] = []

    def make(**options) -> Host:
        host = make_host(tmp_path / f"host-{len(made)}", tracked_copy, **options)
        made.append(host)
        return host

    yield make
    for host in made:
        for pid in server_pids(host):
            kill_stub_server(pid, host)


def run_script(host: Host, script: str, *args: str) -> tuple[int, str]:
    """`bash scripts/host/<script> <args>` from the copy, as the session starts it: in a new
    session, its input /dev/null and its output to a file. Its status and its output."""
    output = host.root / f"{script}-{len(list(host.root.glob(f'{script}-*.out')))}.out"
    with output.open("w", encoding="utf-8") as sink:
        proc = subprocess.Popen(
            ["bash", f"scripts/host/{script}", *args],
            cwd=host.repo,
            env=host.env,
            stdin=subprocess.DEVNULL,
            stdout=sink,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            status = proc.wait(timeout=SCRIPT_TIMEOUT)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            text = output.read_text(encoding="utf-8", errors="replace")
            pytest.fail(f"{script} did not end within {SCRIPT_TIMEOUT} s; its output:\n{text}")
    return status, output.read_text(encoding="utf-8", errors="replace")


def calls_of(host: Host) -> list[tuple]:
    """The lines of the file of the calls: (name, arguments, folder), or ("TERM",)."""
    if not host.calls.exists():
        return []
    lines = []
    for line in host.calls.read_text(encoding="utf-8").splitlines():
        if line == "TERM":
            lines.append(("TERM",))
        else:
            call = json.loads(line)
            lines.append((call["name"], call["args"], call["cwd"]))
    return lines


def without_date_and_sleep(lines: list[tuple]) -> list[tuple]:
    return [line for line in lines if line[0] not in ("date", "sleep")]


def time_lines(output: str, host: Host) -> list[str]:
    """The lines of the output that start with the time the stub date gives (SPEC 16)."""
    stamp = host.now.strftime(FORM)
    return [line for line in output.splitlines() if line.startswith(stamp)]


# --- The expected lines ------------------------------------------------------------------


def hostrun(*args: str) -> list[str]:
    """uv's arguments for `uv run --no-project --python 3.13 python -m filings.hostrun …`."""
    return ["run", "--no-project", "--python", "3.13", "python", "-m", "filings.hostrun", *args]


def run_lines(host: Host, runs) -> list[tuple]:
    """For each run, in order, its flock line and the uv line that flock runs."""
    lines = []
    for setting, run in runs:
        args = hostrun("--setting", setting, "--run", run, "--stop-at", STOP_AT)
        lines += [("flock", [LOCK, "uv", *args], str(host.repo)), ("uv", args, str(host.repo))]
    return lines


def start_lines(host: Host, runs, *, frozen: bool = False) -> list[tuple]:
    """T16.4: the lines of start.sh's calls but those of date and sleep, in order."""
    repo = str(host.repo)
    if frozen:
        lines = [("uv", hostrun("--verify-host"), repo)]
    else:
        lines = [
            ("sha256sum", ["-c", str(host.repo / PINS_REL)], str(host.home / MODEL_REL)),
            ("uv", hostrun("--record-host"), repo),
        ]
    serve = [on_host(item, host.home) for item in SERVE]
    assert all("~" not in item for item in serve)  # each ~ is the home
    lines += [
        ("uv", hostrun("--clocks", "data/runs/clocks-before.csv"), repo),
        ("setsid", ["nohup", *serve], repo),
        ("vllm", serve[1:], repo),
    ]
    return lines + run_lines(host, runs)


def stop_lines(host: Host) -> list[tuple]:
    """T16.5: the lines of stop.sh after the server: one query of nvidia-smi, then the clocks."""
    return [
        ("nvidia-smi", NVIDIA_SMI_QUERY, str(host.repo)),
        ("uv", hostrun("--clocks", "data/runs/clocks-after.csv"), str(host.repo)),
    ]


def gpu_test_command() -> list[str]:
    """T10.13's command, as TESTING's Run gives it for the host, after its `cd` and PATH."""
    spans = re.findall(r"`(cd ~/work/filings-rag-mcp && [^`]*)`", TESTING.read_text("utf-8"))
    assert len(spans) == 1, spans
    return shlex.split(spans[0].split(" && ")[-1])


def gpu_test_lines(host: Host) -> list[tuple]:
    """T16.5, with the deadline 20 minutes away: timeout with T10.13's command, then the flock
    and uv lines that it runs."""
    assert ["flock", LOCK, *GPU_TEST] == gpu_test_command()
    repo = str(host.repo)
    return [
        ("timeout", ["--kill-after=15", "1200", "flock", LOCK, *GPU_TEST], repo),
        ("flock", [LOCK, *GPU_TEST], repo),
        ("uv", GPU_TEST[1:], repo),
    ]


# --- T16.4's stubs, a check of the test's own fixture -------------------------------------


def test_t16_4_the_stub_commands_act_as_testing_gives_them(new_host):
    """T16.4's stub commands, without the scripts (a check of the fixture itself): date gives
    the time 20 minutes before the stop line, reads a time in the stop line's form and refuses
    one it cannot read; sleep returns at once; sha256sum prints 16 lines that end `: OK`;
    nvidia-smi prints nothing; uv exits 0, or 3 for --clocks in the case that says so; flock
    and timeout run their arguments; setsid runs them in the same process, in a new session;
    and each call is logged with its name, its arguments and its folder."""
    host = new_host(uv_clocks_status=3)
    env = host.env | {"PATH": f"{host.home / '.local' / 'bin'}:{host.env['PATH']}"}

    def stub(name: str, *args: str) -> subprocess.CompletedProcess:
        path = host.home / ".local" / "bin" / "uv" if name == "uv" else host.root / "stubs" / name
        return subprocess.run(
            [str(path), *args],
            cwd=host.repo,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=SCRIPT_TIMEOUT,
            check=False,
        )

    assert stub("date", "-u", "+%s").stdout == f"{int(STOP_MOMENT.timestamp()) - 1200}\n"
    assert stub("date", "-u", f"+{FORM}").stdout == "2026-12-18T07:05:03Z\n"
    assert stub("date", "-u", "-d", STOP_AT, "+%s").stdout == f"{int(STOP_MOMENT.timestamp())}\n"
    for unreadable in ("soon", "2026-12-18T25:00:00Z"):
        refused = stub("date", "-u", "-d", unreadable, "+%s")
        assert (refused.returncode, refused.stdout) == (1, ""), unreadable
    started = time.monotonic()
    assert stub("sleep", "5").returncode == 0
    assert time.monotonic() - started < 5
    checked = stub("sha256sum", "-c", str(host.repo / PINS_REL))
    assert checked.returncode == 0
    assert len(checked.stdout.splitlines()) == 16
    assert all(line.endswith(": OK") for line in checked.stdout.splitlines())
    query = stub("nvidia-smi", *NVIDIA_SMI_QUERY)
    assert (query.returncode, query.stdout) == (0, "")
    assert stub("uv", *hostrun("--record-host")).returncode == 0
    assert stub("uv", *hostrun("--clocks", "data/runs/clocks-before.csv")).returncode == 3

    before = len(calls_of(host))
    assert stub("flock", LOCK, "uv", *hostrun("--clocks", "x.csv")).returncode == 3
    assert (
        stub("timeout", "--kill-after=15", "1200", "uv", *hostrun("--record-host")).returncode == 0
    )
    repo = str(host.repo)
    assert calls_of(host)[before:] == [
        ("flock", [LOCK, "uv", *hostrun("--clocks", "x.csv")], repo),
        ("uv", hostrun("--clocks", "x.csv"), repo),
        ("timeout", ["--kill-after=15", "1200", "uv", *hostrun("--record-host")], repo),
        ("uv", hostrun("--record-host"), repo),
    ]
    assert calls_of(host)[0] == ("date", ["-u", "+%s"], repo)

    code = "import os; print(os.getpid(), os.getsid(0), os.getpgid(0))"
    setsid = [str(host.root / "stubs" / "setsid"), sys.executable, "-I", "-c", code]
    with subprocess.Popen(
        setsid, cwd=host.repo, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True
    ) as proc:
        printed, _ = proc.communicate(timeout=SCRIPT_TIMEOUT)
    assert printed.split() == [str(proc.pid)] * 3  # the same process, leading a new session


@pytest.mark.parametrize("ends", [True, False], ids=["ends-on-term", "does-not-end-on-term"])
def test_t16_4_the_stub_server_acts_as_testing_gives_it(new_host, ends):
    """T16.4's stub server, without the scripts (a check of the fixture itself): it logs its
    call, writes its PID, prints the four lines of T14.10's log and waits; on TERM it appends
    TERM to the file of the calls and ends, or, as T16.5's server that does not end, appends
    TERM and stays up until KILL."""
    host = new_host(server="ends" if ends else "no-end")
    args = [on_host(item, host.home) for item in SERVE[1:]]
    with subprocess.Popen(
        [str(host.home / SERVER_REL), *args],
        cwd=host.repo,
        env=host.env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,  # as setsid starts it: its PID leads its process group
    ) as proc:
        assert proc.stdout is not None
        printed = [proc.stdout.readline().rstrip("\n") for _ in FOUR_LINE_LOG]
        assert printed == list(FOUR_LINE_LOG)
        assert server_pids(host) == [proc.pid]
        os.killpg(proc.pid, signal.SIGTERM)
        if ends:
            assert proc.wait(timeout=SCRIPT_TIMEOUT) == 0
        else:
            deadline = time.monotonic() + 10
            while ("TERM",) not in calls_of(host) and time.monotonic() < deadline:
                time.sleep(0.02)
            time.sleep(0.5)
            assert proc.poll() is None, "the server that does not end on TERM has ended"
            os.killpg(proc.pid, signal.SIGKILL)
            assert proc.wait(timeout=SCRIPT_TIMEOUT) == -signal.SIGKILL
    assert calls_of(host) == [("vllm", args, str(host.repo)), ("TERM",)]


# --- T16.4: start.sh ---------------------------------------------------------------------


def start_first_case(host: Host) -> tuple[int, str]:
    """T16.4's first case: start.sh with the stop line and the two runs of dev."""
    return run_script(host, "start.sh", STOP_AT, *(f"{s}/{r}" for s, r in DEV_RUNS))


@pytest.mark.parametrize("frozen", [False, True], ids=["first-case", "with-freeze-json"])
def test_t16_4_start_sh_runs_steps_1_to_4(new_host, frozen):
    """T16.4 (SPEC 16): start.sh exits 0 with the stub server still up. The calls but those of
    date and sleep, in order: sha256sum in the model folder and --record-host, or, with
    config/freeze.json, --verify-host in their place; the clocks; setsid with nohup and the
    server's command, which is [vllm].serve, each ~ as the home; the server's own call; then
    each run's flock line and the uv line that it runs. Every line but sha256sum's runs in the
    copy; data/runs/server.pid holds the PID that the stub server wrote, and the output has
    lines that start with the time the stub date gives."""
    host = new_host(frozen=frozen)
    status, output = start_first_case(host)
    assert status == 0, output
    pid = the_server_pid(host)
    assert alive(pid), "the stub server is not up"
    lines = without_date_and_sleep(calls_of(host))
    assert lines == start_lines(host, DEV_RUNS, frozen=frozen), output
    assert (host.repo / "data" / "runs" / "server.pid").read_text(encoding="utf-8") == f"{pid}\n"
    assert len(time_lines(output, host)) >= 2, output


STEP_FAILURES = [
    pytest.param({"uv_clocks_status": 3}, 12, False, id="12-clocks-exit-3"),
    pytest.param({"server": "traceback"}, 14, True, id="14-traceback"),
    pytest.param({"server": "low-concurrency"}, 15, True, id="15-concurrency-7.50x"),
    pytest.param({"minutes_before": 4}, 13, False, id="13-stop-line-4-minutes-away"),
]


@pytest.mark.parametrize(("options", "expected", "started"), STEP_FAILURES)
def test_t16_4_a_failed_step_stops_the_script(new_host, options, expected, started):
    """T16.4 (SPEC 16): uv exiting 3 for --clocks: 12, and no server is started; a server
    that prints Traceback in place of `Application startup complete.`: 14, and the stub
    server's process has ended; its concurrency 7.50x: 15, likewise; the stub date 4 minutes
    before the stop line: 13, and no server is started. The output has lines that start with
    the time the stub date gives."""
    host = new_host(**options)
    status, output = start_first_case(host)
    assert status == expected, output
    if started:
        assert ended(the_server_pid(host)), "the stub server's process has not ended"
    else:
        names = {line[0] for line in calls_of(host)}
        assert server_pids(host) == [] and names.isdisjoint({"setsid", "vllm"}), output
    assert len(time_lines(output, host)) >= 2, output


@pytest.mark.parametrize(
    ("not_run", "runs"),
    [
        pytest.param(3, ("nemotron-off", "nemotron-off-repeat", "nemotron-on"), id="6-failed"),
        pytest.param(2, ("nemotron-off", "nemotron-on", "nemotron-off-2"), id="5-failed"),
    ],
)
def test_t16_4_a_failed_nemotron_off_is_repeated_next(new_host, not_run, runs):
    """T16.4 (SPEC 13, 16): the runs single/nemotron-off, nemotron-on and nemotron-off-2, with
    a rows.jsonl of single/nemotron-off whose 150 lines hold 3 error and 3 not_run: exits 0,
    with nemotron-off, nemotron-off-repeat and nemotron-on, in that order, and no
    nemotron-off-2. With 2 not_run, 5 is not more than 5: the three runs given."""
    host = new_host(rows=rows_text(error=3, not_run=not_run))
    status, output = run_script(host, "start.sh", STOP_AT, *(f"{s}/{r}" for s, r in SINGLE_RUNS))
    assert status == 0, output
    lines = without_date_and_sleep(calls_of(host))
    first = next((k for k, line in enumerate(lines) if line[0] == "flock"), len(lines))
    assert lines[first:] == run_lines(host, [("single", run) for run in runs]), output
    assert len(time_lines(output, host)) >= 2, output


@pytest.mark.parametrize("stop_line", ["soon", "2026-12-18T25:00:00Z"])
def test_t16_4_a_stop_line_that_date_cannot_read(new_host, stop_line):
    """T16.4 (SPEC 16): a stop line that date cannot read exits 2, before any step: none of
    uv, sha256sum, nvidia-smi, flock, setsid and the server is called."""
    host = new_host()
    status, output = run_script(host, "start.sh", stop_line, *(f"{s}/{r}" for s, r in DEV_RUNS))
    assert status == 2, output
    names = {line[0] for line in calls_of(host)}
    assert names.isdisjoint({"uv", "sha256sum", "nvidia-smi", "flock", "setsid", "vllm"}), output


# --- T16.5: stop.sh ----------------------------------------------------------------------

STOP_CASES = [
    pytest.param("ends", None, "up", id="no-deadline"),
    pytest.param("ends", STOP_AT, "up", id="deadline-20-minutes-away"),
    pytest.param("no-end", None, "up", id="a-server-that-does-not-end-on-term"),
    pytest.param("ends", None, "ended", id="server-pid-names-an-ended-process"),
    pytest.param("ends", None, None, id="no-server-pid"),
]


@pytest.mark.parametrize(("server", "deadline", "before"), STOP_CASES)
def test_t16_5_stop_sh(new_host, server, deadline, before):
    """T16.5 (SPEC 16): stop.sh exits 0. Without a deadline, the calls during stop.sh but those
    of date and sleep: TERM, from the stub server, whose process has then ended; one query of
    nvidia-smi, which prints nothing; then, last, --clocks data/runs/clocks-after.csv. With the
    deadline, 20 minutes away, first timeout with T10.13's command and the flock and uv lines
    that it runs. The server that does not end on TERM gets KILL after the wait, and ends.
    Without a live server, the same lines but TERM."""
    host = new_host(server=server)
    server_pid = host.repo / "data" / "runs" / "server.pid"
    pid = None
    if before is None:  # a copy without data/runs/server.pid
        assert not server_pid.exists()
    else:  # after T16.4's first case, which leaves its stub server up
        status, output = start_first_case(host)
        assert status == 0, output
        pid = the_server_pid(host)
        assert alive(pid), "start.sh did not leave its stub server up"
        if before == "ended":  # server.pid then names a process that has ended
            kill_stub_server(pid, host)
            assert ended(pid) and server_pid.read_text(encoding="utf-8") == f"{pid}\n"
    calls_before = len(calls_of(host))

    status, output = run_script(host, "stop.sh", *([] if deadline is None else [deadline]))

    assert status == 0, output
    expected = gpu_test_lines(host) if deadline is not None else []
    if before == "up":
        expected.append(("TERM",))
    expected += stop_lines(host)
    assert without_date_and_sleep(calls_of(host)[calls_before:]) == expected, output
    if before == "up":
        assert pid is not None and ended(pid), "the stub server's process has not ended"
