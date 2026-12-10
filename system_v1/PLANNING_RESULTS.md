# Planning gate update

The CLI uses the existing four roles, fixture, verifier, development and approval gates. This change replaces the planning stage used by the CLI. It permits one first plan and one revision. Development still requires Lead consent and zero unresolved issues from the Architect.

## Changes

| File | Reason |
|---|---|
| `workflow.py` | Select the updated planner at the existing CLI entry point. |
| `planning.py` | Group general rules separately from condition/effect pairs, assign IDs before consent, validate objections, and check the single revision. |
| `test_planning.py` | Exercise planning references, revision coverage, unchanged steps, scope, gate failure and handoff to development. |
| `planning_trial.jsonl` | Preserve the new live event stream, prompts, responses, decisions, and measurements. |
| `PLANNING_RESULTS.md` | Document the changes, commands and results. |

The Lead and Architect still see only the request and original files in their independent analyses. Requirements, constraints and acceptance criteria get R, C and A IDs. Overlooked requirements get O IDs and ordered steps get P IDs. These IDs are fixed before Lead review and carried into development and final verification. Each planning objection must identify an existing requirement and disputed step, describe the discrepancy and request a correction.

The revision prompt includes the rejected plan and every objection. The revision must retain the same step IDs, edit each disputed step, and explain the edit under each assigned objection ID. The next Lead review receives those responses alongside the issues. New detail can be added within an existing step. An unchanged set of instructions, including changes only in case, whitespace or order, fails before a second consent call. A change in wording can pass the text check; the Lead still judges whether it resolves the discrepancy.

The existing CLI command selects `system_v1.planning.PlanningWorkflow`. For programmatic use, instantiate that class. The original `system_v1.workflow.Workflow` class remains available to the historical tests, including their original free-text objection case. Both classes use the same implementation and final approval code.

## Deterministic tests

```sh
python3 -B -m unittest -v system_v1.test_workflow system_v1.test_planning
```

**19 passed in 1.200 s** (12 original and 7 new). The new integration test took an approved plan through the real fixture verifier and both final decisions with mocked model replies. The tests for failed planning gates used mocked submissions and checked that invalid or unchanged revisions could not advance.

## Live trial

Run once from the project root, with shell noclobber enabled to protect existing evidence.

```sh
set -C
python3 -B -m system_v1.workflow > system_v1/planning_trial.jsonl
```

**Outcome: failed during planning, exit status 1.** All five calls used the local Qwen2.5-Coder 7B model with a verified 8192-token context. Total elapsed time was **350.165 seconds**. Ollama reported **5572 prompt tokens** and **1364 output tokens**.

| Live state transition | Decision or observation | Prompt tokens | Output tokens | Call seconds |
|---|---|---:|---:|---:|
| Start → Lead requirements | Two general rules, three conditional rules, five constraints and three acceptance criteria | 678 | 312 | 75.796 |
| Independent Architect analysis | Identified original-subtotal shipping and merchandise-only credit | 537 | 281 | 60.658 |
| Reconcile → plan submitted | Six numbered steps, two additional requirement IDs, one unresolved objection | 1372 | 363 | 89.964 |
| Lead consent → disputed | Rejected. The Lead cited R5 and P3 and requested the same correction as the Architect. | 1337 | 130 | 45.574 |
| Architect revision → failed | Supplied responses for B1 and B2 and cleared the unresolved list. All six step texts were identical to the rejected draft. | 1648 | 278 | 78.168 |

The disagreement concerned whether the request specified how credit applies. The request explicitly restricts credit to merchandise, and P5 already specified that behavior. Both agents' objections cited P3, the shipping-calculation step, and inaccurately characterized the request. The Architect claimed it corrected the step. Comparing the parsed step maps confirmed exact equality. The workflow recorded `ValueError: unchanged rejected plan steps` before a second Lead consent call.

**Downstream results:** zero implementation attempts, zero candidate tests run, zero code reviews and zero final approvals. The checkout suite therefore has no live pass/fail score for this trial. Exactly one new trial was run. Its outcome shows that the gate catches a repeated plan; accurate interpretation of scope and selecting the relevant step remain model limitations. A single trial does not establish how often these problems occur.

Post-run SHA-256 checks matched the starting values for both feasibility experiments, the fixture source and tests, the original workflow tests, the original system report and its live record.
