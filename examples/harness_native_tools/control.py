"""Harness module 2 of 4: agent control.

Decides whether the turn loop keeps going. The optimizer may edit this file.
Public interface: should_continue(state) -> bool
"""

MAX_TURNS = 12


def treat_as_finish(action, state):
    # Native tool-calling convention: a reply with text and no tool call means "done".
    # It still has to pass verify.pre_stop_check like an explicit finish.
    return action.get("tool") == "invalid" and bool(action.get("args", {}).get("raw"))


def should_continue(state):
    # Seed behaviour: a plain turn cap, no loop detection.
    return state.turn < MAX_TURNS
