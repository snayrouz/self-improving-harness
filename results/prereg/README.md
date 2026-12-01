# Artifacts from the pre-registered experiment

Raw outputs of the runs reported in [docs/EXPERIMENTS.md, section 5](../../docs/EXPERIMENTS.md#5-pre-registered-experiment),
under the protocol in [docs/PROTOCOL.md](../../docs/PROTOCOL.md). Saved as produced.

| File | What it is |
|---|---|
| `treatment_round{1,2,3}_actions.py` | The three patches Opus 5.5 proposed in the treatment arm (all rejected) |
| `control_first_run_round2_actions.py` | The one patch proposed in the first control run (rejected); see the deviation note |
| `treatment_gate_log.jsonl` | Every gate check and number, per round, treatment arm |
| `control_first_run_gate_log.jsonl` | The same, first control run |
| `exploratory_heldout.json` | Seed vs. each rejected patch on held-out tasks (exploratory, not pre-registered) |
| `console_*.log` | Console output of each run |

In the first control run, Opus returned `actions.py` unchanged in rounds 1 and 3. Those
are not included because they are identical to the seed. The rerun after the diagnosis
fix proposed nothing.
