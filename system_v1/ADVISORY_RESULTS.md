# Checkout workflow with advisory planning

The original user request governs implementation and acceptance. The Lead produces a scoped checklist. The Architect independently analyzes the original inputs and then reconciles the two analyses into a numbered plan. The Lead reviews it once. A valid semantic objection from either role becomes an investigation priority. A malformed response or invalid reference still fails validation.

The planning handoff records each priority with its source, requirement ID, step ID, discrepancy and requested correction. The event stream distinguishes `plan_agreed` from `plan_with_disagreements`. Development begins in either case. The Developer, Reviewer and final verifiers receive the priorities, original request, advisory items and plan. Neither a planning objection nor a planning endorsement decides the final outcome.

The Developer still has one initial attempt and at most one revision. Both modified files must pass the existing path, syntax and AST inspection before running the independent checkout tests. Approval requires the complete passing suite, a favorable code review, and separate Lead and Architect approvals on the same candidate. Each final verifier must cite evidence for the original request and every advisory item. Its structured deviations list records the item ID, candidate behavior and basis in the request. A deviation can justify departing from an agent interpretation; the original request itself cannot be selected as a deviation target.

## Files

| File | Change |
|---|---|
| `advisory.py` | Adds the active planning handoff, request-authoritative role instructions and final deviation schema. |
| `planning.py` | Extracts the planning review instruction and handoff so both planning policies share the original validated analysis and reconciliation. The historical class retains its consensus and bounded planning revision behavior. |
| `workflow.py` | Selects the active class at the existing CLI entry point, uses its role instructions and final schema, and logs the actual planning status. Both historical workflow classes keep their original defaults. |
| `test_advisory.py` | Adds six deterministic tests covering disputed and agreed handoffs, justified departures, malformed planning, failed tests, reviewer and final vetoes, unsafe revisions and unchanged code. |
| `advisory_trial.jsonl` | Contains this trial's full event stream, model requests and responses, timings, token usage and outcome. |
| `ADVISORY_RESULTS.md` | Records the current workflow, commands, deterministic and live results. |

## Commands and deterministic results

Run from the project root. The measured live command used shell noclobber to protect prior records.

```sh
python3 -B -m unittest -v system_v1.test_workflow system_v1.test_planning system_v1.test_advisory
set -C
python3 -B -m system_v1.workflow > system_v1/advisory_trial.jsonl
```

**25 tests passed in 2.272 seconds** before the live command ran. All 19 historical tests ran with their original code. The new tests mock the model replies and exercise the active workflow and real fixture verifier. They include a passing implementation whose final verifiers document a plan deviation, plus failures where an approval or favorable explanation cannot override a failed gate.

## Live results

**Outcome:** development and review reached; no accepted implementation. The one live trial ended with `implementation attempts exhausted` (exit 1). All seven calls used local Qwen2.5-Coder 7B and verified an active 8192-token context.

| Role and decision | Prompt tokens | Output tokens | Call seconds |
|---|---:|---:|---:|
| Lead Engineer produced scoped requirements | 678 | 312 | 141.506 |
| Architect independently analyzed the originals | 537 | 281 | 111.298 |
| Architect proposed six steps and flagged an unresolved credit objection | 1372 | 363 | 164.061 |
| Lead declined plan endorsement | 1338 | 136 | 88.845 |
| Developer submitted both modified files | 1463 | 335 | 165.051 |
| Reviewer rejected the first candidate | 2695 | 344 | 205.229 |
| Developer resubmitted the same candidate | 2944 | 335 | 160.639 |
| **Tokens across calls** | **11027** | **2106** | |

**Total workflow time was 1036.846 seconds (17 min 16.846 s).** Call times include the loaded-context check. Inspection and the test worker run outside these call times.

The Architect and Lead raised the same R5/P3 objection about how store credit should apply. The request expressly limits credit to merchandise. The trace preserved both sources as B1 and B2, marked the plan as disputed and advanced directly to implementation. Both the Developer and Reviewer received those priorities.

The Developer modified checkout to subtract credit from merchandise and delegated shipping on the original subtotal. In shipping it retained an early zero return for a subtotal at or above 5000 cents. That branch skipped the express surcharge. The first candidate passed inspection, **6/6 regression cases and 8/10 change cases**. The test worker took **0.203 s**.

| Failed live case | Expected cents | Returned cents |
|---|---:|---:|
| Express shipping on subtotal 5000 | 450 | 0 |
| Order total on subtotal 7000, express, credit 1000 | 6450 | 6000 |

The Reviewer rejected the candidate. Its findings repeated the credit concern and restated the express rule without identifying the early return, even though its evidence claimed express was handled correctly. The revision received the exact failures and the review. It returned identical code and summary. Unchanged-code detection rejected it before a second test run or review. Neither final verifier was called, so there are no live final decisions or deviation findings.

The planning handoff worked on a live disputed plan. The observed implementation limitation was recovering from a concrete failed test; valid structured feedback also did not ensure a correct diagnosis. Final verification with a justified departure was exercised deterministically. This one checkout trial provides development evidence only. Historical fixtures, tests, reports and prior trace digests matched the initial inspection. No additional trial was run.
