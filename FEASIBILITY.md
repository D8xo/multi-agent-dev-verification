# Local model feasibility

On December 8, 2026, the local Ollama server ran Qwen2.5-Coder 7B at both 4096 and 8192 tokens. On the same short code review, all six responses satisfied the requested JSON structure. Four contained executable fixes that passed every test. The same seed produced invalid Python at both context sizes.

## Setup and reproduction

The project directory was initially empty. The host reported Apple M2, arm64, 16 GiB RAM, macOS 26.3.1, Python 3.13.7, Git 2.50.1 (Apple Git-155), and Ollama 0.40.21 (CLI and server). The installed model was `qwen2.5-coder:7b`, Q4_K_M, digest `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`.

With this model installed and Ollama serving on port 11434, run the following in the project directory.

```sh
python3 feasibility.py
```

The standard-library script sends sequential, non-streaming requests to the loopback API with proxies disabled. It prints one setup record followed by one JSON record per attempt, including the raw response, wall time in seconds, Ollama token counts and server durations in nanoseconds, inspection or test outcomes, and errors. Read the individual records to determine success. The script continues after individual failures.

## Method

- The short task was to diagnose and fix an integer clamp that returned the lower endpoint when the input exceeded the upper endpoint. Nine expected results were fixed in the script before generation and withheld from the model. They cover below-range, endpoint, interior, above-range, negative-only range, and equal-endpoint cases. The original function passed 7/9. For inputs `(9, -5, 4)` and `(-2, -9, -4)` it returned −5 and −9 instead of 4 and −4.
- Each short request used the same prompt, Ollama JSON mode, temperature 0.4, output limit 512 tokens, and one of three paired seeds. The default group omitted `num_ctx`. The second group supplied `num_ctx=8192`. The script checked the loaded model's `context_length` via `/api/ps` after every generation. Separate `ollama ps` observations showed 100% GPU with a reported size of 4.8 GB at 4096 and 5.1 GB at 8192.
- JSON parsing, field validation, source inspection, and behavioral tests were separate checks. Before execution, the script parsed the source and checked the syntax tree against a narrow allowlist for this one function. The executor supplied only `min` and `max` as built-ins. The script neither repaired malformed source nor retried requests. Diagnoses were read from the printed responses.
- The final 8192-token request prefixed the task with 350 synthetic module comments. This tests input capacity with a coding request at the end. It does not measure retrieval of dispersed information across real files.

## Measurements

Wall time covers the generation HTTP request through reading and decoding its response. Load time is Ollama's reported load duration rounded to seconds at three decimal places and is included in wall time. Token columns are the API's prompt and output evaluation counts.

| Loaded context | Input | Seed | Prompt tokens | Output tokens | Wall s | Load s | JSON and fields | Inspected code and tests |
|---:|---|---:|---:|---:|---:|---:|---|---|
| 4096 | Short | 11 | 163 | 73 | 23.295 | 7.645 | Pass | 9/9 |
| 4096 | Short | 22 | 163 | 74 | 14.520 | 0.002 | Pass | 9/9 |
| 4096 | Short | 33 | 163 | 81 | 15.613 | 0.001 | Pass | Syntax error, skipped |
| 8192 | Short | 11 | 163 | 73 | 21.484 | 5.942 | Pass | 9/9 |
| 8192 | Short | 22 | 163 | 74 | 13.589 | 0.001 | Pass | 9/9 |
| 8192 | Short | 33 | 163 | 81 | 15.247 | 0.002 | Pass | Syntax error, skipped |
| 8192 | Long | 11 | 4953 | 73 | 99.702 | 0.002 | Pass | 9/9 |

All seven diagnoses correctly identified the wrong endpoint. Each of the five executable fixes changed the above-range branch to `return high` and passed all nine cases. In the two seed-33 responses, the JSON decoded successfully, but the source still contained literal backslash-n sequences between Python statements. Parsing raised `SyntaxError: unexpected character after line continuation character`. Both responses were rejected before execution. Every generation reported a stop reason of `stop`.

The long request processed 4953 prompt tokens, exceeding the default window even before generation. Ollama spent 85.510 seconds evaluating that prompt and 14.163 seconds generating 73 output tokens. No model was loaded before the experiment. The first request in each context group incurred substantial load time, and later short requests reused an identical prompt. These three paired samples do not establish a speed advantage for either window.

## Decision and next step

Use 4096 for short feasibility tasks and request 8192 when the input needs the space. Structured output worked for this prompt in JSON mode, but valid fields alone would have admitted two unusable fixes. Before building agents, repeat the single-model check on a small real multi-file change with independent tests and measure whether one retry informed by the syntax error recovers malformed code. This experiment used one function, three short-prompt seeds, and one synthetic long prompt.

## Commands executed

The environment checks used `pwd`, `ls -la`, `rg --files --hidden -g '!.git'`, `python3 --version`, `git --version`, `ollama --version`, `uname -sm`, `sysctl -n hw.memsize`, `sysctl -n machdep.cpu.brand_string`, `sw_vers`, and `ollama ps`. A Python one-liner read the local timestamp. The following API checks confirmed the model was installed and initially unloaded.

```sh
curl --noproxy '*' -sS --max-time 5 http://127.0.0.1:11434/api/tags
curl --noproxy '*' -sS --max-time 5 http://127.0.0.1:11434/api/ps
```

Shell here-documents wrote the two project files. The experiment command was `python3 feasibility.py`. A separate `python3 -B -` invocation extracted the original function from the prompt, inspected it, and checked its outputs against the same nine cases. The following reproduces that control.

```sh
python3 -B - <<'PY'
from feasibility import CASES, PROMPT, inspect_source
source = PROMPT[PROMPT.index('def clamp('):PROMPT.index('\n\nReturn one JSON')]
scope = {'__builtins__': {}}
exec(compile(inspect_source(source), '<original>', 'exec'), scope)
print([(args, expected, scope['clamp'](*args)) for args, expected in CASES if scope['clamp'](*args) != expected])
PY
```
