"""The harness must replay what the model actually said, in text and native tool modes."""

import json

from runtime.agent import load_harness, run_task
from runtime.models import parse_native
from runtime.state import State, Step
from runtime.tasks import load_task
from tests.conftest import REPO_ROOT

NATIVE = REPO_ROOT / "examples" / "harness_native_tools"


def state_with(*steps):
    state = State(task_id="t", prompt="fix it", workdir=REPO_ROOT, original={})
    state.history.extend(steps)
    return state


def test_text_mode_replays_real_words(seed_harness):
    invalid = {"tool": "invalid", "args": {"raw": "All done!"}}
    state = state_with(Step(0, invalid, "ERROR: unknown tool 'invalid'", 10, "All done!"))
    messages = seed_harness.context.build_prompt(state)["messages"]
    assert messages[1] == {"role": "assistant", "content": "All done!"}


def test_text_mode_empty_reply_is_not_sent_empty(seed_harness):
    state = state_with(Step(0, {"tool": "invalid", "args": {"raw": ""}}, "ERROR", 10, ""))
    assert seed_harness.context.build_prompt(state)["messages"][1]["content"] == "(empty reply)"


def test_text_mode_without_reply_falls_back_to_action(seed_harness):
    action = {"tool": "list_files", "args": {}}
    state = state_with(Step(0, action, "a.py", 10))
    assert seed_harness.context.build_prompt(state)["messages"][1]["content"] == json.dumps(action)


def test_native_mode_pairs_every_tool_call_with_a_result():
    harness = load_harness(NATIVE)
    reply = [
        {"type": "text", "text": "Reading both."},
        {"type": "tool_use", "id": "t1", "name": "read_file", "input": {"path": "a.py"}},
        {"type": "tool_use", "id": "t2", "name": "read_file", "input": {"path": "b.py"}},
    ]
    action = parse_native(reply)
    prompt = harness.context.build_prompt(state_with(Step(0, action, "x = 1", 10, reply)))
    assert prompt["tools"]
    assistant, results = prompt["messages"][1], prompt["messages"][2]
    assert assistant["content"] == reply
    assert [r["tool_use_id"] for r in results["content"]] == ["t1", "t2"]
    assert results["content"][0]["content"] == "x = 1"
    assert "Skipped" in results["content"][1]["content"]


def test_native_text_only_reply_is_invalid():
    action = parse_native([{"type": "text", "text": "I think it's fixed."}])
    assert action == {"tool": "invalid", "args": {"raw": "I think it's fixed."}}


class ReplyingModel:
    """Writes the fix, reporting its own words the way AnthropicModel does."""

    def __init__(self, fix):
        self.fix = fix
        self.last_reply = None
        self.turn = 0

    def next_action(self, prompt):
        self.turn += 1
        if self.turn == 1:
            self.last_reply = "Fixing it now."
            return {"tool": "write_file", "args": {"path": "ranges.py", "content": self.fix}}
        self.last_reply = "Done."
        return {"tool": "finish", "args": {}}


def test_agent_records_replies(seed_harness):
    task = load_task("sum_range")
    trace = run_task(task, ReplyingModel((task.fix / task.module).read_text()), seed_harness)
    assert trace.resolved
    assert [s["reply"] for s in trace.steps] == ["Fixing it now.", "Done."]
