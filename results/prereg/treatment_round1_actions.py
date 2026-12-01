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

_WORKSPACE_TOOLS = {"list_files", "read_file", "write_file", "run"}

_FORMAT_HINT = (
    "Every reply must be exactly one JSON object of the form "
    '{"tool": "<name>", "args": {...}} with no surrounding prose. '
    "Tools: list_files, read_file, write_file, run, finish. "
    'If the task is complete, reply with: {"tool": "finish", "args": {}}'
)


def execute(action, state):
    tool = action.get("tool")
    args = action.get("args") or {}
    if tool == "invalid":
        return _handle_invalid(args.get("raw", ""), state)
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
        return f"ERROR: unknown tool {tool!r}. {_FORMAT_HINT}"
    except (KeyError, OSError, ValueError, TypeError, subprocess.TimeoutExpired) as exc:
        return f"ERROR: {type(exc).__name__}: {exc}"


def _handle_invalid(raw, state):
    """Try to salvage a JSON action embedded in a free-text reply."""
    recovered = _extract_action(raw if isinstance(raw, str) else "")
    if recovered is not None:
        tool = recovered.get("tool")
        if tool in _WORKSPACE_TOOLS:
            result = execute(recovered, state)
            return (
                "NOTE: reply contained extra text around the JSON action; "
                "executed the embedded action. Reply with JSON only.\n" + result
            )
        if tool == "finish":
            return (
                "ERROR: your reply mixed prose with a finish action, so it was "
                'not accepted. Reply with only: {"tool": "finish", "args": {}}'
            )
    return "ERROR: your reply was not a valid JSON action and was ignored. " + _FORMAT_HINT


def _extract_action(text):
    decoder = json.JSONDecoder()
    idx = text.find("{")
    while idx != -1:
        try:
            obj, _ = decoder.raw_decode(text, idx)
        except ValueError:
            obj = None
        if isinstance(obj, dict) and isinstance(obj.get("tool"), str):
            if obj.get("args") is None:
                obj["args"] = {}
            if isinstance(obj["args"], dict):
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
