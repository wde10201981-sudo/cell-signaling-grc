# Cell Signaling GRC

This repository is the isolated, fresh-start prototype for the Cell Signaling GRC framework.

## Purpose

This project models one GRC cell with layered internal state, explicit relationships, and a signal-driven event system. It is intentionally small and deterministic, with no external dependencies and no real production integrations.

## Framework specification — draft for review

The proposed framework defines a common six-layer cell structure, specialized cell profiles, a versioned inter-cell signal contract, and evidence-bound AI analysis with explicit decision authority. Homeostasis is a core design requirement: cells detect deviations from authorized conditions, coordinate responses, and verify recovery through fresh evidence. This is architecture work, not an end-user application.

- [Framework foundation](docs/FRAMEWORK.md) — minimum valid cell, layer information, relationships, signal handling, AI analysis and decision boundaries.
- [Contrasting cell profiles](docs/CELL-PROFILES.md) — security assurance and identity operations, a worked exchange, and proposed acceptance cases.

The full specification remains forward-looking. A bounded two-cell exercise now tests scope, cycle timing and evidence withdrawal alongside the original skeleton. A local model probe is available; authenticated transport and production approvals remain unimplemented.

## Implemented skeleton

- One GRC cell with layered records
- Explicit relationships between records
- A signal bus that routes events through the cell
- A first synthetic demo: requirement-change impact assessment

## Folder structure

- `cell_signaling/` — framework skeleton and tests
- `README.md` — project overview

## Run the demo

```bash
python -m cell_signaling.demo
```

## Run the tests

```bash
python -m unittest discover -s cell_signaling -p 'test_*.py' -v
```


## Two-cell coverage exercise

```bash
python -m cell_signaling.coverage_demo
```

No Ollama server is needed. See [contract and limits](docs/COVERAGE-EXERCISE.md).


## Assessment contract (backend only)

The first model-independent assessment contract defines scoped input packets,
per-population control-fit/implementation/execution judgments, a separate challenge
role, and failure/staleness handling. A separate opt-in local adapter now exercises this contract.

```bash
python -m cell_signaling.assessment_demo
```

This uses four authored synthetic cases, not AI output. See
[assessment contract and limits](docs/ASSESSMENT-CONTRACT.md).


## Live local AI probe

With local Ollama running and qwen3:8b installed:

```bash
python -m cell_signaling.run_local_assessment --run
```

Runs one synthetic limited-scope assignment, saves reviewable run history to
`local-output/`, and grants no operational authority. See [Windows startup,
assessment memory and limits](docs/LOCAL-AI.md). Offline tests do not run a model.

## Deterministic responsibility assignment

Run `python -m cell_signaling.assignment_demo` without Ollama to evaluate the first versioned policy requirement against structured synthetic evidence. See [Responsibility assignment](docs/RESPONSIBILITY-ASSIGNMENT.md) for the input contract, outcome meanings and limitations. This draft pattern fits the existing cell record model and does not alter the frozen AI probes.

## Assignment plus owner eligibility

Run `python -m cell_signaling.qualified_assignment_demo` without Ollama. This new version composes the existing assignment test with scoped, dated owner-eligibility evidence and uses typed asset identities. See [Qualified assignment](docs/QUALIFIED-ASSIGNMENT.md) for the six examples, draft interpretation and evidence boundaries. Existing assignment and AI experiments remain unchanged.

## Ownership recovery loop

Run a synthetic single-asset case through detection, local assignment, escalation,
failed verification, fresh reassessment, separate approval and resumed monitoring.

```bash
python -m cell_signaling.homeostasis_demo
```

Use `--database local-output/ownership.sqlite` to retain a new SQLite journal.
See [workflow, evidence gates and boundaries](docs/HOMEOSTASIS.md).

## Phase 2 — Multi-asset ownership recovery

Run the local six-cell exercise with Python 3.11+ and SQLite with JSON support.
Choose new paths for each run. No model server or external service is required.

```powershell
python -m cell_signaling.fleet_demo --assets 10000 --database local-output/fleet.sqlite
python -m cell_signaling.fleet_dashboard local-output/fleet.sqlite local-output/fleet.html
python -m unittest discover -s cell_signaling
```

Open the HTML file in a browser. The completed exercise shows 35 closed cycles
and a return to monitoring. See [Phase 2 operations and limits](docs/FLEET.md)
for a walkthrough of the incident, monitoring, replay and scale measurements.

## Sprint 3.1 — Versioned policy requirements

Run `python -m cell_signaling.requirement_demo` for a synthetic annual-to-quarterly
access review change. See [the model and 15 policy patterns](docs/REQUIREMENTS.md).
This sprint defines inputs and revision checks. The fleet continues to run its
existing ownership evaluator.

## Sprint 3.2 — Deterministic policy evaluation

Run `python -m cell_signaling.policy_demo` to evaluate one synthetic case for
each of the 15 patterns. See [evidence and decision rules](docs/EVALUATION.md).
The evaluator is standalone and produces draft findings only.

## Sprint 3.3 — Multiple requirements per asset

Run `python -m cell_signaling.portfolio_demo --assets 100` for a temporary
exercise. See [portfolio operations](docs/PORTFOLIO.md) for the persistent
10,000-asset demonstration and independent recovery workflows.

## Sprint 3.4 — Policy hierarchy and change impact

Run `python -m cell_signaling.impact_demo` to trace a proposed quarterly review
requirement through mapped records and portfolio assessments.
See [impact reports and limitations](docs/IMPACT.md).

## Sprint 3.5 — Local policy extraction

Run `python -m cell_signaling.policy_extraction` for an authored offline example.
See [local Qwen setup and review](docs/POLICY-EXTRACTION.md) before using --run.
