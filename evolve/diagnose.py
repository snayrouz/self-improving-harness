"""Stage 1: diagnose. Group failed traces by symptom and decide who is at fault.

The key decision is harness bug versus model limit. A harness bug (quitting with
no edit, looping, tool errors) can be fixed in code. A model limit (it edited the
code but got the logic wrong) cannot, so the optimizer abstains instead of
piling on prompt text.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field

from runtime.agent import Trace

# category -> (module to edit or None, is it a harness bug?, description)
CATEGORIES: dict[str, tuple[str | None, bool, str]] = {
    "harness_error": ("control", True, "The harness itself raised an exception."),
    "loop": ("control", True, "The agent repeated the same action three or more times in a row."),
    "exit_without_edit": ("verify", True, "The agent finished without changing any file."),
    "turn_limit": ("context", True, "The agent ran out of turns before finishing."),
    "tool_errors": ("actions", True, "Two or more tool calls returned errors."),
    "wrong_fix": (None, False, "The agent edited code but hidden tests still fail."),
    "refusal": (None, False, "The API refused to respond; not something the harness can fix."),
}

# Waste in runs that still succeeded. Only used when optimizing for cost.
WASTE_CATEGORIES: dict[str, tuple[str, str]] = {
    "invalid_action": (
        "actions",
        "The model replied without a valid JSON action, and the turn was wasted.",
    ),
    "tool_errors": ("actions", "Tool calls returned errors, and those turns were wasted."),
    "loop": ("control", "The agent repeated the same action three or more times in a row."),
}


@dataclass
class Finding:
    category: str
    module: str | None
    harness_bug: bool
    description: str
    task_ids: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.task_ids)


def classify(trace: Trace) -> str | None:
    """Return a failure category, or None if the task was resolved."""
    if trace.resolved:
        return None
    if trace.exit_reason.startswith("harness_error"):
        return "harness_error"
    if trace.exit_reason == "refusal":
        return "refusal"
    if _longest_repeat(trace) >= 3:
        return "loop"
    if not trace.diff:
        return "exit_without_edit"
    if trace.exit_reason == "turn_limit":
        return "turn_limit"
    if sum(step["observation"].startswith("ERROR") for step in trace.steps) >= 2:
        return "tool_errors"
    return "wrong_fix"


def classify_waste(trace: Trace) -> str | None:
    """For a resolved run, return the main way it wasted turns, or None if it was clean."""
    if _longest_repeat(trace) >= 3:
        return "loop"
    # Judge by what the harness did with the step, not the action's label: a harness may
    # accept an unparsed reply as a normal finish (the native tool-calling convention).
    if any(
        step["action"].get("tool") == "invalid" and step["observation"].startswith("ERROR")
        for step in trace.steps
    ):
        return "invalid_action"
    if sum(step["observation"].startswith("ERROR") for step in trace.steps) >= 1:
        return "tool_errors"
    return None


def wasted_turns(trace: Trace) -> int:
    return sum(step["observation"].startswith("ERROR") for step in trace.steps)


def diagnose(traces: list[Trace], include_waste: bool = False) -> list[Finding]:
    """Cluster failures, most frequent first. Harness bugs sort before model limits on ties.

    With include_waste, resolved runs that wasted turns are clustered too, so the
    loop has something to fix when accuracy is already saturated.
    """
    groups: dict[str, list[Trace]] = defaultdict(list)
    for trace in traces:
        category = classify(trace)
        if category is None and include_waste and trace.resolved:
            waste = classify_waste(trace)
            category = f"waste:{waste}" if waste else None
        if category:
            groups[category].append(trace)

    findings = []
    for category, members in groups.items():
        if category.startswith("waste:"):
            module, description = WASTE_CATEGORIES[category.removeprefix("waste:")]
            turns = sum(wasted_turns(t) for t in members)
            description = f"{description} ({turns} wasted turns across {len(members)} runs)"
            harness_bug = True
        else:
            module, harness_bug, description = CATEGORIES[category]
        findings.append(
            Finding(
                category=category,
                module=module,
                harness_bug=harness_bug,
                description=description,
                task_ids=[t.task_id for t in members],
                evidence=[summarize(t) for t in members[:2]],
            )
        )
    findings.sort(key=lambda f: (-f.count, not f.harness_bug))
    return findings


def summarize(trace: Trace, window: int = 4) -> str:
    """A compact view of a trace for humans and for the proposer prompt.

    Shows the steps around the first error if there is one, otherwise how it ended.
    """
    lines = [f"task={trace.task_id} exit={trace.exit_reason} turns={trace.turns}"]
    errors = [i for i, s in enumerate(trace.steps) if s["observation"].startswith("ERROR")]
    if errors:
        start = max(0, errors[0] - 2)
        steps = trace.steps[start : start + window]
    else:
        steps = trace.steps[-window:]
    for step in steps:
        observation = step["observation"].replace("\n", " ")[:160]
        lines.append(f"  turn {step['turn']}: {json.dumps(step['action'])[:240]} -> {observation}")
    return "\n".join(lines)


def _longest_repeat(trace: Trace) -> int:
    longest = current = 0
    previous = None
    for step in trace.steps:
        key = json.dumps(step["action"], sort_keys=True)
        current = current + 1 if key == previous else 1
        longest = max(longest, current)
        previous = key
    return longest
