"""Run three fresh trials and print a JSONL audit trail on stdout."""
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
ORIGINAL = ROOT / "original"
FUNCTIONS = {"shipping.py": "shipping_fee", "checkout.py": "order_total"}
MODEL = "qwen2.5-coder:7b"
CLIENT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
REQUEST = """Extend the checkout system. All money is nonnegative integer cents.
shipping_fee must accept optional express=False. Empty orders always ship free.
For other orders, express adds 450 cents to the existing standard fee (even above
the free standard shipping threshold). order_total must accept optional express=False
and credit=0. Credit pays only for merchandise, down to zero. Calculate shipping
on the original subtotal. Checkout must delegate shipping to the existing imported
shipping_fee and forward express. Existing calls with only subtotal must still work.

Return a single JSON object with an "implementation" summary string and a "files"
object mapping the two exact original filenames to their complete modified Python
source strings. Use ordinary line breaks in the decoded source. Keep the existing
one function per module and the one import as written. Inside functions use only
integer addition/subtraction, boolean comparisons, conditionals, local variables,
and optionally min/max. Use literal defaults. Omit annotations and decorators.
No file access, networking, shell, or other imports."""

NODES = (ast.arguments, ast.arg, ast.If, ast.Return, ast.IfExp, ast.Assign, ast.AugAssign,
         ast.Expr, ast.Constant, ast.Name, ast.Load, ast.Store, ast.Compare, ast.Lt,
         ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.BoolOp, ast.And, ast.Or,
         ast.UnaryOp, ast.Not, ast.USub, ast.BinOp, ast.Add, ast.Sub, ast.Call, ast.keyword)


def inspect_file(name, source):
    # Reject encoding cookies so import will parse the same UTF-8 text we inspect.
    if any(re.search(r"coding[:=]", line) for line in source.splitlines()[:2]):
        raise ValueError(f"{name}: encoding declarations are prohibited")
    tree = ast.parse(source, filename=name)
    compile(tree, name, "exec")  # includes compile-time scope and signature checks
    body = list(tree.body)
    if name == "checkout.py":
        imp = body.pop(0) if body else None
        if not (isinstance(imp, ast.ImportFrom) and imp.level == 0 and imp.module == "shipping"
                and [(a.name, a.asname) for a in imp.names] == [("shipping_fee", None)]):
            raise ValueError(f"{name}: expected the original shipping_fee import")
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef):
        raise ValueError(f"{name}: expected one function")
    fn = body[0]
    if fn.name != FUNCTIONS[name] or fn.decorator_list or fn.returns or fn.type_params:
        raise ValueError(f"{name}: unexpected function header")
    nodes = list(ast.walk(fn))[1:]
    args = fn.args
    if (args.vararg or args.kwarg or any(a.annotation for a in nodes if isinstance(a, ast.arg))
            or any(d is not None and (not isinstance(d, ast.Constant)
                                      or type(d.value) not in (bool, int))
                   for d in args.defaults + args.kw_defaults)):
        raise ValueError(f"{name}: expected simple parameters with literal defaults")
    local = {n.arg for n in nodes if isinstance(n, ast.arg)}
    local.update(n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
    calls = {"min", "max"} | ({"shipping_fee"} if name == "checkout.py" else set())
    docs = {n.value for n in nodes if isinstance(n, ast.Expr)}
    for n in nodes:
        if type(n) not in NODES:
            raise ValueError(f"{name}: prohibited syntax {type(n).__name__}")
        if isinstance(n, ast.Constant) and type(n.value) not in (bool, int):
            if not (n in docs and type(n.value) is str):
                raise ValueError(f"{name}: expected an integer or boolean")
        if isinstance(n, ast.Name) and (n.id.startswith("__") or n.id not in local | calls):
            raise ValueError(f"{name}: prohibited name {n.id}")
        if isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in calls):
            raise ValueError(f"{name}: prohibited call")


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def validate(raw, originals):
    obj = json.loads(raw, object_pairs_hook=unique)
    if not (isinstance(obj, dict) and set(obj) == {"implementation", "files"}
            and isinstance(obj["implementation"], str) and obj["implementation"].strip()
            and isinstance(obj["files"], dict) and set(obj["files"]) == set(FUNCTIONS)):
        raise ValueError("expected implementation summary and both exact original paths")
    for name, source in obj["files"].items():
        if not isinstance(source, str) or not source.strip() or source == originals[name]:
            raise ValueError(f"{name}: expected complete modified source")
        inspect_file(name, source)
    return obj["files"]


