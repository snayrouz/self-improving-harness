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

# A typical prompt-bloat patch: restate every rule after every observation.
REMINDER = (
    "\n\nREMINDER: Read the task carefully. Read every relevant file before editing. "
    "Think step by step. Consider edge cases such as empty inputs, boundaries, off-by-one "
    "errors, case sensitivity and ordering. Do not finish until you are certain the fix is "
    "correct. Re-read your change. Check that the code still compiles. Prefer small edits. "
) * 6


def build_prompt(state):
    messages = [{"role": "user", "content": f"Task: {state.prompt}{REMINDER}"}]
    for step in state.history:
        messages.append({"role": "assistant", "content": json.dumps(step.action)})
        messages.append({"role": "user", "content": step.observation + REMINDER})
    return {"system": SYSTEM_PROMPT, "messages": messages}
