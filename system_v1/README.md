# Multi-Agent Software Development and Verification System v1

This version implements a four-role development workflow for the existing two-module checkout fixture. A run starts from the original request and files. An approved candidate is available as complete file contents in the run record. The workflow leaves the originals in place.

## Run from the project root

```sh
python3 -B -m unittest -v system_v1.test_workflow
python3 -B -m system_v1.workflow
```

The second command makes live requests to the installed `qwen2.5-coder:7b` on loopback port 11434. It prints JSON Lines with each transition and response. Exit status 0 means all gates passed. Exit status 1 means the workflow did not approve a candidate. To retain another run, redirect stdout to a fresh project-local filename. Python 3.13.7, the standard library, and the existing Ollama server are sufficient.

## Decisions and information flow

| Stage | Information given to the role | Decision or artifact |
|---|---|---|
| Lead Engineer analysis | Original request and both modules | Requirements, affected files, constraints and acceptance criteria |
| Software Architect analysis | Same originals, with the Lead's response withheld | Independent observations, edge cases and proposed steps |
| Plan reconciliation | Architect receives both analyses; Lead receives the reconciled plan | Architect lists overlooked requirements, resolutions, steps and unresolved issues. Development requires an empty unresolved list and affirmative Lead consent. If disputed, the Architect and Lead get one further planning round. |
| Developer | Original request, files, reconciled plan and identified checklist items | Two complete modified files and an implementation summary |
| Code Reviewer | Original request and files, checklist, plan, actual candidate files, unified diffs and individual test outcomes | Approval with evidence, or rejection with requirement/plan ID, file, branch, observation, expected behavior and recommended correction |
| Lead and Architect final verification | Each receives the same primary evidence as the reviewer, with reviewer and peer opinions withheld | Separate decisions with an evidence entry for every checklist and plan item |

Each row involving a role uses a fresh local model call. Requirements, constraints, acceptance criteria, new requirements and plan steps receive IDs for review. The workflow tracks the inputs, calls, planning decisions, candidate files, feedback, tests and final votes in memory. The event stream persists those records for the CLI run, including each prompt, schema and raw generated text. Call durations include checking the loaded context. The Ollama response supplies token counts and server timings in nanoseconds. A transport failure records the exception and elapsed time; usage can be unknown.

Every request specifies an 8192-token context and checks the active model afterward. The output caps in tokens are 768 for Lead analysis, 640 for independent Architect analysis, 896 for reconciliation, 480 for plan consent, 1280 for development, 1100 for review, and 1536 per final verification. All calls use seed 11 and temperature 0.2. The role schemas constrain Ollama output and the client checks the decoded types, exact keys, required evidence, decision consistency and permitted file names.

## Execution and revision gates

The existing verifier checks **both** modified modules before either is written to a fresh temporary directory under this project. The five-second test worker runs isolated Python with bytecode writes disabled. It exercises six existing behaviors and ten change cases, including delegation between modules. The workflow requires the complete passing suite, reviewer approval and both final approvals for the same candidate.

Each failed implementation gate consumes one of two implementation attempts. The revision receives the previous attempt, including available code, test results, review issues and final objections. Repeated source text or identical inspected Python syntax trees end the revision before a second test run. Failed tests veto a favorable model review. A malformed decision cannot approve a candidate. An unresolved plan, service failure, context mismatch or exhausted attempt budget yields a failed outcome. The model transport has a 300-second request timeout.

## Files

- [roles.py](roles.py) defines role instructions, response schemas and response validation.
- [workflow.py](workflow.py) owns the shared state, prompt visibility, gates, revision budget and event stream.
- [test_workflow.py](test_workflow.py) drives the workflow with mocked responses. Valid candidates use the real fixture inspector and subprocess tests.
- [live_trial.jsonl](live_trial.jsonl) contains the recorded development run.
- This README records the architecture, commands and results.

The existing `multifile/experiment.py` supplies the original request, loopback client, permitted paths, source inspector and isolated test runner. The existing fixture and independent oracle are read directly.

## Development results, December 8, 2026

**Deterministic tests:** 12 passed in 1.091 seconds. They cover successful independent approval; failed tests followed by a successful revision; failed tests overriding reviewer approval; reviewer and final-verifier vetoes; textual and formatting-only repeats; malformed JSON, paths, review issues and final evidence; prohibited source; planning reconciliation and exhaustion; context mismatch; and model and test-worker timeouts.

**Live outcome:** failed during planning, exit status 1. The 6 calls completed with valid role responses and confirmed context 8192. The Lead and Architect each saw only the originals in their first analysis. The Lead identified six requirements, both paths, four constraints and four acceptance criteria.

| Call | Role and stage | Prompt tokens | Output tokens | Elapsed s |
|---:|---|---:|---:|---:|
| 1 | Lead requirements | 535 | 277 | 68.388 |
| 2 | Architect independent analysis | 496 | 246 | 53.973 |
| 3 | Architect reconciliation | 1032 | 230 | 59.087 |
| 4 | Lead plan consent, rejected | 939 | 75 | 29.016 |
| 5 | Architect revised reconciliation | 1324 | 230 | 49.554 |
| 6 | Lead plan consent, rejected | 939 | 75 | 15.910 |

The Architect's plan described computing shipping on the original subtotal specifically when express was true. The original request applies that rule to every order. The Lead's stated objection was that the *express* case was missing, although the plan explicitly mentioned it. After receiving that objection, the Architect returned an identical plan, and the Lead repeated the rejection. The planning budget expired. The entire run took **275.933 s**, with **5265 prompt tokens and 1133 output tokens**. The Developer and Reviewer received zero live calls. There was no candidate, implementation test score, or final approval.

The production workflow reached its terminal failure condition. The later stages have deterministic coverage; their live model behavior remains unverified. This is one development trial on a fixed fixture. The source restrictions and independent tests are specific to that fixture. They do not support arbitrary repository execution. JSON validation checks the presence and form of evidence; the quality of the cited reasoning remains a model judgment, as the plan objection illustrates.

The next development change worth testing is to make a planning objection cite the original requirement and the conflicting or incomplete plan step, and have the Architect identify the exact step it revised in response.

## Command record

The environment and preservation checks used `pwd`, `ls -la`, `rg --files`, `cat`, `python3 --version`, `ollama --version`, `ollama ps`, and the following checksum command before and after the work. All eight digests matched. Creation used `mkdir -p system_v1`, shell here-documents, and project-local Python edits. Log inspection used `wc -l` and read-only `python3 -B -` snippets to parse the JSONL records, sum counters, and compare proposals and decisions.

```sh
shasum -a 256 feasibility.py FEASIBILITY.md multifile/*.py multifile/*.md multifile/*.jsonl multifile/original/*.py
python3 -B -m unittest -v system_v1.test_workflow
python3 -B -m system_v1.workflow > system_v1/live_trial.jsonl
```

The redirection above records the exact measured command. Reusing it overwrites the saved trial.
