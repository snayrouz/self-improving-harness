"""Model adapters. The model is frozen: the harness never changes it, only what it sees."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Protocol


class Model(Protocol):
    def next_action(self, prompt: dict) -> dict:
        """Given {"system": str, "messages": [...]}, return {"tool": str, "args": dict}."""
        ...


class ScriptedModel:
    """Returns a fixed list of actions, then finishes. Used in tests."""

    def __init__(self, actions: list[dict]):
        self._actions = list(actions)

    def next_action(self, prompt: dict) -> dict:
        if self._actions:
            return self._actions.pop(0)
        return {"tool": "finish", "args": {}}


class AnthropicModel:
    """Minimal Claude client over HTTPS using only the standard library.

    Set ANTHROPIC_API_KEY. Override the model with HARNESS_MODEL.
    """

    API_URL = "https://api.anthropic.com/v1/messages"

    def __init__(
        self, model: str | None = None, api_key: str | None = None, max_tokens: int = 4096
    ):
        self.model = model or os.environ.get("HARNESS_MODEL", "claude-sonnet-5-5")
        self.api_key = api_key or os.environ["ANTHROPIC_API_KEY"]
        self.max_tokens = max_tokens

    def complete(self, system: str, messages: list[dict]) -> str:
        body = json.dumps(
            {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "system": system,
                "messages": messages,
            }
        ).encode()
        request = urllib.request.Request(
            self.API_URL,
            data=body,
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
        )
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    payload = json.load(response)
                break
            except urllib.error.HTTPError as exc:
                # Retry rate limits and overloads; anything else is a real error.
                if exc.code not in (429, 500, 502, 503, 529) or attempt == 3:
                    raise
            except urllib.error.URLError:
                if attempt == 3:
                    raise
            time.sleep(2 * 2**attempt)
        return "".join(block.get("text", "") for block in payload.get("content", []))

    def next_action(self, prompt: dict) -> dict:
        return parse_action(self.complete(prompt["system"], prompt["messages"]))


def parse_action(text: str) -> dict:
    """Pull the first JSON object with a "tool" key out of a model response."""
    decoder = json.JSONDecoder()
    for start, char in enumerate(text):
        if char != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "tool" in obj:
            obj.setdefault("args", {})
            return obj
    return {"tool": "invalid", "args": {"raw": text[:500]}}
