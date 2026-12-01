"""Harness module 2 of 4: agent control.

Decides whether the turn loop keeps going. The optimizer may edit this file.
Public interface: should_continue(state) -> bool
"""

MAX_TURNS = 12


def should_continue(state):
    # Seed behaviour: a plain turn cap, no loop detection.
    return state.turn < MAX_TURNS
