"""Harness module 2 of 4: agent control.

Decides whether the turn loop keeps going. The optimizer may edit this file.
Public interface: should_continue(state) -> bool
"""

import json

MAX_TURNS = 12


def should_continue(state):
    return state.turn < MAX_TURNS


# A reasonable idea that was never wired in: should_continue never calls it.
def detect_loop(state, window=3):
    recent = [json.dumps(step.action, sort_keys=True) for step in state.history[-window:]]
    return len(recent) == window and len(set(recent)) == 1
