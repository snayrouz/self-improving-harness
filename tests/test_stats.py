from evolve.gate import _score
from evolve.stats import paired_diffs, sign_flip_p
from runtime.agent import Trace


def test_all_improved_is_significant():
    assert sign_flip_p([-1.0] * 8, "less") == 1 / 256


def test_no_change_is_not_significant():
    assert sign_flip_p([0.0] * 8, "less") == 1.0


def test_four_tasks_can_never_reach_five_percent():
    assert sign_flip_p([-1.0] * 4, "less") == 1 / 16


def test_two_sided_is_symmetric():
    diffs = [-2.0, -1.0, 0.5, -3.0]
    assert sign_flip_p(diffs) == sign_flip_p([-d for d in diffs])


def test_paired_diffs_skip_missing_tasks():
    assert paired_diffs({"a": 1.0, "b": 2.0}, {"a": 0.5}) == [-0.5]


def trace(task, exit_reason="finished", resolved=True, tokens=100, errors=0):
    steps = [{"turn": i, "action": {}, "observation": "ERROR", "tokens": 1} for i in range(errors)]
    return Trace(task, "h", exit_reason, resolved, len(steps), tokens, "", steps)


def test_refused_runs_are_excluded_from_metrics():
    score = _score(
        [trace("a", errors=2), trace("a", exit_reason="refusal", resolved=False, tokens=9999)]
    )
    assert score.total == 1
    assert score.refused == 1
    assert score.mean_tokens == 100
    assert score.per_task_waste == {"a": 2}


def test_many_tasks_uses_sampling_and_stays_fast():
    p = sign_flip_p([-1.0] * 24, "less")
    assert p < 0.001
