# Comparative evaluation protocol

**Preparation status.** All 33 deterministic tests passed in 4.875 seconds (25 historical, 8 new). The original/reference controls passed for every task. Model replies in workflow tests were mocked. The measured benchmark has not run; there are no comparative accuracy, token or timing results yet.

## Tasks and controls

| Task | Requested behavior | Original visible regression / change | Original held-out regression / change | Reference across both splits |
|---|---|---|---|---|
| `overlap` (bug fix) | Correct the duration of intersection for half-open intervals supplied in either order, including touching, empty and disjoint intervals. | 3/3, 0/3 | 2/2, 0/4 | 12/12 |
| `heater` (feature) | Add an optional hysteresis band and previous state to a heater controller while preserving its two-argument behavior. | 3/3, 0/4 | 2/2, 0/4 | 13/13 |
| `invoice` (multi-file modification) | Accept additional included usage in the meter and statement APIs. The statement delegates to the meter and carries forward the full prior balance. | 3/3, 0/4 | 2/2, 0/4 | 13/13 |

The independent oracles are fixed inputs and expected outputs. Each split includes regressions and change cases. The multi-file task also substitutes a provider and checks its call count, arguments and effect on the caller. Visible and held-out calls have disjoint argument sets per task. The standalone reference sources are used only by the offline control command. Across both splits the originals passed 15/15 regressions and 0/23 changes; references passed 38/38.

## Run commands

From the repository root, rerun all controls and deterministic tests without contacting Ollama:

```sh
python3 -B -m evaluation.run verify
python3 -B -m unittest -v system_v1.test_workflow system_v1.test_planning system_v1.test_advisory evaluation.test_evaluation
```

**For a later authorized benchmark**, this command runs both systems on all three tasks using the installed local Ollama model. Use a fresh label for each measured invocation:

```sh
python3 -B -m evaluation.run benchmark --label paired-seed11 --seed 11
```

Output goes to `evaluation/benchmark-paired-seed11.jsonl`, created exclusively. Each line is flushed. A completed run ends with `benchmark_finished`. An interrupted file retains its partial records. Use the six `score` records for task-level comparisons and the preceding events to audit every response, candidate, decision and failure. The run configuration records the seed and test-suite hashes.

## What is matched

Both systems read fresh original file contents for each run. They use `qwen2.5-coder:7b`, an 8192-token context checked after each call, temperature 0.2, the same selected seed, a 1280-token candidate limit and the same JSON candidate schema. Both get one initial implementation and at most one correction. Both share candidate inspection, unchanged-code detection, the visible test worker, timeout and failure feedback. Each execution uses a new project-local temporary directory containing only the permitted candidate modules. The worker uses isolated Python without site initialization or bytecode writes and has a five-second deadline.

The single-agent baseline makes implementation calls only. It ends successfully when its inspected candidate passes all visible cases. The multi-agent workflow also runs its existing independent analyses, advisory planning, review and independent final approvals. It can revise after an approval rejection even if visible tests pass. The model gets its own prior attempt and visible outcomes on correction; multi-agent coordination additionally produces review feedback. The held-out cases, outcomes, and reference source never enter either system's model inputs. The per-task execution order alternates single-first, multi-first, single-first; sessions share the local server and may benefit from its cache.

## Scoring

Scoring starts after each workflow reaches a terminal status. It takes the **last attempted submission**, including a rejected or repeated one, and independently inspects and runs it against visible and held-out suites in fresh workers. This choice avoids retrospective selection of the highest-scoring attempt. If the last attempt has no structured or executable submission, task completion is false, unmeasured scores are null, and the reason is recorded. Include such runs in the task-completion denominator; report coverage when summarizing held-out accuracy.

- `objective_complete` requires every independent visible and held-out case to pass on that submission. `heldout_accuracy` is passed cases divided by all held-out cases, including held-out regressions. Per-case records and separate visible/held-out regression failure counts allow further breakdown.
- `workflow_status` and `reason` record the system's own outcome. `agent_approval` means the full multi-agent approval chain succeeded; it is inapplicable to the baseline. A workflow can approve code that misses a held-out behavior, or reject code that passes all test cases.
- `implementation_attempts` counts candidate rounds entered. `usage` records call counts, prompt tokens, generated tokens and client-observed call seconds for candidate generation, coordination and their total. A token total is null if a call's count is unknown.
- `workflow_seconds` measures the workflow through its terminal decision, including visible testing. `scoring_seconds` measures subsequent objective scoring. Detailed events retain model-side durations, test timings, diffs, feedback and approvals. Coordination has additional computational cost even though the candidate budgets match.

## Implementation and scope

| File(s) | Purpose |
|---|---|
| `system_v1/project.py`, `system_v1/workflow.py` | Trusted project configuration and shared implementation/test path. The original checkout remains the default. The active four-agent role prompts, advisory handoff, retry limit, and approval gates are retained. |
| `evaluation/tasks.py` | Three explicit registrations, requests, public function and import allowlists, inspection and isolated test adapter. |
| `evaluation/originals/overlap/intervals.py`, `evaluation/originals/heater/thermostat.py`, `evaluation/originals/invoice/meter.py`, `evaluation/originals/invoice/statement.py` | The original source projects shown to both systems. |
| `evaluation/visible.json`, `evaluation/heldout.json`, `evaluation/references.json` | Frozen case sets and separate reference implementations. |
| `evaluation/worker.py` | Executes supplied cases against inspected modules, checks exact types/values and performs delegation probes. |
| `evaluation/baseline.py`, `evaluation/run.py` | Single-agent path, offline controls, paired execution, objective scoring and usage accounting. |
| `evaluation/test_evaluation.py`, this README | Deterministic verification and evaluation protocol. |

Adding a supported project requires trusted local configuration of the original sources, request, validator, test callable and expected visible group counts. The evaluation registry also supplies the evaluator's held-out suite. Runtime input does not select arbitrary repository paths or validators. The current evaluator supports one function per registered module, exact local imports, integer/boolean operations and simple conditionals. Its AST allowlist and process timeout are fixture-specific controls. Three small tasks, finite oracles, one seed per invocation and shared hardware/cache limit generalization and timing comparisons. Local repository access by a human is outside the model-input isolation boundary.
