"""Offline controls by default; a live comparison requires the explicit benchmark subcommand."""
import argparse
import hashlib
import json
import re
import subprocess
import time

from system_v1.advisory import AdvisoryWorkflow
from system_v1.workflow import CANDIDATE_LIMIT, CONTEXT, MODEL, TEMPERATURE
from .baseline import SingleAgent
from .tasks import ROOT, TASKS


def counts(results):
    return {group: {"passed": sum(r["ok"] for r in results if r["group"] == group),
                    "total": sum(r["group"] == group for r in results)}
            for group in ("regression", "change")}


def controls():
    references = json.loads((ROOT / "references.json").read_text())
    for task in TASKS.values():
        for split in ("visible", "heldout"):
            suite = task.suite(split)
            for source, files in (("original", task.originals()), ("reference", references[task.name])):
                rows = task.check(files, suite)
                print(task.name, split, source, json.dumps(counts(rows)))
                if not all(suite.get(g) for g in ("regression", "change")) or any(
                    row["ok"] != (source == "reference" or row["group"] == "regression") for row in rows
                ):
                    raise ValueError(f"failed control: {task.name} {split} {source}")


def score(task, attempts):
    """Score the last attempted submission, even following a workflow rejection."""
    start = time.monotonic()
    heldout = task.suite("heldout")
    possible = sum(map(len, heldout.values()))
    result = dict(scored_attempt=len(attempts) or None, objective_complete=False,
                  heldout_passed=None, heldout_total=possible, heldout_accuracy=None,
                  regression_failures=None)
    try:
        if not attempts or "candidate" not in attempts[-1]:
            raise ValueError("no structured final submission")
        files = attempts[-1]["candidate"]["files"]
        public = task.check(files, task.suite("visible"))
        result["visible_results"] = public
        private = task.check(files, heldout)
        result["heldout_results"] = private
        result["heldout_passed"] = sum(r["ok"] for r in private)
        result["heldout_accuracy"] = result["heldout_passed"] / possible
        result["regression_failures"] = {
            split: sum(not r["ok"] for r in rows if r["group"] == "regression")
            for split, rows in (("visible", public), ("heldout", private))}
        result["objective_complete"] = all(r["ok"] for r in public + private)
    except (ValueError, SyntaxError, subprocess.TimeoutExpired) as exc:
        result["scoring_error"] = f"{type(exc).__name__}: {exc}"
    result["scoring_seconds"] = round(time.monotonic() - start, 4)
    return result


def usage(calls):
    result = {}
    for name, subset in (("total", calls), ("implementation", [c for c in calls if c["stage"] == "implement"]),
                         ("coordination", [c for c in calls if c["stage"] != "implement"])):
        metrics = dict(calls=len(subset), seconds=round(sum(c["elapsed_s"] for c in subset), 4))
        for field in ("prompt_eval_count", "eval_count"):
            values = [c.get("response", {}).get(field) for c in subset]
            metrics[field] = sum(values) if all(type(n) is int for n in values) else None
        result[name] = metrics
    return result


SYSTEMS = {"single": SingleAgent, "multi": AdvisoryWorkflow}


def run_one(task, system, seed, emit, **model_hooks):
    project = task.project()
    workflow = SYSTEMS[system](project=project, seed=seed, emit=emit, **model_hooks)
    state = workflow.run()
    # Keep scoring strictly downstream of the final model call.
    summary = dict(task=task.name, system=system, seed=seed, workflow_status=state["status"],
                   reason=state["reason"], workflow_seconds=state["elapsed_s"],
                   implementation_attempts=len(state["attempts"]), usage=usage(state["calls"]),
                   agent_approval=(state["status"] == "approved") if system == "multi" else None)
    summary.update(score(task, state["attempts"]))
    emit(dict(phase="score", **summary))
    return summary


def benchmark(label, seed):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", label):
        raise ValueError("use a fresh alphanumeric run label (dash and underscore allowed)")
    output = ROOT / f"benchmark-{label}.jsonl"
    with output.open("x", encoding="utf-8") as stream:
        def write(record):
            print(json.dumps(record), file=stream, flush=True)

        write(dict(phase="configuration", model=MODEL, context=CONTEXT, temperature=TEMPERATURE,
                   seed=seed, candidate_limit=CANDIDATE_LIMIT, max_attempts=2,
                   suite_sha256={s: hashlib.sha256((ROOT / (s + ".json")).read_bytes()).hexdigest()
                                for s in ("visible", "heldout")}))
        for index, task in enumerate(TASKS.values()):
            order = ("single", "multi") if index % 2 == 0 else ("multi", "single")
            for system in order:
                def emit(event):
                    write(dict(event, task=task.name, system=system, seed=seed))
                run_one(task, system, seed, emit)
        write(dict(phase="benchmark_finished"))
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify", help="run only offline original/reference controls")
    live = commands.add_parser("benchmark", help="run one live paired comparison per registered task")
    live.add_argument("--label", required=True)
    live.add_argument("--seed", type=int, default=11)
    args = parser.parse_args()
    if args.command == "verify":
        controls()
    else:
        benchmark(args.label, args.seed)
