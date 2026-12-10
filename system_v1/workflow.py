"""Fixture-scoped multi-agent workflow. Run as python3 -B -m system_v1.workflow."""
import ast
from collections import Counter
import copy
import difflib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from multifile import experiment as fixture
from . import roles as r
from .project import Project


MODEL = fixture.MODEL
CONTEXT = 8192
TEMPERATURE = 0.2
CANDIDATE_LIMIT = 1280


def local_model(payload):
    return fixture.api("generate", payload)


def active_context():
    return next((m.get("context_length") for m in fixture.api("ps")["models"]
                 if m["name"] == MODEL), None)


def test_files(files):
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        directory = Path(tmp)
        for name in fixture.FUNCTIONS:
            (directory / name).write_text(files[name], encoding="utf-8")
        return fixture.check(directory)


def checkout_project():
    sources = {name: (fixture.ORIGINAL / name).read_text() for name in fixture.FUNCTIONS}
    return Project(fixture.REQUEST, sources,
                   lambda files: fixture.validate(json.dumps(dict(implementation="candidate", files=files)), sources),
                   test_files, {"regression": 6, "change": 10})


class Workflow:
    success_status = "approved"
    success_reason = "tests and all three required approvals passed"
    developer_task = r.DEV_TASK
    reviewer_task = r.REVIEW_TASK
    final_task = r.FINAL_TASK
    final_schema = staticmethod(r.final_schema)

    def __init__(self, model=local_model, context=active_context, emit=None, *, project=None, seed=11):
        self.model = model
        self.context = context
        self.emit = emit or (lambda event: None)
        self.started = time.monotonic()
        self.project = project if project is not None else checkout_project()
        self.seed = seed
        self.state = {"request": self.project.request, "originals": dict(self.project.originals), "planning": [], "attempts": [], "calls": [], "transitions": []}

    def event(self, phase, **data):
        entry = dict(phase=phase, elapsed_s=round(time.monotonic()-self.started, 3), **data)
        self.state["transitions"].append(entry)
        self.emit(entry)

    def ask(self, role, stage, instruction, data, schema, limit, decision=None):
        self.event(stage, role=role)
        payload = dict(model=MODEL, system=(f"You are the {role}. {instruction} The request contains output instructions for the developer. "
                               f"For this call follow this JSON schema: {json.dumps(schema)}. Be concise."),
                       prompt=json.dumps(data, ensure_ascii=False), format=schema, stream=False,
                       options=dict(num_ctx=CONTEXT, num_predict=limit, temperature=TEMPERATURE, seed=self.seed))
        record = dict(role=role, stage=stage, payload=payload)
        self.state["calls"].append(record)
        start = time.monotonic()
        try:
            response = self.model(payload)
            record["response"] = {k:v for k,v in response.items() if k != "context"}
            record["context"] = self.context()
            if record["context"] != CONTEXT:
                raise RuntimeError(f"loaded context {record['context']}, expected 8192")
            if response.get("done_reason") == "length":
                raise ValueError("response reached output limit")
            value = r.parse(response["response"], schema)
            if decision:
                r.check_decision(value, decision)
            return value
        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            record["elapsed_s"] = round(time.monotonic()-start, 3)
            self.emit(dict(phase="model_response", **record))

    def plan(self, original):
        lead = self.ask(r.LEAD, "requirements", r.LEAD_TASK, original,
                        r.lead_schema(original["originals"]), 768)
        self.state["lead"] = lead
        independent = self.ask(r.ARCH, "independent_analysis", r.ARCH_TASK, original, r.ANALYSIS, 640)
        self.state["architect"] = independent
        inputs = dict(**original, lead=lead, independent_analysis=independent)
        for _ in range(2):
            plan = self.ask(r.ARCH, "reconcile", r.PLAN_TASK, inputs, r.PLAN, 896)
            proposal = {"plan": plan}
            self.state["planning"].append(proposal)
            consent = self.ask(r.LEAD, "plan_consent", r.AGREE_TASK,
                               dict(**original, lead=lead, plan=plan), r.CONSENT, 480, "objections")
            proposal["lead_decision"] = consent
            if consent["approved"] and not plan["unresolved"]:
                items = {}
                for prefix, lines in (("R",lead["requirements"]), ("C",lead["constraints"]),
                                      ("A",lead["acceptance"]), ("O",plan["overlooked"]),
                                      ("P",plan["steps"])):
                    items.update({f"{prefix}{i}": s for i,s in enumerate(lines, 1)})
                self.state.update(plan=plan, items=items)
                return dict(**original, items=items, plan=plan)
            self.event("plan_disputed", unresolved=plan["unresolved"], objections=consent["objections"])
            inputs["previous_review"] = proposal
        raise ValueError("planning ended with unresolved objections")

    def implement_and_test(self, base, attempt, previous):
        data = dict(base)
        if previous:
            data["previous_attempt"] = previous
        paths = base["originals"]
        schema = r.obj(implementation=r.TEXT, files=r.obj(**dict.fromkeys(paths, r.TEXT)))
        candidate = self.ask(r.DEV, "implement", self.developer_task, data, schema, CANDIDATE_LIMIT)
        attempt["candidate"] = candidate
        files = candidate["files"]
        if previous and files == previous.get("candidate", {}).get("files"):
            raise ValueError("unchanged rejected source files")
        self.project.validate(files)
        if previous and "diff" in previous:
            prior = previous["candidate"]["files"]
            if all(ast.dump(ast.parse(files[n])) == ast.dump(ast.parse(prior[n])) for n in paths):
                raise ValueError("unchanged rejected Python syntax trees")
        attempt["diff"] = {name: "".join(difflib.unified_diff(
            paths[name].splitlines(True), source.splitlines(True), "original/"+name, "candidate/"+name))
            for name,source in files.items()}
        self.event("test_candidate", attempt=attempt["number"])
        start = time.monotonic()
        try:
            tests = self.project.test(files)
            if (not tests or Counter(c.get("group") for c in tests) != self.project.test_counts
                    or not all(type(c.get("ok")) is bool for c in tests)):
                raise ValueError("missing or invalid test results")
            attempt["tests"] = tests
            passed = all(c["ok"] for c in tests)
        except (subprocess.TimeoutExpired, ValueError) as exc:
            passed = False
            attempt["test_error"] = str(exc)
        attempt["test_seconds"] = round(time.monotonic()-start, 3)
        return passed

    def evaluate(self, base, attempt, previous):
        passed = self.implement_and_test(base, attempt, previous)
        paths = base["originals"]
        evidence = dict(**base, candidate_files=attempt["candidate"]["files"], diff=attempt["diff"],
                        tests=attempt.get("tests", []), test_error=attempt.get("test_error"))
        review = self.ask(r.REVIEW, "code_review", self.reviewer_task, evidence,
                          r.review_schema(base["items"], paths), 1100, "issues")
        attempt["review"] = review
        if not passed or not review["approved"]:
            attempt["feedback"].append("Check test results and reviewer findings.")
            return False
        final = attempt["final_decisions"] = {}
        for role in (r.LEAD, r.ARCH):
            try:
                final[role] = self.ask(role, "final_verification", self.final_task, evidence,
                                       self.final_schema(base["items"]), 1536, "objections")
            except ValueError as exc:
                final[role] = dict(error=str(exc))
        approved = all(d.get("approved") is True for d in final.values())
        if not approved:
            attempt["feedback"].append("Address final verification objections or invalid decisions.")
        return approved

    def run(self):
        status = "failed"
        reason = "implementation attempts exhausted"
        original = {k:self.state[k] for k in ("request","originals")}
        try:
            self.event("start", **original)
            base = self.plan(original)
            planning_status = base.get("planning_status", "plan_agreed")
            if planning_status:
                self.event(planning_status)
            previous = None
            for number in (1, 2):
                attempt = dict(number=number, feedback=[])
                self.state["attempts"].append(attempt)
                try:
                    approved = self.evaluate(base, attempt, previous)
                except (ValueError, SyntaxError) as exc:
                    approved = False
                    attempt["feedback"].append(f"{type(exc).__name__}: {exc}")
                self.event("accepted" if approved else "rejected", attempt=copy.deepcopy(attempt))
                if approved:
                    status, reason = self.success_status, self.success_reason
                    break
                previous = attempt
        except Exception as exc:
            reason = f"{type(exc).__name__}: {exc}"
        self.state.update(status=status, reason=reason, elapsed_s=round(time.monotonic()-self.started, 3))
        self.event("finished", status=status, reason=reason)
        return self.state


if __name__ == "__main__":
    from .advisory import AdvisoryWorkflow

    state = AdvisoryWorkflow(emit=lambda e: print(json.dumps(e), flush=True)).run()
    raise SystemExit(0 if state["status"] == "approved" else 1)
