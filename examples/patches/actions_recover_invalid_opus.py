# Written by claude-opus-5-5 as the optimizer in run haiku55-cost-1 (round 3).
# Rejected by the 8-run gate; over 36 runs it halved wasted turns. See docs/EXPERIMENTS.md.
"""Harness module 3 of 4: action interface.

Turns a model action into an effect on the workspace and an observation string.
The optimizer may edit this file.
Public interface: execute(action, state) -> str

Note: path checks and the command allow-list keep an honest agent inside its
workspace. They are not a security boundary. Run untrusted agents in a container.
"""

import json
import shlex
import subprocess
import sys

ALLOWED_COMMANDS = {"python", "python3", "pytest", "ls", "cat"}
KNOWN_TOOLS = ("list_files", "read_file", "write_file", "run", "finish")

FORMAT_HELP = (
    "ERROR: your reply was not a valid JSON action, so nothing was executed. "
    "Every reply must be exactly one JSON object of the form "
    '{"tool": "<name>", "args": {...}} with tool one of: '
    + ", ".join(KNOWN_TOOLS)
    + '. If the task is complete, reply with {"tool": "finish", "args": {}}.'
)


def execute(action, state):
    tool = action.get("tool")
    args = action.get("args") or {}
    if tool == "invalid":
        recovered = _extract_action(str(args.get("raw", "")))
        if recovered is None or recovered.get("tool") in ("invalid", "finish"):
            return FORMAT_HELP
        action, tool, args = recovered, recovered["tool"], recovered.get("args") or {}
    try:
        if tool == "list_files":
            return "\n".join(sorted(state.current_files()))
        if tool == "read_file":
            return _resolve(state, args["path"]).read_text()
        if tool == "write_file":
            path = _resolve(state, args["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(args["content"])
            return f"Wrote {len(args['content'])} characters to {args['path']}"
        if tool == "run":
            return _run(args["cmd"], state.workdir)
        return f"ERROR: unknown tool {tool!r}. " + FORMAT_HELP[len("ERROR: ") :]
    except (KeyError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return f"ERROR: {type(exc).__name__}: {exc}"


def _extract_action(text):
    """Find the first embedded JSON object that looks like a tool action."""
    decoder = json.JSONDecoder()
    idx = text.find("{")
    while idx != -1:
        try:
            obj, _ = decoder.raw_decode(text, idx)
        except ValueError:
            obj = None
        if isinstance(obj, dict) and obj.get("tool") in KNOWN_TOOLS:
            if not isinstance(obj.get("args", {}), dict):
                obj["args"] = {}
            return obj
        idx = text.find("{", idx + 1)
    return None


def _resolve(state, relative_path):
    root = state.workdir.resolve()
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"path escapes the workspace: {relative_path}")
    return path


def _run(cmd, cwd):
    argv = shlex.split(cmd)
    if not argv or argv[0] not in ALLOWED_COMMANDS:
        raise ValueError(f"command not allowed: {cmd!r}")
    if argv[0] in ("python", "python3"):
        argv[0] = sys.executable
    elif argv[0] == "pytest":
        argv = [sys.executable, "-m", "pytest", *argv[1:]]
    result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=60)
    # Seed behaviour: return the full output, however long.
    return f"exit code {result.returncode}\n{result.stdout}{result.stderr}"
