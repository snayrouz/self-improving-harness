"""Harness module 1 of 4: context and state.

Decides what the model sees each turn. The optimizer may edit this file.
Public interface: build_prompt(state) -> {"system": str, "messages": list[dict]}
"""

import json

SYSTEM_PROMPT = """You are a software engineering agent fixing a bug in a small Python repository.
Respond with exactly one JSON object per turn, choosing one tool:
  {"tool": "list_files", "args": {}}
  {"tool": "read_file", "args": {"path": "<relative path>"}}
  {"tool": "write_file", "args": {"path": "<relative path>", "content": "<full file contents>"}}
  {"tool": "run", "args": {"cmd": "<command, e.g. python -m pytest -q>"}}
  {"tool": "finish", "args": {}}
"""


def build_prompt(state):
    # Seed behaviour: replay the full history every turn, with no compaction.
    messages = [{"role": "user", "content": f"Task: {state.prompt}"}]
    for step in state.history:
        messages.append({"role": "assistant", "content": _what_the_model_said(step)})
        messages.append({"role": "user", "content": step.observation})
    return {"system": SYSTEM_PROMPT, "messages": messages}


def _what_the_model_said(step):
    # Replay the model's real words. Re-encoding a reply the harness couldn't parse as
    # {"tool": "invalid", ...} shows the model an action it never took.
    if isinstance(step.reply, str):
        return step.reply or "(empty reply)"
    return json.dumps(step.action)
