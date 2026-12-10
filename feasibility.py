"""Run with python3 feasibility.py while local Ollama is serving the installed model."""

import ast
import datetime
import json
import time
import urllib.request

MODEL = "qwen2.5-coder:7b"
API = "http://127.0.0.1:11434/api"
CLIENT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PROMPT = """Review this utility from a Python project. The inputs are integers, low <= high.
Return value if it is within the closed interval [low, high], otherwise return the
nearest endpoint. Identify the specific bug and provide the complete corrected function.

def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return low
    return value

Return one JSON object with exactly two string fields: "problem" (a diagnosis)
and "code" (plain Python source, no Markdown). Keep the signature exactly as shown.
Use conditionals, comparisons or built-in min/max. Omit annotations and decorators."""
# Fixed expected values, independent of all model responses.
CASES = [
    ((-7, -5, 4), -5), ((-5, -5, 4), -5), ((-1, -5, 4), -1),
    ((4, -5, 4), 4), ((9, -5, 4), 4), ((-2, -9, -4), -4),
    ((0, 3, 3), 3), ((3, 3, 3), 3), ((8, 3, 3), 3),
]
PARAMS = ["value", "low", "high"]
ALLOWED = (ast.FunctionDef, ast.arguments, ast.arg, ast.If, ast.IfExp, ast.Return,
           ast.Expr, ast.Constant, ast.Name, ast.Load, ast.Compare, ast.Lt, ast.Gt,
           ast.LtE, ast.GtE, ast.Eq, ast.Call)


def api(path, data=None):
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(API + path, data=body,
                                     headers={"Content-Type": "application/json"})
    with CLIENT.open(request, timeout=240) as response:
        return json.load(response)


def inspect_source(source):
    tree = ast.parse(source)
    if len(tree.body) != 1 or type(tree.body[0]) is not ast.FunctionDef:
        raise ValueError("expected a single function at module level")
    fn = tree.body[0]
    a = fn.args
    if (fn.name != "clamp" or [p.arg for p in a.args] != PARAMS or a.defaults
            or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or fn.returns
            or fn.decorator_list or fn.type_params or any(p.annotation for p in a.args)):
        raise ValueError("unexpected signature")
    for node in ast.walk(fn):
        if type(node) not in ALLOWED or isinstance(node, ast.FunctionDef) and node is not fn:
            raise ValueError(f"unexpected syntax {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in PARAMS + ["min", "max"]:
            raise ValueError(f"unexpected name {node.id}")
        if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name) and node.func.id in {"min", "max"}
            and not node.keywords and len(node.args) >= 2
        ):
            raise ValueError("unexpected call")
    return tree


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def reject_constant(value):
    raise ValueError(f"non-JSON constant {value}")


def verify(raw, row):
    row["json_valid"] = row["structure_ok"] = False
    obj = json.loads(raw, parse_constant=reject_constant)
    row["json_valid"] = True
    obj = json.loads(raw, object_pairs_hook=unique_object)
    if not (isinstance(obj, dict) and set(obj) == {"problem", "code"}
            and all(isinstance(v, str) and v.strip() for v in obj.values())):
        raise ValueError("unexpected response structure")
    row["structure_ok"] = True
    tree = inspect_source(obj["code"])
    row["inspection_passed"] = True
    scope = {"__builtins__": {"min": min, "max": max}}
    exec(compile(tree, "<inspected fix>", "exec"), scope)
    failures = []
    for args, expected in CASES:
        actual = scope["clamp"](*args)
        if type(actual) is not int or actual != expected:
            failures.append([args, expected, repr(actual)])
    row.update(passed=len(CASES) - len(failures), failures=failures)


def attempt(context, seed, prompt):
    row = dict(requested_context=context, seed=seed)
    options = {"seed": seed, "temperature": 0.4, "num_predict": 512}
    if context is not None:
        options["num_ctx"] = context
    start = time.perf_counter()
    try:
        result = api("/generate", dict(model=MODEL, prompt=prompt, format="json",
                                       stream=False, options=options, keep_alive="5m"))
        row["wall_s"] = round(time.perf_counter() - start, 3)
        for key in ("prompt_eval_count", "eval_count", "total_duration", "load_duration",
                    "prompt_eval_duration", "eval_duration", "done_reason"):
            row[key] = result.get(key)
        row["raw"] = result["response"]
        try:
            loaded = next(m for m in api("/ps")["models"] if m["name"] == MODEL)
            row["loaded_context"] = loaded["context_length"]
        except Exception as exc:
            row["context_error"] = repr(exc)
        verify(row["raw"], row)
    except Exception as exc:
        row.setdefault("wall_s", round(time.perf_counter() - start, 3))
        row["error"] = repr(exc)
    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    print(json.dumps(dict(start=datetime.datetime.now().astimezone().isoformat(),
                          version=api("/version"), models=api("/tags"))), flush=True)
    for ctx in (None, 8192):
        for sample_seed in (11, 22, 33):
            attempt(ctx, sample_seed, PROMPT)
    # Synthetic repository context to exercise the extra input capacity.
    notes = "\n".join(f"# Module {i}: validate integer sensor readings before storage."
                      for i in range(350))
    attempt(8192, 11, notes + "\n\n" + PROMPT)
