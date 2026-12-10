"""Closed task registry and inspected, project-local subprocess execution."""
import ast
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from multifile.experiment import NODES
from system_v1.project import Project

ROOT = Path(__file__).resolve().parent
RESTRICTIONS = """
Return an implementation summary and the complete contents of all listed source files.
Keep exactly the existing modules, imports and one function per module. Use simple integer
addition/subtraction, conditionals, comparisons, local variables, min/max and literal
defaults. No annotations, decorators, loops, external imports, file access or side effects."""


@dataclass(frozen=True)
class Task:
    name: str
    request: str
    functions: dict  # module stem -> public function
    imports: dict    # consumer module -> provider module

    def originals(self):
        return {m + ".py": (ROOT / "originals" / self.name / (m + ".py")).read_text()
                for m in self.functions}

    def inspect(self, files):
        if set(files) != {m + ".py" for m in self.functions}:
            raise ValueError("expected exactly the registered source paths")
        for module, function in self.functions.items():
            name = module + ".py"
            source = files[name]
            if not isinstance(source, str) or len(source) > 16000 or re.search(r"coding[:=]", source):
                raise ValueError(f"{name}: invalid size or source encoding declaration")
            tree = ast.parse(source, name)
            compile(tree, name, "exec")
            body = list(tree.body)
            calls = {"min", "max"}
            if module in self.imports:
                provider = self.imports[module]
                dependency = self.functions[provider]
                expected = ast.parse(f"from {provider} import {dependency}").body[0]
                if not body or ast.dump(body.pop(0)) != ast.dump(expected):
                    raise ValueError(f"{name}: expected the original local import")
                calls.add(dependency)
            if len(body) != 1 or type(body[0]) is not ast.FunctionDef or body[0].name != function:
                raise ValueError(f"{name}: expected one function named {function}")
            fn = body[0]
            args = fn.args
            if (fn.decorator_list or fn.returns or fn.type_params or args.vararg or args.kwarg
                    or any(d is not None and not isinstance(d, ast.Constant)
                           for d in args.defaults + args.kw_defaults)):
                raise ValueError(f"{name}: expected a simple signature and literal defaults")
            nodes = list(ast.walk(fn))[1:]
            locals_ = {n.arg for n in nodes if isinstance(n, ast.arg)}
            locals_.update(n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
            for n in nodes:
                if type(n) not in NODES or isinstance(n, ast.arg) and n.annotation:
                    raise ValueError(f"{name}: unsupported syntax {type(n).__name__}")
                if isinstance(n, ast.Constant) and type(n.value) not in (int, bool):
                    # Only standalone docstrings may contain string literals.
                    if not (isinstance(n.value, str) and ast.get_docstring(fn) is not None
                            and fn.body[0].value is n):
                        raise ValueError(f"{name}: expected an integer or boolean literal")
                if isinstance(n, ast.Name) and (n.id.startswith("__") or n.id not in locals_ | calls):
                    raise ValueError(f"{name}: prohibited name {n.id}")
                if isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in calls):
                    raise ValueError(f"{name}: prohibited call")

    def suite(self, split):
        if split not in ("visible", "heldout"):
            raise ValueError("unknown suite")
        return json.loads((ROOT / (split + ".json")).read_text())[self.name]

    def check(self, files, suite):
        self.inspect(files)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            target = Path(tmp)
            for name, source in files.items():
                (target / name).write_text(source, encoding="utf-8")
            payload = dict(functions=self.functions, imports=self.imports, cases=suite)
            proc = subprocess.run([sys.executable, "-I", "-S", "-B", ROOT / "worker.py"],
                                  cwd=target, input=json.dumps(payload), text=True,
                                  capture_output=True, timeout=5)
        if proc.returncode:
            raise ValueError(proc.stderr.strip() or f"worker exit {proc.returncode}")
        results = json.loads(proc.stdout)
        expected = [group for group, cases in suite.items() for _ in cases]
        if [r["group"] for r in results] != expected or any(type(r["ok"]) is not bool for r in results):
            raise ValueError("incomplete worker results")
        return results

    def project(self):
        visible = self.suite("visible")
        originals = self.originals()
        self.inspect(originals)
        return Project(self.request + RESTRICTIONS, originals, self.inspect,
                       lambda files: self.check(files, visible),
                       {group: len(cases) for group, cases in visible.items()})


TASKS = {t.name: t for t in [
    Task("overlap", "Fix overlap_minutes for two half-open intervals with integer endpoints and "
         "start <= end for each interval. Return their intersection duration for either argument "
         "order, including disjoint, touching and zero-duration intervals.",
         {"intervals": "overlap_minutes"}, {}),
    Task("heater", "Extend heater_on(reading, target, band=0, was_on=False) to support a "
         "nonnegative integer hysteresis band. Return True below the lower boundary, False "
         "at or above the upper boundary, and the previous boolean state between them. "
         "Boundaries are target minus/plus band. Preserve existing two-argument behavior.",
         {"thermostat": "heater_on"}, {}),
    Task("invoice", "Add optional bonus=0 to both metering functions. Additional included units "
         "apply to current nonnegative usage on top of the existing allowance. Current billable "
         "units cannot go negative. Add the nonnegative carried balance in full. The statement "
         "must delegate once to the imported meter function with original usage and bonus. "
         "All quantities are nonnegative integers. Preserve calls that omit bonus.",
         {"meter": "billable_units", "statement": "invoice_units"}, {"statement": "meter"})
]}
