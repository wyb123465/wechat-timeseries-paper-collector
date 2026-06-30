import pytest

from paper_collector.net import fetch_with_retries


def test_returns_result_without_retry_on_success():
    calls = []

    result = fetch_with_retries(lambda: calls.append(1) or "ok", attempts=3, sleep=lambda _s: None)

    assert result == "ok"
    assert len(calls) == 1


def test_retries_then_succeeds_with_exponential_backoff():
    attempts = {"n": 0}
    slept: list[float] = []

    def flaky():
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise OSError("temporary")
        return "ok"

    result = fetch_with_retries(flaky, attempts=3, backoff_seconds=1.0, sleep=slept.append)

    assert result == "ok"
    assert attempts["n"] == 3
    assert slept == [1.0, 2.0]


def test_raises_after_exhausting_attempts():
    slept: list[float] = []

    def always_fail():
        raise OSError("down")

    with pytest.raises(OSError):
        fetch_with_retries(always_fail, attempts=2, backoff_seconds=0.5, sleep=slept.append)

    assert slept == [0.5]


def test_does_not_retry_unlisted_exceptions():
    calls: list[int] = []

    def bad():
        calls.append(1)
        raise ValueError("not retryable")

    with pytest.raises(ValueError):
        fetch_with_retries(bad, attempts=3, retry_on=(OSError,), sleep=lambda _s: None)

    assert len(calls) == 1


def test_rejects_non_positive_attempts():
    with pytest.raises(ValueError):
        fetch_with_retries(lambda: "ok", attempts=0)
