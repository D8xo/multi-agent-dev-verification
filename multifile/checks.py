"""Independent oracle; run only on original or inspected modules."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import checkout
import shipping

# (group, callable, subtotal in cents, keyword arguments, expected integer cents)
CASES = [
    ("regression", shipping.shipping_fee, 0, {}, 0),
    ("regression", shipping.shipping_fee, 4999, {}, 600),
    ("regression", shipping.shipping_fee, 5000, {}, 0),
    ("regression", checkout.order_total, 0, {}, 0),
    ("regression", checkout.order_total, 2700, {}, 3300),
    ("regression", checkout.order_total, 5100, {}, 5100),
    ("change", shipping.shipping_fee, 0, {"express": True}, 0),
    ("change", shipping.shipping_fee, 4999, {"express": True}, 1050),
    ("change", shipping.shipping_fee, 5000, {"express": True}, 450),
    ("change", shipping.shipping_fee, 7800, {"express": False}, 0),
    ("change", checkout.order_total, 0, {"express": True, "credit": 750}, 0),
    ("change", checkout.order_total, 2100, {"credit": 3000}, 600),
    ("change", checkout.order_total, 5000, {"credit": 1}, 4999),
    ("change", checkout.order_total, 7000, {"express": True, "credit": 1000}, 6450),
    ("change", checkout.order_total, 2900, {"express": True, "credit": 2900}, 1050),
]
results = []


def check(group, label, call, expected):
    try:
        value = call()
        ok = type(value) is int and value == expected
        detail = "" if ok else f"expected {expected}, got {value!r}"
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    results.append(dict(group=group, case=label, ok=ok, detail=detail))


for group, fn, subtotal, kwargs, expected in CASES:
    check(group, f"{fn.__name__}({subtotal}, {kwargs})",
          lambda: fn(subtotal, **kwargs), expected)

# Vary the provider's fee to check the checkout/provider relationship.
with patch.object(checkout, "shipping_fee", lambda subtotal, express=False: 137 if (subtotal, express) == (2200, True) else 999):
    check("change", "delegation with original subtotal and express flag",
          lambda: checkout.order_total(2200, express=True, credit=400), 1937)

print(json.dumps(results))