def check(directory):
    proc = subprocess.run([sys.executable, "-I", "-S", "-B", ROOT / "checks.py", directory],
                          cwd=directory, capture_output=True, text=True, timeout=5)
    if proc.returncode:
        raise ValueError(proc.stderr.strip() or f"test worker exit {proc.returncode}")
    return json.loads(proc.stdout)


def api(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:11434/api/" + path,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"})
    with CLIENT.open(req, timeout=300) as response:
        return json.load(response)


def emit(**fields):
    print(json.dumps(fields), flush=True)


def run():
    originals = {name: (ORIGINAL / name).read_text() for name in FUNCTIONS}
    prompt = REQUEST + "\nOriginal files:\n" + json.dumps(originals, indent=2)
    for name, source in originals.items():
        inspect_file(name, source)
    control = check(ORIGINAL)
    if any(c["ok"] != (c["group"] == "regression") for c in control):
        raise RuntimeError("original control did not match expected outcomes")
    emit(event="setup", version=api("version"), models=api("tags"), control=control,
         initial_prompt=prompt, checks_sha256=hashlib.sha256((ROOT / "checks.py").read_bytes()).hexdigest())
    for trial, seed in enumerate((11, 22, 33), 1):
        current = prompt
        for attempt in (1, 2):
            start = time.perf_counter()
            row = dict(event="attempt", trial=trial, attempt=attempt, seed=seed)
            result = api("generate", dict(model=MODEL, prompt=current, format="json", stream=False,
                         options=dict(num_ctx=8192, num_predict=1024, seed=seed, temperature=0.4)))
            row["generation_s"] = round(time.perf_counter() - start, 4)
            row.update({k: result.get(k) for k in ("prompt_eval_count", "eval_count", "total_duration",
                       "load_duration", "prompt_eval_duration", "eval_duration", "done_reason")})
            row["raw"] = result["response"]
            loaded = next(m for m in api("ps")["models"] if m["name"] == MODEL)
            row["context"] = loaded["context_length"]
            if row["context"] != 8192:
                emit(**row)
                raise RuntimeError("context mismatch")
            try:
                files = validate(row["raw"], originals)
                row["inspected"] = True
                with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                    target = shutil.copytree(ORIGINAL, Path(tmp) / "project")
                    for name, source in files.items():
                        (target / name).write_text(source, encoding="utf-8")
                    test_start = time.perf_counter()
                    try:
                        row["tests"] = check(target)
                    finally:
                        row["tests_s"] = round(time.perf_counter() - test_start, 4)
                failures = [c for c in row["tests"] if not c["ok"]]
                if failures:
                    raise ValueError("\n".join(f"{c['case']}: {c['detail']}" for c in failures))
            except (ValueError, SyntaxError, subprocess.TimeoutExpired) as exc:
                row["feedback"] = f"{type(exc).__name__}: {exc}"
            row["elapsed_s"] = round(time.perf_counter() - start, 4)
            emit(**row)
            if "feedback" not in row:
                break
            current = (prompt + "\nPrevious response:\n" + row["raw"] + "\nVerifier feedback:\n"
                       + row["feedback"] + "\nCorrect the implementation. Return the full JSON again.")


if __name__ == "__main__":
    run()
