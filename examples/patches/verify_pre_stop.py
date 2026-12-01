"""Harness module 4 of 4: verification and recovery.

Runs when the model asks to finish and may block the exit with a reason the model
will see. The optimizer may edit this file.
Public interface: pre_stop_check(state) -> (allowed: bool, reason: str)
"""


def pre_stop_check(state):
    changed = state.changed_files()
    if not changed:
        return False, (
            "You have not changed any files. Do not finish until you have edited the "
            "code to fix the bug."
        )
    for path in changed:
        if path.endswith(".py"):
            source = (state.workdir / path).read_text()
            try:
                compile(source, path, "exec")
            except SyntaxError as exc:
                return False, f"{path} does not compile (line {exc.lineno}: {exc.msg}). Fix it."
    return True, ""
