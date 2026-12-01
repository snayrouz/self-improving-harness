from runtime.agent import run_task
from runtime.models import ScriptedModel, parse_action
from runtime.tasks import load_task


def test_correct_fix_resolves(seed_harness):
    task = load_task("sum_range")
    fix = (task.fix / task.module).read_text()
    model = ScriptedModel([{"tool": "write_file", "args": {"path": task.module, "content": fix}}])
    trace = run_task(task, model, seed_harness)
    assert trace.resolved
    assert trace.exit_reason == "finished"
    assert "range(a, b + 1)" in trace.diff


def test_early_exit_is_unresolved(seed_harness):
    trace = run_task(load_task("sum_range"), ScriptedModel([]), seed_harness)
    assert not trace.resolved
    assert trace.exit_reason == "finished"
    assert trace.diff == ""


def test_turn_limit(seed_harness):
    task = load_task("sum_range")
    model = ScriptedModel([{"tool": "list_files", "args": {}}] * 50)
    trace = run_task(task, model, seed_harness)
    assert trace.exit_reason == "turn_limit"
    assert trace.turns == seed_harness.control.MAX_TURNS


def test_parse_action_finds_json_in_prose():
    text = 'I will read it.\n{"tool": "read_file", "args": {"path": "a.py"}}'
    assert parse_action(text) == {"tool": "read_file", "args": {"path": "a.py"}}


def test_parse_action_invalid():
    assert parse_action("no json here")["tool"] == "invalid"
