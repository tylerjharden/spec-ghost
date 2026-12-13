from __future__ import annotations

import json

import pytest

from spec_ghost.subq import (
    MAX_TOKENS,
    MODEL,
    REASONING_EFFORT,
    Client,
    DeadlineExceeded,
    SubQError,
    TokenBudget,
    TokenBudgetExceeded,
)


def _sse(content: str, finish: str | None = None) -> str:
    delta = {"content": content}
    choice: dict[str, object] = {"delta": delta}
    if finish:
        choice["finish_reason"] = finish
    event = json.dumps({"choices": [choice]})
    return f"data: {event}\n\ndata: [DONE]\n"


def test_request_uses_high_effort_and_the_token_cap():
    seen: dict[str, object] = {}

    def transport(url: str, body: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
        seen["url"] = url
        seen["body"] = body
        seen["headers"] = headers
        return 200, _sse('{"findings":[]}')

    client = Client(transport, api_key="test-key", clock=lambda: 0.0, sleeper=lambda _: None)
    result = client.complete("prompt", 4)

    assert result.content == '{"findings":[]}'
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["model"] == MODEL
    assert body["max_tokens"] == MAX_TOKENS
    assert body["reasoning_effort"] == REASONING_EFFORT
    assert "temperature" not in body
    assert str(seen["url"]).endswith("/chat/completions")
    headers = seen["headers"]
    assert isinstance(headers, dict)
    assert headers["Authorization"] == "Bearer test-key"


def test_retries_429_with_exponential_backoff():
    calls = {"n": 0}
    slept: list[float] = []

    def transport(url: str, body: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
        calls["n"] += 1
        if calls["n"] < 3:
            return 429, ""
        return 200, _sse("{}")

    client = Client(
        transport,
        clock=lambda: 0.0,
        sleeper=slept.append,
        jitter=lambda delay: delay,
        deadline_s=100.0,
    )
    client.complete("prompt", 1)

    assert slept == [1.0, 2.0]


def test_backoff_stops_at_the_deadline():
    def transport(url: str, body: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
        return 429, ""

    client = Client(
        transport,
        clock=lambda: 0.0,
        sleeper=lambda _: None,
        jitter=lambda delay: delay,
        deadline_s=1.0,
    )
    with pytest.raises(DeadlineExceeded):
        client.complete("prompt", 1)


def test_stream_without_done_fails():
    def transport(url: str, body: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
        return 200, 'data: {"choices":[{"delta":{"content":"x"}}]}\n'

    client = Client(transport, clock=lambda: 0.0, sleeper=lambda _: None, deadline_s=10.0)
    with pytest.raises(SubQError, match="DONE"):
        client.complete("prompt", 1)


def test_truncated_stream_fails():
    def transport(url: str, body: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
        return 200, _sse("partial", finish="length")

    client = Client(transport, clock=lambda: 0.0, sleeper=lambda _: None, deadline_s=10.0)
    with pytest.raises(SubQError, match="truncated"):
        client.complete("prompt", 1)


def test_http_error_does_not_retry():
    calls = {"n": 0}

    def transport(url: str, body: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
        calls["n"] += 1
        return 500, "nope"

    client = Client(transport, clock=lambda: 0.0, sleeper=lambda _: None, deadline_s=10.0)
    with pytest.raises(SubQError, match="HTTP 500"):
        client.complete("prompt", 1)
    assert calls["n"] == 1


def test_one_request_over_the_cap_fails_immediately():
    budget = TokenBudget(limit=100, requests=2)
    with pytest.raises(TokenBudgetExceeded):
        budget.acquire(101, deadline=10, clock=lambda: 0.0, sleeper=lambda _: None)


def test_budget_waits_until_capacity_returns():
    budget = TokenBudget(limit=100, requests=2)
    budget.acquire(80, deadline=10, clock=lambda: 0.0, sleeper=lambda _: None)
    state = {"released": False}

    def sleeper(_: float) -> None:
        if not state["released"]:
            budget.release(80)
            state["released"] = True

    budget.acquire(50, deadline=10, clock=lambda: 0.0, sleeper=sleeper)
    assert state["released"] is True


def test_waiting_past_the_deadline_fails():
    budget = TokenBudget(limit=10, requests=1)
    budget.acquire(10, deadline=5, clock=lambda: 0.0, sleeper=lambda _: None)
    with pytest.raises(DeadlineExceeded):
        budget.acquire(1, deadline=5, clock=lambda: 5.0, sleeper=lambda _: None)
