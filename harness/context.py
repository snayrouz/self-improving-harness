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
        messages.append({"role": "assistant", "content": json.dumps(step.action)})
        messages.append({"role": "user", "content": step.observation})
    return {"system": SYSTEM_PROMPT, "messages": messages}
