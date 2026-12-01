"""Stage 2: propose. Turn a finding into a patch for exactly one harness module."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from evolve.diagnose import Finding

EDITABLE_MODULES = ("context", "control", "actions", "verify")

MODULE_ROLES = {
    "context": "Builds what the model sees each turn (system prompt and message history).",
    "control": "Decides whether the turn loop continues (turn caps, loop detection).",
    "actions": "Executes tool calls against the workspace and formats observations.",
    "verify": "Runs when the model asks to finish and may block the exit with a reason.",
}

PROPOSER_SYSTEM = (
    "You improve the harness of a coding agent. The model is frozen; you may only edit "
    "harness code. You return complete Python files."
)

PROPOSER_PROMPT = """Module to edit: {module}.py
Role of this module: {role}

Failure pattern seen on {count} dev task(s): {description}
Evidence from traces:
{evidence}

Current source of {module}.py:
```python
{source}
```

Rules:
- Return the complete new contents of {module}.py in a single ```python block.
- Keep every existing public function name and signature.
- Prefer a deterministic code check over adding instructions to the prompt.
- Make the smallest general change that fixes this class of failure, not these specific tasks.
- Do not reference task names, hidden tests, git history or the grader.
- Do not raise turn limits or add prompt text to buy accuracy with tokens.
"""


class ScopeError(ValueError):
    """A proposal tried to edit something outside the editable harness modules."""


@dataclass
class Proposal:
    module: str
    source: str
    title: str
    rationale: str = ""


class Proposer(Protocol):
    def propose(self, finding: Finding | None, harness_dir: Path) -> Proposal | None: ...


class ReplayProposer:
    """Replays a fixed list of proposals in order. Used by the offline demo and tests."""

    def __init__(self, proposals: list[Proposal]):
        self._queue = list(proposals)

    def propose(self, finding: Finding | None, harness_dir: Path) -> Proposal | None:
        return self._queue.pop(0) if self._queue else None


class LLMProposer:
    """Asks a model for a patch. `client` needs complete(system, messages) -> str."""

    def __init__(self, client):
        self.client = client

    def propose(self, finding: Finding | None, harness_dir: Path) -> Proposal | None:
        if finding is None or not finding.harness_bug or finding.module is None:
            return None  # abstain: nothing the harness can fix
        source = (harness_dir / f"{finding.module}.py").read_text()
        prompt = build_prompt(finding, source)
        reply = self.client.complete(PROPOSER_SYSTEM, [{"role": "user", "content": prompt}])
        code = extract_code(reply)
        if code is None:
            return None
        return Proposal(
            module=finding.module,
            source=code,
            title=f"address {finding.category}",
            rationale=finding.description,
        )


def build_prompt(finding: Finding, source: str) -> str:
    return PROPOSER_PROMPT.format(
        module=finding.module,
        role=MODULE_ROLES[finding.module],
        count=finding.count,
        description=finding.description,
        evidence="\n".join(finding.evidence) or "(none)",
        source=source,
    )


def extract_code(text: str) -> str | None:
    match = re.search(r"```python\n(.*?)```", text, re.DOTALL)
    return match.group(1) if match else None


def materialize(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Write a candidate harness: a copy of base_dir with one module replaced."""
    if proposal.module not in EDITABLE_MODULES:
        raise ScopeError(f"{proposal.module!r} is not an editable harness module")
    shutil.copytree(base_dir, out_dir, ignore=shutil.ignore_patterns("__pycache__"))
    (out_dir / f"{proposal.module}.py").write_text(proposal.source)
    return out_dir
