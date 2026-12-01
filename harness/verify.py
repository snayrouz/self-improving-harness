"""Harness module 4 of 4: verification and recovery.

Runs when the model asks to finish and may block the exit with a reason the model
will see. The optimizer may edit this file.
Public interface: pre_stop_check(state) -> (allowed: bool, reason: str)
"""


def pre_stop_check(state):
    # Seed behaviour: a pass-through stop hook. The agent may always finish.
    return True, ""
