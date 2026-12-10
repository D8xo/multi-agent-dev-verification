"""Trusted worker run in a temporary directory containing only inspected modules."""
import importlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

config = json.load(sys.stdin)
sys.path.insert(0, str(Path.cwd()))
results = []
for group, cases in config["cases"].items():
    for module, args, kwargs, expected, *probe in cases:
        obj = importlib.import_module(module)
        fn = getattr(obj, config["functions"][module])
        label = f"{fn.__name__}({args}, {kwargs})"
        try:
            if probe:
                usage, bonus, sentinel = probe[0]
                observed = []

                def meter(usage, bonus=0):
                    observed.append((usage, bonus))
                    return sentinel

                dependency = config["functions"][config["imports"][module]]
                with patch.object(obj, dependency, meter):
                    value = fn(*args, **kwargs)
                label += " with substituted provider"
                if observed != [(usage, bonus)]:
                    raise AssertionError(f"expected one provider call {(usage, bonus)}, got {observed}")
            else:
                value = fn(*args, **kwargs)
            ok = type(value) is type(expected) and value == expected
            detail = "" if ok else f"expected {expected!r}, got {value!r}"
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        results.append(dict(group=group, case=label, ok=ok, detail=detail))
print(json.dumps(results))
