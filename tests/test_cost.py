"""TESTING T12.5: costs, at the prices of SPEC 1 (SPEC 12.6, 23.1). Tolerance 1e-12."""

from __future__ import annotations

import pytest

from filings.cost import claude_request_usd, gpu_per_1000, per_1000

TOLERANCE = 1e-12  # T12.5


def assert_close(actual: float, expected: float) -> None:
    assert abs(actual - expected) <= TOLERANCE, f"{actual!r} != {expected!r} within {TOLERANCE}"


@pytest.mark.parametrize(
    ("args", "kwargs", "expected"),
    [
        (("claude-haiku-5-5", 5000, 1200), {}, 0.0011),
        # Haiku's lower rate card up to 100,000 prompt tokens, the higher one above.
        (("claude-haiku-5-5", 100000, 1000), {}, 0.0105),
        (("claude-haiku-5-5", 100001, 1000), {}, 0.0525005),
        (("claude-haiku-5-5", 150000, 1000), {}, 0.0775),
        (("claude-sonnet-5-5", 5000, 2000), {}, 0.03),
        (("claude-opus-5-5", 1500, 1000), {}, 0.026),
        (("claude-sonnet-5-5", 1000, 500), {"cache_write_5m": 2000, "cache_read": 10000}, 0.013),
        (("claude-haiku-5-5", 1000, 500), {"cache_read": 10000}, 0.00045),
        (("claude-opus-5-5", 1000, 500), {"cache_write_1h": 1000, "cache_read": 10000}, 0.024),
        # The higher rate card: the prompt is 101,000 tokens with the cache reads.
        (("claude-haiku-5-5", 95000, 100), {"cache_read": 6000}, 0.04805),
        (("claude-opus-5-5", 1500, 3000), {"batch": True}, 0.033),
    ],
    ids=[
        "haiku",
        "haiku-100000",
        "haiku-100001",
        "haiku-150000",
        "sonnet",
        "opus",
        "sonnet-cache",
        "haiku-cache-read",
        "opus-cache",
        "haiku-cache-read-over-100000",
        "opus-batch",
    ],
)
def test_t12_5_claude_request_usd(args, kwargs, expected):
    assert_close(claude_request_usd(*args, **kwargs), expected)


HAIKU_REQUESTS = [(5000, 1200), (6000, 800), (4000, 2000)]


def test_t12_5_per_1000():
    """per_1000 takes the list-price costs and has no batch argument (SPEC 12.6, 23.1)."""
    costs = [claude_request_usd("claude-haiku-5-5", i, o) for i, o in HAIKU_REQUESTS]
    assert_close(per_1000(costs), 1.1666666666666667)  # 7/6

    # The Batch API line is 0.5 * per_1000(costs) of the same list-price costs (SPEC 23.1),
    # which is also per_1000 of the same requests priced with batch=True (SPEC 1: 50 %).
    assert_close(0.5 * per_1000(costs), 0.5833333333333334)
    batch_costs = [
        claude_request_usd("claude-haiku-5-5", i, o, batch=True) for i, o in HAIKU_REQUESTS
    ]
    assert_close(per_1000(batch_costs), 0.5833333333333334)


@pytest.mark.parametrize(("wall_seconds", "expected"), [(1800, 2.6826666666666665), (2700, 4.024)])
def test_t12_5_gpu_per_1000(wall_seconds, expected):
    assert_close(gpu_per_1000(wall_seconds, 150), expected)
