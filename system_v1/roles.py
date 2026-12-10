"""Agent instructions and the small JSON Schema subset used by this workflow."""
import json

from multifile.experiment import unique


def obj(**fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def array(item, minimum=0):
    return {"type": "array", "items": item, "minItems": minimum}


TEXT = {"type": "string", "minLength": 1}
LIST = array(TEXT, 1)
BOOL = {"type": "boolean"}


def validate(value, schema, path="$"):
    kind = schema["type"]
    if kind == "object":
        if type(value) is not dict or set(value) != set(schema["required"]):
            raise ValueError(f"{path}: expected exactly {schema['required']}")
        for key, rule in schema["properties"].items():
            validate(value[key], rule, f"{path}.{key}")
    elif kind == "array":
        if type(value) is not list or len(value) < schema["minItems"]:
            raise ValueError(f"{path}: expected array with at least {schema['minItems']} entries")
        for index, item in enumerate(value):
            validate(item, schema["items"], f"{path}[{index}]")
    elif kind == "string":
        if type(value) is not str or not value.strip():
            raise ValueError(f"{path}: expected nonempty text")
        if "enum" in schema and value not in schema["enum"]:
            raise ValueError(f"{path}: unexpected value {value!r}")
    elif kind == "boolean" and type(value) is not bool:
        raise ValueError(f"{path}: expected boolean")


def parse(raw, schema):
    value = json.loads(raw, object_pairs_hook=unique)
    validate(value, schema)
    return value


def choice(values):
    return dict(TEXT, enum=list(values))


LEAD = "Lead Engineer"
ARCH = "Software Architect"
DEV = "Developer"
REVIEW = "Code Reviewer"

LEAD_TASK = "Inspect the original code and request. List concise, testable requirements, affected paths, constraints, and acceptance criteria."
ARCH_TASK = "Independently analyze the original request and code from first principles. Identify cross-file dependencies, likely omissions, edge cases, constraints and an implementation plan."
PLAN_TASK = """Compare your independent analysis with the Lead Engineer's findings.
Reconcile differences explicitly against the original request. Give a concrete ordered plan and surface overlooked requirements.
List any still unresolved disagreements in unresolved (empty if all resolved). When given objections, address them."""
AGREE_TASK = """Determine whether the reconciled plan covers the original request and resolves disagreements.
Approve only if development can proceed; give reasons and actionable objections otherwise."""
DEV_TASK = """Implement the agreed requirements and plan. Return both complete modified files.
On revision inspect the rejected source and all feedback; change responsible code branches and explain those changes."""
REVIEW_TASK = """Review the actual source, diff and test report independently against the original request and plan.
Approve only with passing tests and correct behavior. Cite concrete evidence. For each defect identify its requirement or plan ID,
file and responsible branch, observed and expected behavior, and a specific recommended correction. On approval return no issues."""
FINAL_TASK = """Independently verify the candidate against the original request and the agreed plan.
Give concrete source or test evidence for each supplied item ID. Check edge cases beyond the tests.
Reject if any item is unmet and give actionable feedback. On approval leave objections empty."""

ANALYSIS = obj(observations=LIST, edge_cases=LIST, proposed_steps=LIST)
PLAN = obj(overlooked=array(TEXT), resolutions=array(TEXT), steps=LIST, unresolved=array(TEXT))
CONSENT = obj(approved=BOOL, reasons=LIST, objections=array(TEXT))


def lead_schema(paths):
    return obj(requirements=LIST, affected_files=array(choice(paths), 1),
               constraints=LIST, acceptance=LIST)


def review_schema(items, paths):
    issue = obj(requirement=choice(items), file=choice(paths), branch=TEXT, observed=TEXT,
                expected=TEXT, correction=TEXT)
    return obj(approved=BOOL, evidence=LIST, issues=array(issue))


def final_schema(items):
    return obj(approved=BOOL, evidence=obj(**dict.fromkeys(items, TEXT)), objections=array(TEXT))


def check_decision(value, field):
    if value["approved"] == bool(value[field]):
        raise ValueError(f"approval requires empty {field}; rejection requires specific {field}")
