"""T10.13: the vLLM server on the GPU host (SPEC 10.1). Runs only there, with -m gpu.

This file imports only the standard library, pytest and filings.hostrun, like hostrun itself
(TESTING, harness). The run dicts are therefore written out here, from SPEC 23.1 and 23.3.
For each mode it reads the first 2 lines of data/runs/dev/prompts.jsonl, which is copied to
the host with the repository (SPEC 10.1), and it reads the server's start-up log,
data/runs/server.log (SPEC 16).
"""

from __future__ import annotations

import itertools
import json
import re
import urllib.request
from pathlib import Path

import pytest

from filings import hostrun

pytestmark = pytest.mark.gpu

ROOT = Path(__file__).resolve().parent.parent
DEV_PROMPTS = ROOT / "data" / "runs" / "dev" / "prompts.jsonl"
SERVER_LOG = ROOT / "data" / "runs" / "server.log"
BASE = "http://127.0.0.1:8000"

_VLLM = {
    "engine": "vllm",
    "model": "nemotron-fp8",
    "concurrency": 8,
    "max_attempts": 3,
    "seed": 0,
    "max_model_len": 32768,
    "base_url": BASE,
}
RUNS = {
    # As SPEC 23.1 shows it.
    "nemotron-off": {"name": "nemotron-off", "max_tokens": 2048, "system": "/no_think"}
    | {"reasoning": False, "temperature": 0.0, "top_p": None}
    | _VLLM,
    # The table of SPEC 23.1 with the values of [runs.nemotron-on] in SPEC 23.3.
    "nemotron-on": {"name": "nemotron-on", "max_tokens": 16384, "system": "/think"}
    | {"reasoning": True, "temperature": 0.6, "top_p": 0.95}
    | _VLLM,
}

# No proxy: the server is on the loopback address only.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _post(path: str, body: dict):
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    return _OPENER.open(request, timeout=1800)


def _dev_prompts() -> list[tuple[str, str]]:
    if not DEV_PROMPTS.is_file():
        pytest.skip("data/runs/dev/prompts.jsonl is missing: copy data/runs/dev/ to the host")
    lines = DEV_PROMPTS.read_text(encoding="utf-8").splitlines()[:2]
    if len(lines) < 2:
        pytest.skip("data/runs/dev/prompts.jsonl has fewer than 2 prompts")
    rows = [json.loads(line) for line in lines]
    return [(row["id"], row["prompt"]) for row in rows]


def _events(raw: list[bytes]) -> list[str]:
    """Each event is one line "data: <JSON>" followed by an empty line (SPEC 10.1)."""
    lines = [line.decode("utf-8").rstrip("\r\n") for line in raw]
    assert len(lines) % 2 == 0, "every data line is followed by an empty line"
    events = []
    for data, empty in zip(lines[0::2], lines[1::2], strict=True):
        assert data.startswith("data: "), data[:40]
        assert empty == ""
        events.append(data[len("data: ") :])
    return events


def _check_stream(raw: list[bytes]) -> tuple[str, dict]:
    """Content chunks, then one usage chunk with empty choices, then data: [DONE]."""
    events = _events(raw)
    assert events[-1] == "[DONE]"
    assert "[DONE]" not in events[:-1]
    chunks = [json.loads(event) for event in events[:-1]]
    *content, usage = chunks
    assert content, "at least one content chunk"
    assert usage["choices"] == []
    assert isinstance(usage["usage"]["prompt_tokens"], int)
    assert isinstance(usage["usage"]["completion_tokens"], int)
    finish = []
    for chunk in content:
        assert chunk["model"] == "nemotron-fp8"
        assert chunk["choices"], "a content chunk has choices[0]"
        assert isinstance(chunk["choices"][0]["delta"]["content"], str)
        finish.append(chunk["choices"][0]["finish_reason"])
    assert finish[:-1] == [None] * (len(finish) - 1)
    assert finish[-1] in ("stop", "length")
    assert usage["model"] == "nemotron-fp8"
    text = "".join(chunk["choices"][0]["delta"]["content"] for chunk in content)
    return text, usage["usage"]


@pytest.mark.parametrize("run_name", ["nemotron-off", "nemotron-on"])
def test_t10_13_tokenize_and_stream_forms(run_name):
    """T10.13: /tokenize answers in the format of SPEC 10.1; the streams have its forms and
    parse; with reasoning on the completion contains </think>."""
    run = RUNS[run_name]
    for _qid, prompt in _dev_prompts():
        body = {
            "model": "nemotron-fp8",
            "messages": [
                {"role": "system", "content": run["system"]},
                {"role": "user", "content": prompt},
            ],
            "add_generation_prompt": True,
        }
        with _post("/tokenize", body) as response:
            assert response.status == 200
            answer = json.load(response)
        assert set(answer) == {"count", "max_model_len", "tokens", "token_strs"}
        assert type(answer["count"]) is int
        assert all(type(token) is int for token in answer["tokens"])
        assert answer["count"] == len(answer["tokens"])
        assert answer["max_model_len"] == 32768
        assert answer["token_strs"] is None

        with _post("/v1/chat/completions", hostrun.request_body(run, prompt)) as response:
            assert response.status == 200
            raw = list(response)
        text, usage = _check_stream(raw)

        ticks = itertools.count()
        result = hostrun.read_stream(
            raw, run["reasoning"], clock=lambda ticks=ticks: float(next(ticks))
        )
        assert result.text == text
        assert result.prompt_tokens == usage["prompt_tokens"]
        assert result.completion_tokens == usage["completion_tokens"]
        assert result.finish_reason in ("stop", "length")
        assert result.models == ("nemotron-fp8",)
        if run["reasoning"]:
            assert "</think>" in result.text


# The line of the start-up log that T10.13 looks for, as TESTING writes it.
CONCURRENCY = r"Maximum concurrency for 32,768 tokens per request: ([0-9]+\.[0-9]+)x"


def test_t10_13_server_log_concurrency():
    """T10.13: data/runs/server.log has a line that the regular expression of TESTING matches,
    with the number at least 8 (SPEC 10.1, CHECK). The server writes the file as it starts
    (SPEC 16), so a missing file fails the check."""
    assert SERVER_LOG.is_file(), "data/runs/server.log is missing: start the server as SPEC 16"
    lines = SERVER_LOG.read_text(encoding="utf-8", errors="replace").splitlines()
    found = [float(m.group(1)) for line in lines if (m := re.search(CONCURRENCY, line))]
    assert found, "no line of data/runs/server.log reports the maximum concurrency"
    assert any(x >= 8 for x in found), found
