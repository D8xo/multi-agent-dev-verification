import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from system_v1 import test_workflow as historical
from . import run
from .tasks import ROOT, TASKS


OVERLAP = TASKS["overlap"]
# Handwritten stand-ins for mock responses. No reference file read during a workflow.
CORRECT = {"implementation": "Use both start and end boundaries", "files": {"intervals.py":
    "def overlap_minutes(start_a, end_a, start_b, end_b):\n"
    "    left = max(start_b, start_a)\n    right = min(end_b, end_a)\n    return max(right - left, 0)\n"}}
ORIGINAL = {"implementation": "No fix", "files": OVERLAP.originals()}
LEAD = {"requirements": {"general": ["Handle interval order"], "conditional": []},
        "affected_files": ["intervals.py"], "constraints": ["Integer minutes"], "acceptance": ["Correct duration"]}
DRAFT = {"overlooked": {"general": [], "conditional": []}, "resolutions": [],
         "steps": ["Compute the intersection"], "unresolved": []}
PLAN = [LEAD, historical.ARCH, DRAFT, historical.AGREE]
FINAL = dict(historical.FINAL, deviations=[], evidence=dict.fromkeys(
    ["request", "R1", "C1", "A1", "P1"], "Checked candidate and results"))


class EvaluationTests(unittest.TestCase):
    def exercise(self, system, replies):
        events, payloads = [], []
        answers = iter(replies)

        def model(payload):
            payloads.append(payload)
            return dict(response=json.dumps(next(answers)), done_reason="stop",
                        prompt_eval_count=17, eval_count=8)

        read = Path.read_text

        def guarded_read(path, *args, **kwargs):
            self.assertNotEqual(path.name, "references.json")
            if path.name == "heldout.json":
                self.assertEqual(events[-1]["phase"], "finished")
            return read(path, *args, **kwargs)

        with patch.object(Path, "read_text", guarded_read):
            summary = run.run_one(OVERLAP, system, 7, events.append, model=model, context=lambda:8192)
        self.assertEqual(len(replies), len(payloads))
        self.assertEqual(events[-1]["phase"], "score")
        return summary, payloads

    def test_controls_and_independent_splits(self):
        with contextlib.redirect_stdout(io.StringIO()):
            run.controls()
        for task in TASKS.values():
            signatures = []
            for split in ("visible", "heldout"):
                # Arguments must differ across splits even if labels/expectations differ.
                signatures.append({json.dumps(case[:3], sort_keys=True)
                                   for cases in task.suite(split).values() for case in cases})
            self.assertTrue(signatures[0].isdisjoint(signatures[1]))

    def test_matched_settings_clean_inputs_and_cost(self):
        single, calls = self.exercise("single", [CORRECT])
        multi, team = self.exercise("multi", PLAN + [CORRECT, historical.YES, FINAL, FINAL])
        for key in ("request", "originals"):
            self.assertEqual(json.loads(calls[0]["prompt"])[key], json.loads(team[4]["prompt"])[key])
        for key in ("options", "model", "format"):
            self.assertEqual(calls[0][key], team[4][key])
        self.assertEqual(calls[0]["options"], dict(num_ctx=8192,num_predict=1280,temperature=0.2,seed=7))
        self.assertEqual(single["usage"]["coordination"]["calls"], 0)
        self.assertEqual(multi["usage"]["coordination"]["calls"], 7)
        self.assertEqual(multi["usage"]["total"]["prompt_eval_count"], 8 * 17)
        self.assertTrue(single["objective_complete"] and multi["objective_complete"])
        self.assertIsNone(single["agent_approval"])
        self.assertTrue(multi["agent_approval"])

    def test_baseline_gets_actual_failures_and_one_correction(self):
        result, calls = self.exercise("single", [ORIGINAL, CORRECT])
        feedback = json.loads(calls[1]["prompt"])["previous_attempt"]["tests"]
        self.assertEqual(sum(not case["ok"] for case in feedback), 3)
        self.assertEqual(result["implementation_attempts"], 2)
        self.assertEqual(result["heldout_accuracy"], 1)
        self.assertEqual(OVERLAP.originals(), ORIGINAL["files"])

    def test_unscorable_revision_is_not_replaced_by_earlier_artifact(self):
        wrong_path = dict(CORRECT,files={"../outside.py":"pass"})
        result, _ = self.exercise("single", [ORIGINAL, wrong_path])
        self.assertEqual(result["workflow_status"], "failed")
        self.assertFalse(result["objective_complete"])
        self.assertIsNone(result["heldout_accuracy"])
        self.assertEqual(result["scored_attempt"], 2)

    def test_visible_success_can_fail_holdout(self):
        source = CORRECT["files"]["intervals.py"].replace("    left", "    if start_a == start_b:\n        return 0\n    left")
        candidate = dict(CORRECT, files={"intervals.py":source})
        result, _ = self.exercise("multi", PLAN + [candidate, historical.YES, FINAL, FINAL])
        self.assertTrue(result["agent_approval"])
        self.assertFalse(result["objective_complete"])
        self.assertEqual(result["heldout_passed"], 5)
        self.assertEqual(result["regression_failures"], dict(visible=0, heldout=1))

    def test_rejected_candidate_scored_independently(self):
        veto = dict(FINAL, approved=False, objections=["check boundaries"])
        result, _ = self.exercise("multi", PLAN + [CORRECT, historical.YES, veto, FINAL, CORRECT])
        self.assertFalse(result["agent_approval"])
        self.assertTrue(result["objective_complete"])
        self.assertEqual(result["scored_attempt"], 2)
        self.assertEqual(result["workflow_status"], "failed")

    def test_forbidden_paths_imports_and_operations(self):
        originals = TASKS["invoice"].originals()
        for files in [dict(originals, **{"../outside.py":"pass"}),
                      dict(originals, **{"meter.py":"import os"}),
                      dict(originals, **{"meter.py":"def billable_units(usage):\n    return open(usage)"}),
                      dict(originals, **{"statement.py":originals["statement.py"].replace("from meter", "from os")})]:
            with self.subTest(files=files), self.assertRaises(ValueError):
                TASKS["invoice"].check(files, TASKS["invoice"].suite("visible"))

    def test_benchmark_pairs_and_preserves_output(self):
        import tempfile
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            directory = Path(tmp)
            for split in ("heldout", "visible"):
                (directory / (split + ".json")).write_bytes((ROOT / (split + ".json")).read_bytes())
            with patch.object(run, "ROOT", directory), patch.object(run, "run_one") as mock_run:
                with contextlib.redirect_stdout(io.StringIO()):
                    run.benchmark("mock", 29)
                self.assertEqual([(c.args[0].name,c.args[1],c.args[2]) for c in mock_run.call_args_list],
                                 [("overlap","single",29),("overlap","multi",29),
                                  ("heater","multi",29),("heater","single",29),
                                  ("invoice","single",29),("invoice","multi",29)])
                with self.assertRaises(FileExistsError):
                    run.benchmark("mock", 29)
                with self.assertRaises(ValueError):
                    run.benchmark("../outside", 29)
