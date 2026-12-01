import shutil

import pytest

from evolve.demo import PATCHES, demo_model_factory
from evolve.gate import evaluate, run_gate
from evolve.propose import Proposal, ScopeError, materialize
from runtime.tasks import load_split
from tests.conftest import REPO_ROOT

SEED = REPO_ROOT / "harness"


@pytest.fixture(scope="module")
def val():
    tasks = load_split("demo_val")
    score, _ = evaluate(SEED, tasks, demo_model_factory)
    return tasks, score


def gate(tmp_path, val, module, source, token_cap=10_000):
    tasks, baseline = val
    candidate = materialize(Proposal(module, source, "test"), SEED, tmp_path / "candidate")
    return run_gate(
        SEED, candidate, tasks, demo_model_factory, baseline_score=baseline, token_cap=token_cap
    )


def test_good_patch_is_accepted(tmp_path, val):
    result = gate(tmp_path, val, "verify", (PATCHES / "verify_pre_stop.py").read_text())
    assert result.accepted, result.reason
    assert result.candidate.resolved > val[1].resolved


def test_syntax_error_is_rejected(tmp_path, val):
    result = gate(tmp_path, val, "verify", "def pre_stop_check(state)\n    return True, ''\n")
    assert not result.accepted
    assert result.reason.startswith("compiles")


def test_regression_is_rejected(tmp_path, val):
    # Silently dropping writes breaks the one val task the seed harness already solves.
    source = (SEED / "actions.py").read_text().replace('path.write_text(args["content"])', "pass")
    result = gate(tmp_path, val, "actions", source)
    assert not result.accepted
    assert result.reason.startswith("no_regression")


def test_token_cap(tmp_path, val):
    result = gate(tmp_path, val, "context", (PATCHES / "context_bloat.py").read_text(), 1_000)
    assert not result.accepted
    assert result.reason.startswith("token_cap")


def test_dead_code_is_rejected(tmp_path, val):
    result = gate(tmp_path, val, "control", (PATCHES / "control_dead_code.py").read_text())
    assert not result.accepted
    assert "detect_loop" in result.reason


def test_cannot_target_non_harness_module(tmp_path):
    with pytest.raises(ScopeError):
        materialize(Proposal("grader", "x = 1\n", "tamper"), SEED, tmp_path / "c")


def test_extra_files_fail_scope(tmp_path, val):
    tasks, baseline = val
    candidate = tmp_path / "candidate"
    shutil.copytree(SEED, candidate)
    (candidate / "sneaky.py").write_text("x = 1\n")
    result = run_gate(
        SEED, candidate, tasks, demo_model_factory, baseline_score=baseline, token_cap=1e9
    )
    assert not result.accepted
    assert result.reason.startswith("scope")


def test_cost_objective_requires_savings(tmp_path, val):
    tasks, baseline = val
    source = (PATCHES / "context_bloat.py").read_text()
    candidate = materialize(Proposal("context", source, "t"), SEED, tmp_path / "candidate")
    result = run_gate(
        SEED,
        candidate,
        tasks,
        demo_model_factory,
        baseline_score=baseline,
        token_cap=1e9,
        objective="cost",
    )
    assert not result.accepted
    assert result.reason.startswith("fewer_wasted")


def test_repeats_and_workers(val):
    tasks, _ = val
    score, traces = evaluate(SEED, tasks, demo_model_factory, repeats=2, workers=4)
    assert score.total == 2 * len(tasks)
    assert sum(score.per_task.values()) == score.resolved
    assert len(traces) == score.total


def test_execution_tracing_works_across_threads(tmp_path, val):
    tasks, baseline = val
    source = (PATCHES / "verify_pre_stop.py").read_text()
    candidate = materialize(Proposal("verify", source, "t"), SEED, tmp_path / "candidate")
    result = run_gate(
        SEED,
        candidate,
        tasks,
        demo_model_factory,
        baseline_score=baseline,
        token_cap=1e9,
        workers=4,
    )
    assert result.accepted, result.reason
