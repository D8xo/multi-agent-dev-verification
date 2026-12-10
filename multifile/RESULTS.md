# Two-file checkout change and one correction opportunity

## Protocol

The fixture has two public functions. Shipping sets the delivery fee, and checkout combines it with the merchandise charge. The change request introduced express shipping and store credit while preserving all one-argument calls. The express surcharge is 450 cents on nonempty orders. Credit can reduce merchandise to zero. The shipping threshold uses the original subtotal, and checkout must obtain that fee from shipping.

Before any model calls, the unchanged fixture passed **6/6 regression checks** and failed **10/10 change checks**. The frozen oracle includes the free-shipping boundary, excess credit, empty orders, and a substituted fee to detect duplicated shipping logic. Neither test source nor expected outputs appeared in the initial prompt.

The local Ollama server ran three separate requests from the same original files with seeds 11, 22, and 33, JSON mode, temperature 0.4, a 1024-token output limit, and an 8192-token context. Each trial had its own history. The server and its prompt cache were shared. Each failed submission was eligible for one correction using the original prompt, that trial's previous response, and the verifier's exact feedback. Successful submissions ended their trial.

The runner checks JSON shape, duplicate keys, the exact two filenames, changed contents, Python parsing and compilation, and an AST allowlist before writing either file. The allowlist permits the fixture's original local import, two expected functions, primitive operations, and a small set of direct calls. It excludes dynamic imports, attribute access, file operations, network calls, and shell execution. The worker runs reviewed code from a fresh project-local temporary copy with isolated Python, no site initialization or bytecode writes, and a five-second timeout. This verifier is specific to the two-function fixture.

## Reproduction and records

Run from the repository root with the existing local model installed and Ollama serving on loopback.

```sh
python3 -B multifile/experiment.py
```

The runner prints JSON Lines to stdout. The measured run redirected it to [trials.jsonl](trials.jsonl), which contains the initial prompt, model metadata, control results, every raw response, per-case results for tested submissions, feedback, token counts and durations. Use a new destination when saving a rerun to preserve the measured record. The Python standard library is the only runtime dependency besides the local model server.

## Observed results

On December 8, 2026, Python 3.13.7 and Ollama 0.40.21 ran the installed `qwen2.5-coder:7b` (Q4_K_M). The active model reported 8192 tokens after each generation. An `ollama ps` snapshot showed 5.1 GB and 100% GPU. A trial counted as successful only if its inspected submission passed all 16 checks.

| Trial (seed) | Submission | Regression | Change | Prompt tokens | Output tokens | Generation s | Test worker s | Total attempt s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 (11) | Initial | 6/6 | 6/10 | 319 | 215 | 52.693 | 0.122 | 52.821 |
| 1 (11) | Correction | 6/6 | 6/10 | 671 | 230 | 50.808 | 0.153 | 50.970 |
| 2 (22) | Initial | 6/6 | 7/10 | 319 | 299 | 57.566 | 0.120 | 57.694 |
| 2 (22) | Correction | 6/6 | 7/10 | 722 | 299 | 62.707 | 0.120 | 62.834 |
| 3 (33) | Initial | 6/6 | 8/10 | 319 | 281 | 52.131 | 0.118 | 52.258 |
| 3 (33) | Correction | 6/6 | 8/10 | 677 | 281 | 57.844 | 0.125 | 57.978 |

**Initial full passes were 0/3, recovery among failed trials was 0/3, and final full passes were 0/3.** All six responses passed JSON, path, and source inspection. All six finished testing within the timeout. The final submissions passed 12/16, 13/16, and 14/16 tests respectively, including all six regressions each time. Each also passed the delegation check.

Every trial returned zero shipping at the free standard shipping threshold even when express was requested. Trial 1 also erased the delivery fee when credit covered merchandise. Trial 2 subtracted credit from the combined total, allowing excess credit to pay for shipping. Trial 3 preserved the fee on the credit cases. All three corrections returned exactly the same two source strings as their respective initial proposals. Replaying the saved source through inspection and the test worker reproduced every recorded case result.

Ollama reported 3,027 prompt tokens and 1,605 output tokens across the six generations. Client-observed generation took 333.749 seconds in total. The six complete attempts took 334.554 seconds in aggregate, inclusive of generation, context verification, inspection and tests. These sums exclude setup and the later verification replay.

## Interpretation and recommendation

Qwen integrated the two modules and maintained existing behavior, but failed to combine all pricing rules in any trial. This was one small task with three seeds and one feedback format. Corrections received failing cases, so even a passing correction would need separate unseen cases to measure generalization. The experiment cannot estimate performance across repositories or establish why the model repeated its code.

For the next controlled comparison, keep this fixture, oracle, and retry budget fixed. Change the correction prompt to ask the model to identify the branch responsible for each failure and explain which returned value changes before emitting revised files. Compare the number of actual code changes and full recoveries against the observed 0/3.

## Files and command record

The six persistent files are `original/shipping.py`, `original/checkout.py`, `checks.py`, `experiment.py`, `trials.jsonl`, and this report. Temporary working copies were created under this directory and cleaned up.

| Purpose | Commands executed from the project root |
|---|---|
| Inspect workspace and prior experiment | `pwd`, `ls -la`, `cat feasibility.py`, `cat FEASIBILITY.md`, `shasum -a 256 feasibility.py FEASIBILITY.md` |
| Inspect local runtime | `python3 --version`, `ollama --version`, `ollama ps`, `curl --noproxy '*' -sS --max-time 5 http://127.0.0.1:11434/api/tags` |
| Create fixture, tests, runner, and report | `mkdir -p multifile/original` and shell `cat` here-documents writing the five named files |
| Establish original control | `python3 -I -S -B multifile/checks.py multifile/original` |
| Run the measured trials | `python3 -B multifile/experiment.py > multifile/trials.jsonl` |
| Monitor and verify | `wc -l multifile/trials.jsonl`, `ls -la multifile`, `python3 -B -` snippets to inspect records, probe rejection of prohibited calls/syntax/paths, replay every saved submission, and total results |
| Final file and integrity checks | `rg --files multifile` and `shasum -a 256` on the previous experiment files and independent checks |

The previous experiment's SHA-256 digests matched their pre-run values. The frozen checks digest was `8851f2e77c6f22302fc18ff6404c4ebea9fcd4cc731ec631bc379d86f0437b30`.
