"""Model adapters. The model is frozen: the harness never changes it, only what it sees."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Protocol


class Model(Protocol):
    """Given {"system": str, "messages": [...], "tools"?: [...]}, return {"tool", "args"}.

    A model may also set `last_reply` to what it actually said (text, or content blocks
    for native tool calling), so the harness can replay its real words next turn.
    """

    def next_action(self, prompt: dict) -> dict: ...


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

        self.last_reply: str | list[dict] | None = None

    def complete(self, system: str, messages: list[dict]) -> str:
        payload = self._post({"system": system, "messages": messages})
        return _text_of(payload.get("content", []))

    def next_action(self, prompt: dict) -> dict:
        body = {"system": prompt["system"], "messages": prompt["messages"]}
        if prompt.get("tools"):
            body["tools"] = prompt["tools"]
        payload = self._post(body)
        content = payload.get("content", [])
        if payload.get("stop_reason") == "refusal":
            # The API declined to respond. Retrying the same conversation refuses again.
            self.last_reply = None
            return {"tool": "refusal", "args": {}}
        if prompt.get("tools"):
            self.last_reply = [_clean_block(b) for b in content if b.get("type") in _KEPT]
            return parse_native(content)
        text = _text_of(content)
        self.last_reply = text
        return parse_action(text)

    def _post(self, body: dict) -> dict:
        data = json.dumps({"model": self.model, "max_tokens": self.max_tokens, **body}).encode()
        request = urllib.request.Request(
            self.API_URL,
            data=data,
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
        return payload


_KEPT = ("text", "tool_use")


def _text_of(content: list[dict]) -> str:
    return "".join(block.get("text", "") for block in content if block.get("type") == "text")


def _clean_block(block: dict) -> dict:
    if block["type"] == "text":
        return {"type": "text", "text": block.get("text", "")}
    return {"type": "tool_use", "id": block["id"], "name": block["name"], "input": block["input"]}


def parse_native(content: list[dict]) -> dict:
    """Take the first tool call from a native tool-use response."""
    for block in content:
        if block.get("type") == "tool_use":
            return {"tool": block["name"], "args": block.get("input") or {}, "id": block["id"]}
    return {"tool": "invalid", "args": {"raw": _text_of(content)[:500]}}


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
