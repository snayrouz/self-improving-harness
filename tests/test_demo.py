from evolve.demo import run_demo


def test_demo_end_to_end(tmp_path):
    summary = run_demo(runs_dir=tmp_path, log=lambda _: None)

    decisions = {r.module: (r.accepted, r.reason.split(":")[0]) for r in summary.rounds}
    assert decisions == {
        "verify": (True, "all checks passed"),
        "context": (False, "token_cap"),
        "control": (False, "executed"),
        "grader": (False, "scope"),
    }
    assert summary.final_test.resolved > summary.seed_test.resolved
    assert (summary.run_dir / "evolution_log.jsonl").exists()
