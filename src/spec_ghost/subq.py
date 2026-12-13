from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

MODEL = "subq-savant-latest"
REASONING_EFFORT = "high"
MAX_TOKENS = 64000
DEADLINE_S = 1800.0
CONCURRENT_INPUT_TOKENS = 5_000_000
CONCURRENT_REQUESTS = 10
DEFAULT_BASE_URL = "https://api.subq.ai/v1"

FINDINGS_SCHEMA: dict[str, object] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["findings"],
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["section_id", "code_symbol", "quotes"],
                "properties": {
                    "section_id": {"type": "string"},
                    "code_symbol": {"type": "string"},
                    "quotes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["source_id", "section_id", "quote"],
                            "properties": {
                                "source_id": {"type": "string"},
                                "section_id": {"type": "string"},
                                "quote": {"type": "string"},
                            },
                        },
                    },
                },
            },
        }
    },
}


class SubQError(RuntimeError):
    pass


class TokenBudgetExceeded(SubQError):
    pass


class DeadlineExceeded(SubQError):
    pass


@dataclass(frozen=True)
class Completion:
    content: str
    reasoning: str


class TokenBudget:
    def __init__(
        self,
        limit: int = CONCURRENT_INPUT_TOKENS,
        requests: int = CONCURRENT_REQUESTS,
    ) -> None:
        self.limit = limit
        self.requests = requests
        self._used = 0
        self._inflight = 0
        self._condition = threading.Condition()

    def acquire(
        self,
        tokens: int,
        deadline: float,
        clock: Callable[[], float],
        sleeper: Callable[[float], None],
    ) -> None:
        if tokens > self.limit:
            raise TokenBudgetExceeded("one request exceeds the concurrent input token cap")
        while True:
            with self._condition:
                now = clock()
                if now >= deadline:
                    raise DeadlineExceeded("deadline elapsed while waiting for the token budget")
                if self._inflight < self.requests and self._used + tokens <= self.limit:
                    self._used += tokens
                    self._inflight += 1
                    return
                remaining = deadline - now
            sleeper(min(0.05, remaining))

    def release(self, tokens: int) -> None:
        with self._condition:
            self._used = max(0, self._used - tokens)
            self._inflight = max(0, self._inflight - 1)
            self._condition.notify_all()


def backoff_delay(attempt: int, jitter: Callable[[float], float]) -> float:
    delay = min(32.0, 1.0 * (2.0**attempt))
    return jitter(delay)


Transport = Callable[[str, dict[str, object], dict[str, str]], tuple[int, str]]


class Client:
    def __init__(
        self,
        transport: Transport,
        api_key: str = "",
        base_url: str = DEFAULT_BASE_URL,
        budget: TokenBudget | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
        jitter: Callable[[float], float] | None = None,
        deadline_s: float = DEADLINE_S,
        max_tokens: int = MAX_TOKENS,
        reasoning_effort: str = REASONING_EFFORT,
        model: str = MODEL,
    ) -> None:
        self._transport = transport
        self._api_key = api_key if api_key else os.environ.get("SUBQ_API_KEY", "")
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._budget = budget or TokenBudget()
        self._clock = clock
        self._sleeper = sleeper
        self._jitter = jitter or (lambda delay: delay)
        self._deadline_s = deadline_s
        self._max_tokens = max_tokens
        self._reasoning_effort = reasoning_effort
        self._model = model

    def complete(self, prompt: str, input_tokens: int) -> Completion:
        deadline = self._clock() + self._deadline_s
        self._budget.acquire(input_tokens, deadline, self._clock, self._sleeper)
        try:
            return self._send(prompt, deadline)
        finally:
            self._budget.release(input_tokens)

    def _send(self, prompt: str, deadline: float) -> Completion:
        body: dict[str, object] = {
            "model": self._model,
            "stream": True,
            "max_tokens": self._max_tokens,
            "reasoning_effort": self._reasoning_effort,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "findings",
                    "strict": True,
                    "schema": FINDINGS_SCHEMA,
                },
            },
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }
        attempt = 0
        while True:
            if self._clock() >= deadline:
                raise DeadlineExceeded("deadline elapsed before the request")
            status, payload = self._transport(self._url, body, headers)
            if status == 429:
                delay = backoff_delay(attempt, self._jitter)
                attempt += 1
                if self._clock() + delay >= deadline:
                    raise DeadlineExceeded("deadline elapsed during backoff")
                self._sleeper(delay)
                continue
            if status != 200:
                raise SubQError(f"HTTP {status}")
            return _parse_sse(payload)


def _parse_sse(payload: str) -> Completion:
    content: list[str] = []
    reasoning: list[str] = []
    done = False
    truncated = False
    for line in payload.splitlines():
        if not line.startswith("data:"):
            continue
        data = line[len("data:") :].strip()
        if data == "[DONE]":
            done = True
            break
        event = json.loads(data)
        choices = event.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise SubQError("stream event is missing choices")
        choice = choices[0]
        delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}
        if isinstance(delta.get("reasoning"), str):
            reasoning.append(delta["reasoning"])
        if isinstance(delta.get("content"), str):
            content.append(delta["content"])
        if choice.get("finish_reason") == "length":
            truncated = True
    if not done:
        raise SubQError("stream ended before [DONE]")
    if truncated:
        raise SubQError("stream truncated")
    return Completion(content="".join(content), reasoning="".join(reasoning))


def urllib_transport(timeout: float = DEADLINE_S) -> Transport:
    def send(url: str, body: dict[str, object], headers: dict[str, str]) -> tuple[int, str]:
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode("utf-8", errors="replace")

    return send


def live_client(api_key: str = "") -> Client:
    return Client(urllib_transport(), api_key=api_key)
