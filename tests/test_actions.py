from runtime.state import State, snapshot


def make_state(tmp_path):
    (tmp_path / "mod.py").write_text("x = 1\n")
    return State(task_id="t", prompt="p", workdir=tmp_path, original=snapshot(tmp_path))


def test_write_then_read(tmp_path, seed_harness):
    state = make_state(tmp_path)
    seed_harness.actions.execute(
        {"tool": "write_file", "args": {"path": "mod.py", "content": "x = 2\n"}}, state
    )
    out = seed_harness.actions.execute({"tool": "read_file", "args": {"path": "mod.py"}}, state)
    assert out == "x = 2\n"
    assert state.changed_files() == ["mod.py"]


def test_path_escape_is_blocked(tmp_path, seed_harness):
    state = make_state(tmp_path)
    out = seed_harness.actions.execute(
        {"tool": "read_file", "args": {"path": "../../etc/passwd"}}, state
    )
    assert out.startswith("ERROR") and "escapes the workspace" in out


def test_disallowed_command_is_blocked(tmp_path, seed_harness):
    state = make_state(tmp_path)
    out = seed_harness.actions.execute({"tool": "run", "args": {"cmd": "rm -rf ."}}, state)
    assert out.startswith("ERROR") and "not allowed" in out


def test_run_python(tmp_path, seed_harness):
    state = make_state(tmp_path)
    out = seed_harness.actions.execute(
        {"tool": "run", "args": {"cmd": 'python -c "import mod; print(mod.x)"'}}, state
    )
    assert out.startswith("exit code 0") and "1" in out


def test_unknown_tool(tmp_path, seed_harness):
    state = make_state(tmp_path)
    assert seed_harness.actions.execute({"tool": "teleport"}, state).startswith("ERROR")
