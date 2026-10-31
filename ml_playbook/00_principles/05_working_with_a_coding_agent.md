# Principle 5: Working with a coding agent on an ML project

This is the operating model that worked: the human sets goals, constraints and go/no-go decisions; the
agent measures, builds, tests and documents; both share a written state that survives context resets.

## The shared state (three files the agent must keep current)
| File | Purpose | Updated when |
|---|---|---|
| `CLAUDE.md` (or `AGENT.md`) | the contract: task, hard rules, metric, layout, conventions, approved models | rarely; when a rule changes |
| `PROGRESS.md` | phase table with status and key numbers; dataset facts; findings that changed the plan; submission log; artifact paths; runtime / memory table; open issues | after every phase and every experiment |
| `reports/experiments.md` | one line per experiment: date, change, validation metric ± std, secondary metric, verdict | after every experiment, including failures |

Templates are in `templates/`.

## Phases with acceptance checks
Split the work into numbered specs (`specs/00_eda.md` … `specs/07_packaging.md`). Each spec has:
- **Inputs** (exact schema of the previous phase's artifacts);
- **Steps**;
- **Outputs** (artifact paths and schema);
- **Acceptance checks** (numbers that must be reached, tests that must pass, validator that must say PASS);
- **Do not** (the traps for this phase).

The standard prompt per phase:
> Read PROGRESS.md, then implement specs/0X completely. Run every acceptance check in the spec, then update
> PROGRESS.md and reports/experiments.md. Ask me only if a spec assumption turns out false on the real data.

## What the human decides (the agent must ask)
- adding a model or dependency outside the approved list;
- changing the output contract;
- spending more than ~1 h on something not in a spec;
- any trade-off between the metric and a secondary criterion (e.g. candidate-set size);
- when to submit, and when to stop.

## What the agent decides (and records)
- how to adapt when a measured fact contradicts the spec (record under "Findings that changed the plan");
- knob values, chosen by the paired rule on validation, with the measurement stored next to the knob;
- rejecting a change that does not beat noise, and logging it as a negative result.

## Habits that saved the project
- **A valid submission on day 1**, then improve. Every later change is compared against a known baseline.
- **Backups of model artifacts before a retrain** (`artifacts/phase03_backup/`), so a failed experiment can
  be rolled back in one command.
- **Every leaderboard upload archived** with its outputs, config and git hash (`submissions/<timestamp>/`).
- **Byte-for-byte checks:** a refactor or a disabled feature must reproduce the previous output exactly;
  otherwise something else changed too.
- **Honest logs:** when a public score was logged wrongly (0.977 instead of 0.963), it was corrected in place
  with a note, and the gap analysis followed from the corrected number.
- **Plain-language explanations on request:** the human should always be able to ask "what will you do,
  in simple words" and "who does what next" before a phase starts.

## Prompts that work well
- "Read the spec and its amendment, then the previous phase's Outputs section, and tell me in five lines
  what you will build and what could break it."
- "Before changing X, measure how much of the loss X is responsible for."
- "Is this gain real? Show the per-fold differences."
- "Give me the exact steps for my part (upload, click, run) and what to paste back."
- "Prepare the final package, list what is inside and what was checked."
