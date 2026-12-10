# CMPSC 448 paired benchmark results — seed 11

The single-agent baseline objectively completed **2/3 tasks (66.7%)** and the multi-agent system completed **1/3 (33.3%)**. The baseline solved the interval bug and heater feature on its first attempts. The multi-agent system produced the only passing implementation of the two-file invoice change, on revision, but both final verifiers rejected it. The baseline reached its workflow success condition on two tasks; the multi-agent system received full approval on none.

## Run and verification

The following command ran once from the project root on December 8, 2026, and exited with status 0. All six runs followed the frozen runner's order, including its built-in corrections. There were no benchmark restarts or additional trials.

```sh
python3 -B -m evaluation.run benchmark --label paired-seed11 --seed 11
```

The raw trace contains 84 parseable JSONL records, exactly one score for each of the six expected task-system pairs, and one terminal `benchmark_finished` event. The recorded suite hashes matched the visible and held-out case files. The call counts and token totals in each score were verified against the individual model responses. Raw file size was 201,768 bytes; SHA-256 was `1774d42c06fd23ff95101f88c67f273be8d4d08057a6f0acaf7c0aa020a8b1a2`. [Complete raw benchmark](benchmark-paired-seed11.jsonl)

Both systems received fresh copies of the same originals and request for each pair. All 23 calls used local Ollama with Qwen2.5-Coder 7B, a verified 8192-token context, temperature 0.2 and seed 11. Both systems had the same structured candidate format, 1280-token candidate output limit, source restrictions, five-second isolated test worker, and at most two implementation attempts. The multi-agent system additionally performed analysis, advisory planning, review and final verification as its gates allowed. The baseline stopped when its candidate passed inspection and the visible tests. Running order was single then multi for overlap, multi then single for heater, and single then multi for invoice. [Frozen protocol and task controls](README.md)

Objective completion required the last submission to pass all visible and held-out cases in post-workflow scoring. An absent or inspection-rejected final submission counted as an incomplete task; its behavioral accuracy and regression failure count were unmeasured. Held-out cases supplied no feedback during implementation or revision.

## Task outcomes

Fractions count passed cases out of cases executed during terminal scoring. **UM** means unmeasured. Agent approvals do not apply to the baseline.

| Task | System | Objective completion | Visible regression | Visible change | Held-out regression | Held-out change | Workflow status and approvals |
|---|---|---|---:|---:|---:|---:|---|
| Overlap bug fix | Single | Yes | 3/3 | 3/3 | 2/2 | 4/4 | `visible_tests_passed` |
| Overlap bug fix | Multi | No | UM | UM | UM | UM | `failed`; inspection blocked review and final votes |
| Heater feature | Multi | No | UM | UM | UM | UM | `failed`; invalid planning reference blocked development |
| Heater feature | Single | Yes | 3/3 | 4/4 | 2/2 | 4/4 | `visible_tests_passed` |
| Multi-file invoice | Single | No | UM | UM | UM | UM | `failed`; inspection blocked testing |
| Multi-file invoice | Multi | Yes | 3/3 | 4/4 | 2/2 | 4/4 | `failed`; Reviewer approved revision, Lead and Architect both rejected |

The baseline had two scorable final submissions. It passed **13/13 visible** and **12/12 held-out** cases on those submissions, with 0/6 visible and 0/4 held-out regression failures. The multi-agent system had one scorable final submission. It passed **7/7 visible** and **6/6 held-out** cases, with 0/3 visible and 0/2 held-out regression failures. Each system had 18 planned held-out cases across the three tasks. Measured held-out accuracy was 100% for each system, over different tasks and coverage (12/18 evaluated for single, 6/18 for multi). The unexecuted cases remain unmeasured.

## Decisions, failures and corrections

