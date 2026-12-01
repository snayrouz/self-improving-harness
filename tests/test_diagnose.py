from evolve.diagnose import classify, diagnose
from runtime.agent import Trace


def trace(task_id="t", resolved=False, exit_reason="finished", diff="", steps=None):
    return Trace(
        task_id=task_id,
        harness="h",
        exit_reason=exit_reason,
        resolved=resolved,
        turns=len(steps or []),
        tokens=100,
        diff=diff,
        steps=steps or [],
    )


def step(action, observation="ok"):
    return {"turn": 0, "action": action, "observation": observation, "tokens": 10}


def test_resolved_is_not_a_failure():
    assert classify(trace(resolved=True)) is None


def test_exit_without_edit():
    assert classify(trace()) == "exit_without_edit"


def test_loop():
    same = step({"tool": "list_files", "args": {}})
    assert classify(trace(steps=[same, same, same], diff="x")) == "loop"


def test_wrong_fix_is_a_model_limit():
    findings = diagnose([trace(diff="something")])
    assert findings[0].category == "wrong_fix"
    assert not findings[0].harness_bug
    assert findings[0].module is None


def test_most_frequent_first():
    findings = diagnose([trace("a"), trace("b"), trace("c", diff="x")])
    assert [f.category for f in findings] == ["exit_without_edit", "wrong_fix"]
    assert findings[0].task_ids == ["a", "b"]
