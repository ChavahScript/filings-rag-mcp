"""The test harness: marker skips and the network guard (TESTING, harness; T19.8).

This file imports only the standard library and pytest, so that it also loads on the
GPU host, where the project's other dependencies are not installed (TESTING, harness).

Markers (registered in pyproject.toml):

- ``db``: PostgreSQL at 127.0.0.1:5435;
- ``model``: the embedding model in ``models/``;
- ``data``: the FinanceBench file and PDFs, or the development PDFs, in ``data/``;
- ``gpu``: the GPU host with the vLLM server up;
- ``api``: the Anthropic API.

A test whose needs are missing is skipped with the reason, never passed.
"""

from __future__ import annotations

import functools
import shutil
import socket
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

DB_HOST = "127.0.0.1"
DB_PORT = 5435
VLLM_HOST = "127.0.0.1"
VLLM_PORT = 8000
MODEL_DIR = ROOT / "models" / "bge-base-en-v1.5"
FINANCEBENCH_FILE = ROOT / "data" / "financebench" / "financebench_merged.jsonl"
FINANCEBENCH_PDFS = ROOT / "data" / "financebench" / "pdfs"
DEV_PDFS = ROOT / "data" / "dev" / "pdfs"


# --- The network guard (TESTING, harness; T19.8) -------------------------------------

ALLOWED_NAMES = frozenset({"localhost", "127.0.0.1", "::1"})
ALLOWED_ADDRESSES = frozenset({"127.0.0.1", "::1"})


class NetworkGuardError(RuntimeError):
    """A test tried to reach something other than the loopback address.

    It is not an OSError, so no retry rule in the code under test mistakes it for a
    transient network failure.
    """


def _text(host: object) -> object:
    if isinstance(host, bytes | bytearray):
        return bytes(host).decode("ascii", "replace")
    return host


def _check_name(host: object, call: str) -> None:
    if _text(host) not in ALLOWED_NAMES:
        raise NetworkGuardError(f"network guard: {call}({host!r}) refused in tests")


def _check_address(sock: socket.socket, address: object, call: str) -> None:
    if sock.family not in (socket.AF_INET, socket.AF_INET6):
        return  # Unix sockets and pipes are not affected
    host = address[0] if isinstance(address, tuple) and address else address
    if _text(host) not in ALLOWED_ADDRESSES:
        raise NetworkGuardError(f"network guard: {call}({address!r}) refused in tests")


class _Guard:
    def __init__(self) -> None:
        self.originals: dict[str, object] | None = None

    def install(self) -> None:
        if self.originals is not None:
            return
        originals = {
            "getaddrinfo": socket.getaddrinfo,
            "gethostbyname": socket.gethostbyname,
            "connect": socket.socket.connect,
            "connect_ex": socket.socket.connect_ex,
        }

        def getaddrinfo(host, *args, **kwargs):
            _check_name(host, "getaddrinfo")
            return originals["getaddrinfo"](host, *args, **kwargs)

        def gethostbyname(host):
            _check_name(host, "gethostbyname")
            return originals["gethostbyname"](host)

        def connect(self, address):
            _check_address(self, address, "connect")
            return originals["connect"](self, address)

        def connect_ex(self, address):
            _check_address(self, address, "connect_ex")
            return originals["connect_ex"](self, address)

        socket.getaddrinfo = getaddrinfo
        socket.gethostbyname = gethostbyname
        socket.socket.connect = connect
        socket.socket.connect_ex = connect_ex
        self.originals = originals

    def uninstall(self) -> None:
        if self.originals is None:
            return
        originals = self.originals
        socket.getaddrinfo = originals["getaddrinfo"]
        socket.gethostbyname = originals["gethostbyname"]
        socket.socket.connect = originals["connect"]
        socket.socket.connect_ex = originals["connect_ex"]
        self.originals = None


_GUARD = _Guard()


def pytest_configure(config: pytest.Config) -> None:
    _GUARD.install()


def pytest_unconfigure(config: pytest.Config) -> None:
    _GUARD.uninstall()


@pytest.fixture(autouse=True)
def _network_guard(request: pytest.FixtureRequest):
    """Keeps the guard on, except for a test marked api in a run with exactly -m api."""
    lift = (
        request.node.get_closest_marker("api") is not None
        and request.config.option.markexpr == "api"
    )
    if not lift:
        yield
        return
    _GUARD.uninstall()
    try:
        yield
    finally:
        _GUARD.install()


@pytest.fixture
def network_guard_error() -> type[NetworkGuardError]:
    """The error the guard raises."""
    return NetworkGuardError


# --- Marker skips (TESTING, harness) -------------------------------------------------


def _listening(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


@functools.cache
def _db_missing() -> str | None:
    if _listening(DB_HOST, DB_PORT):
        return None
    return f"PostgreSQL is not reachable at {DB_HOST}:{DB_PORT} (start it with scripts/db.sh start)"


@functools.cache
def _model_missing() -> str | None:
    for name in ("onnx/model.onnx", "tokenizer.json"):
        if not (MODEL_DIR / name).is_file():
            return f"the embedding model is missing: no models/bge-base-en-v1.5/{name}"
    return None


@functools.cache
def _data_missing() -> str | None:
    if FINANCEBENCH_FILE.is_file() or DEV_PDFS.is_dir():
        return None
    return "neither the FinanceBench file nor the development PDFs are in data/"


@functools.cache
def _gpu_missing() -> str | None:
    if shutil.which("nvidia-smi") is None:
        return "not on the GPU host: nvidia-smi is not on PATH"
    if not _listening(VLLM_HOST, VLLM_PORT):
        return f"the vLLM server is not up at {VLLM_HOST}:{VLLM_PORT}"
    return None


_NEEDS = {
    "db": _db_missing,
    "model": _model_missing,
    "data": _data_missing,
    "gpu": _gpu_missing,
}


def pytest_runtest_setup(item: pytest.Item) -> None:
    for name, missing in _NEEDS.items():
        if item.get_closest_marker(name) is not None:
            reason = missing()
            if reason is not None:
                pytest.skip(reason)


# --- Paths ---------------------------------------------------------------------------


@pytest.fixture
def repo_root() -> Path:
    return ROOT


@pytest.fixture
def model_dir() -> Path:
    reason = _model_missing()
    if reason is not None:
        pytest.skip(reason)
    return MODEL_DIR


@pytest.fixture
def financebench_file() -> Path:
    if not FINANCEBENCH_FILE.is_file():
        pytest.skip("data/financebench/financebench_merged.jsonl is missing (docs/DATA.md)")
    return FINANCEBENCH_FILE


@pytest.fixture
def financebench_pdfs() -> Path:
    if not FINANCEBENCH_PDFS.is_dir() or not any(FINANCEBENCH_PDFS.glob("*.pdf")):
        pytest.skip("data/financebench/pdfs/ is missing (docs/DATA.md)")
    return FINANCEBENCH_PDFS


@pytest.fixture
def dev_pdfs() -> Path:
    if not DEV_PDFS.is_dir() or not any(DEV_PDFS.glob("*.pdf")):
        pytest.skip("data/dev/pdfs/ is missing (docs/DATA.md, development set)")
    return DEV_PDFS