- **Overlap.** The baseline's first candidate passed. During multi-agent planning, the Architect and Lead both objected about reversed intervals and requested endpoint-order checks, although each interval's endpoints were already ordered by the request. Development proceeded with those objections. The inspector rejected the first submission with `ValueError: intervals.py: unsupported syntax Raise`. The Developer returned identical files on its correction, producing `ValueError: unchanged rejected source files`. Terminal scoring also rejected the prohibited syntax.
- **Heater.** The multi-agent Architect's reconciliation used the overlooked-requirement ID `O1` as a plan-step ID. Validation failed with `ValueError: $[0].step_id: unexpected value 'O1'`. No candidate or approval decision followed; terminal scoring recorded `ValueError: no structured final submission`. The baseline completed the feature in one attempt.
- **Invoice, single.** The first submission added a second function to the meter module. The inspector returned `ValueError: meter.py: expected one function named billable_units`. The correction repeated the files and was rejected as unchanged. Terminal scoring encountered the same module-shape error.
- **Invoice, multi.** The Lead disputed the plan, interpreting the bonus as additional usage. The request specified additional *included* usage. The first candidate implemented the allowance in the meter but omitted the optional argument in the statement function. It passed 3/3 visible regressions and 1/4 change cases. Three calls failed with `TypeError: invoice_units() got an unexpected keyword argument 'bonus'`, and the Reviewer rejected it. On the second attempt the Developer added the argument and forwarded it to the meter. All seven visible cases passed and the Reviewer approved. In separate final calls both Lead and Architect rejected the same candidate against advisory item `R8`, saying the bonus should increase usage. The input and expected values in the frozen request and tests support reducing billable units. Independent terminal scoring passed all 13 cases. The recorded workflow reason was `implementation attempts exhausted`.

Each system made **four implementation attempts**. The baseline made one correction (invoice), with zero objective recoveries. The multi-agent system made two corrections (overlap and invoice), with one objective recovery (invoice). No correction converted a failed attempt into full multi-agent approval. Initial invoice accuracy above refers to visible feedback only; the held-out suite scored the terminal submission.

## Time, calls and tokens

Workflow seconds cover the run through the terminal workflow decision, including in-workflow testing. Scoring seconds are additional. Prompt and output columns sum all measured calls for that task-system pair.

| Task | System | Attempts | Implementation calls | Coordination calls | Prompt tokens | Output tokens | Workflow s | Scoring s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Overlap | Single | 1 | 1 | 0 | 309 | 98 | 44.871 | 0.1915 |
| Overlap | Multi | 2 | 2 | 4 | 5,003 | 955 | 540.210 | 0.0026 |
| Heater | Multi | 0 | 0 | 3 | 2,190 | 1,075 | 410.741 | 0.0011 |
| Heater | Single | 1 | 1 | 0 | 320 | 174 | 69.836 | 0.2362 |
| Invoice | Single | 2 | 2 | 0 | 975 | 357 | 138.538 | 0.0019 |
| Invoice | Multi | 2 | 2 | 8 | 14,981 | 2,987 | 1,204.672 | 0.2356 |

| System and call category | Model calls | Prompt tokens | Output tokens | Model-call seconds |
|---|---:|---:|---:|---:|
| Single — implementation (all calls) | 4 | 1,604 | 629 | 252.965 |
| Single — coordination | 0 | 0 | 0 | 0 |
| Multi — implementation | 4 | 5,232 | 668 | 337.647 |
| Multi — coordination | 15 | 16,942 | 4,349 | 1,817.659 |
| **Multi — all calls** | **19** | **22,174** | **5,017** | **2,155.306** |

Total workflow time was **253.245 s** for single and **2,155.623 s** for multi (8.51×). Post-workflow scoring added 0.4296 s and 0.2393 s respectively. Coordination accounted for 84.3% of multi-agent model-call time. Even with four implementation calls per system, the multi-agent implementation prompts consumed more tokens because those calls also received planning and review context.

## Interpretation and limitations

The paired outcomes favored the baseline on two tasks and the multi-agent system on one. The multi-agent invoice correction provides an example of successful behavioral repair; its final votes also show how a shared misreading can block approval of a passing implementation. Overall completion and runtime in this run do not support a claim that collaboration improved performance.

These are three small, restricted projects, one model and one seed. Source inspection and protocol validation prevented behavioral measurement on three of six runs, so aggregate accuracy over executed cases is subject to selection. Finite tests establish success on the specified cases. Local server caching, fixed run order and machine conditions affect timing. The frozen design matched candidate opportunities while allowing extra coordination compute; it cannot isolate the causal effect of collaboration from those extra calls.
