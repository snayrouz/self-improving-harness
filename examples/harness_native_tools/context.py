"""Harness module 1 of 4: context and state, using the API's native tool calling.

Same seed harness, same tools and the same neutral wording, but the model calls tools
through the API's tool-use feature instead of writing JSON in its text reply.
Public interface: build_prompt(state) -> {"system": str, "messages": list, "tools": list}
"""

SYSTEM_PROMPT = (
    "You are a software engineering agent fixing a bug in a small Python repository. "
    "Use exactly one tool per turn."
)


def _tool(name, description, **params):
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {
                key: {"type": "string", "description": desc} for key, desc in params.items()
            },
            "required": list(params),
        },
    }


TOOLS = [
    _tool("list_files", "List the files in the repository."),
    _tool("read_file", "Read a file.", path="relative path"),
    _tool("write_file", "Replace a file's full contents.", path="relative path", content="text"),
    _tool("run", "Run a command, e.g. python -m pytest -q.", cmd="command"),
    _tool("finish", "Finish the task."),
]


def build_prompt(state):
    messages = [{"role": "user", "content": f"Task: {state.prompt}"}]
    for step in state.history:
        reply = step.reply if isinstance(step.reply, list) else []
        messages.append({"role": "assistant", "content": reply or _text("(empty reply)")})
        messages.append({"role": "user", "content": _results(step, reply)})
    return {"system": SYSTEM_PROMPT, "messages": messages, "tools": TOOLS}


def _results(step, reply):
    """Every tool call in the reply needs a result; only the first one was executed."""
    calls = [block["id"] for block in reply if block.get("type") == "tool_use"]
    if not calls:
        return step.observation
    output = step.observation or "(no output)"
    results = [{"type": "tool_result", "tool_use_id": calls[0], "content": output}]
    for extra in calls[1:]:
        results.append(
            {
                "type": "tool_result",
                "tool_use_id": extra,
                "content": "Skipped: only one tool call per turn is executed.",
            }
        )
    return results


def _text(text):
    return [{"type": "text", "text": text}]
