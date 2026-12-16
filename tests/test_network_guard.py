"""T19.8: the network guard of tests/conftest.py (TESTING, harness)."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

CONFTEST = Path(__file__).with_name("conftest.py")


def test_t19_8_guard_refuses_the_network_and_allows_loopback(network_guard_error):
    with pytest.raises(network_guard_error):
        socket.create_connection(("example.com", 80), timeout=2)
    with pytest.raises(network_guard_error):
        socket.create_connection(("192.0.2.1", 80), timeout=2)  # RFC 5737

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
            accepted, _ = server.accept()
            with accepted:
                client.sendall(b"ok")
                assert accepted.recv(2) == b"ok"


def test_t19_8_name_lookups_are_refused(network_guard_error):
    with pytest.raises(network_guard_error):
        socket.gethostbyname("example.com")
    with pytest.raises(network_guard_error):
        socket.getaddrinfo("example.com", 443)
    assert socket.gethostbyname("127.0.0.1") == "127.0.0.1"
    assert socket.getaddrinfo("127.0.0.1", 80, socket.AF_INET, socket.SOCK_STREAM)


@pytest.mark.parametrize("call", ["connect", "connect_ex"])
def test_t19_8_connect_to_an_internet_address_is_refused(network_guard_error, call):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(2)
        with pytest.raises(network_guard_error):
            getattr(sock, call)(("192.0.2.1", 80))


def test_t19_8_unix_sockets_are_not_affected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # a short relative path stays within the AF_UNIX limit
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind("s.sock")
        server.listen(1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect("s.sock")
            accepted, _ = server.accept()
            with accepted:
                client.sendall(b"ok")
                assert accepted.recv(2) == b"ok"


@pytest.mark.parametrize("markexpr", ["api", "api or db", "not gpu"])
def test_t19_8_the_guard_holds_whatever_the_marks_and_the_run(tmp_path, markexpr):
    """T19.8: the guard holds in every test, whatever its marks and the run's -m.

    A copy of conftest.py runs a test marked `api` and `slow` (markers declared only for
    this inner run, with no needs to skip on) under each mark expression; `-m api` is the
    run in which an earlier harness lifted the guard.
    """
    shutil.copyfile(CONFTEST, tmp_path / "conftest.py")
    (tmp_path / "pytest.ini").write_text(
        textwrap.dedent(
            """\
            [pytest]
            markers =
                db: PostgreSQL at 127.0.0.1:5435
                model: the embedding model
                data: the data files
                gpu: the GPU host
                api: a mark with no needs
                slow: a mark with no needs
            filterwarnings = error
            """
        ),
        encoding="utf-8",
    )
    (tmp_path / "test_inner.py").write_text(
        textwrap.dedent(
            """\
            import os
            import socket

            import pytest


            @pytest.mark.api
            @pytest.mark.slow
            def test_still_guarded(network_guard_error, request):
                assert request.config.option.markexpr == os.environ["INNER_MARKEXPR"]
                with pytest.raises(network_guard_error):
                    socket.create_connection(("192.0.2.1", 80), timeout=2)
                with pytest.raises(network_guard_error):
                    socket.create_connection(("example.com", 80), timeout=2)
            """
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", markexpr],
        cwd=tmp_path,
        env={**os.environ, "INNER_MARKEXPR": markexpr},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout
