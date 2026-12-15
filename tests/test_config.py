"""TESTING section 10: run dicts from config/eval.toml (SPEC 23.1, 23.3)."""

from __future__ import annotations

import pytest

from filings.config import load_eval, run_config

# The keys of a run dict and their types, by engine (SPEC 23.1).
VLLM_TYPES = {
    "name": (str,),
    "engine": (str,),
    "model": (str,),
    "max_tokens": (int,),
    "concurrency": (int,),
    "max_attempts": (int,),
    "system": (str,),
    "reasoning": (bool,),
    "temperature": (float,),
    "top_p": (float, type(None)),
    "seed": (int,),
    "max_model_len": (int,),
    "base_url": (str,),
}
CLAUDE_TYPES = {
    "name": (str,),
    "engine": (str,),
    "model": (str,),
    "max_tokens": (int,),
    "concurrency": (int,),
    "max_attempts": (int,),
    "effort": (str,),
}

# The vLLM engine's table and the [vllm] values of SPEC 23.3.
_VLLM = {
    "engine": "vllm",
    "model": "nemotron-fp8",
    "concurrency": 8,
    "max_attempts": 3,
    "max_model_len": 32768,
    "base_url": "http://127.0.0.1:8000",
}
_OFF = {"max_tokens": 2048, "system": "/no_think", "reasoning": False}
_OFF |= {"temperature": 0.0, "top_p": None, "seed": 0}
_ON = {"max_tokens": 16384, "system": "/think", "reasoning": True}
_ON |= {"temperature": 0.6, "top_p": 0.95, "seed": 0}
_CLAUDE = {"engine": "claude", "concurrency": 8, "max_attempts": 6}
_HAIKU = {"model": "claude-haiku-5-5", "max_tokens": 16384, "effort": "medium"}
_SONNET = {"model": "claude-sonnet-5-5", "max_tokens": 16384, "effort": "medium"}

# Each run's dict, with the values of its table in SPEC 23.3; a -repeat name takes the
# table of the name without the suffix and keeps the suffix in "name" (SPEC 23.1).
EXPECTED = {
    "nemotron-off": {"name": "nemotron-off"} | _VLLM | _OFF,
    "nemotron-on": {"name": "nemotron-on"} | _VLLM | _ON,
    "nemotron-off-2": {"name": "nemotron-off-2"} | _VLLM | _OFF,
    "haiku-1": {"name": "haiku-1"} | _CLAUDE | _HAIKU,
    "haiku-2": {"name": "haiku-2"} | _CLAUDE | _HAIKU,
    "haiku": {"name": "haiku"} | _CLAUDE | _HAIKU,
    "sonnet": {"name": "sonnet"} | _CLAUDE | _SONNET,
    "nemotron-off-repeat": {"name": "nemotron-off-repeat"} | _VLLM | _OFF,
    "haiku-1-repeat": {"name": "haiku-1-repeat"} | _CLAUDE | _HAIKU,
}

# The two dicts that SPEC 23.1 shows, as written there.
SPEC_NEMOTRON_OFF = {
    "name": "nemotron-off",
    "engine": "vllm",
    "model": "nemotron-fp8",
    "max_tokens": 2048,
    "concurrency": 8,
    "max_attempts": 3,
    "system": "/no_think",
    "reasoning": False,
    "temperature": 0.0,
    "top_p": None,
    "seed": 0,
    "max_model_len": 32768,
    "base_url": "http://127.0.0.1:8000",
}
SPEC_HAIKU_1_REPEAT = {
    "name": "haiku-1-repeat",
    "engine": "claude",
    "model": "claude-haiku-5-5",
    "max_tokens": 16384,
    "concurrency": 8,
    "max_attempts": 6,
    "effort": "medium",
}


@pytest.fixture
def at_root(repo_root, monkeypatch):
    """load_eval() reads the committed config/eval.toml, relative to the repository root."""
    monkeypatch.chdir(repo_root)
    return repo_root


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_t10_18_run_config(at_root, name):
    """T10.18: exactly the keys of SPEC 23.1 for the run's engine, with its table's values."""
    run = run_config(load_eval(), name)
    expected = EXPECTED[name]
    types = VLLM_TYPES if expected["engine"] == "vllm" else CLAUDE_TYPES
    assert set(run) == set(types)
    assert run == expected
    for key, allowed in types.items():
        assert type(run[key]) in allowed, (key, type(run[key]))


def test_t10_18_spec_examples(at_root):
    """T10.18: nemotron-off and haiku-1-repeat give the two dicts of SPEC 23.1; nemotron-on
    has reasoning true, temperature 0.6 and top_p 0.95."""
    # The expected dicts above agree with the two that SPEC 23.1 shows.
    assert EXPECTED["nemotron-off"] == SPEC_NEMOTRON_OFF
    assert EXPECTED["haiku-1-repeat"] == SPEC_HAIKU_1_REPEAT
    cfg = load_eval()
    assert run_config(cfg, "nemotron-off") == SPEC_NEMOTRON_OFF
    assert run_config(cfg, "haiku-1-repeat") == SPEC_HAIKU_1_REPEAT
    on = run_config(cfg, "nemotron-on")
    assert on["reasoning"] is True
    assert on["temperature"] == 0.6
    assert on["top_p"] == 0.95


def test_t10_18_unknown_run(at_root):
    """T10.18: an unknown name raises KeyError, naming it."""
    cfg = load_eval()
    with pytest.raises(KeyError) as caught:
        run_config(cfg, "haiku-3")
    assert "haiku-3" in str(caught.value)
