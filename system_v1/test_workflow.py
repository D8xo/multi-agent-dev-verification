import json
import subprocess
import unittest
from unittest.mock import patch

from . import roles as r
from .workflow import Workflow

FILES = {
    "shipping.py": """def shipping_fee(subtotal, express=False):
    if subtotal == 0:
        return 0
    fee = 600 if subtotal < 5000 else 0
    return fee + (450 if express else 0)
""",
    "checkout.py": """from shipping import shipping_fee


def order_total(subtotal, express=False, credit=0):
    return max(0, subtotal-credit) + shipping_fee(subtotal, express)
""",
}
CANDIDATE = {"implementation":"edit", "files":FILES}
WRONG = {"implementation":"edit", "files":dict(FILES, **{
    "shipping.py": FILES["shipping.py"].replace("450 if", "0 if")})}
LEAD = dict(requirements=["Implement request"], affected_files=list(FILES),
            constraints=["Use cents"], acceptance=["Verify fee"])
ARCH = dict(observations=["Checkout imports shipping"], edge_cases=["Empty"], proposed_steps=["update both"])
PLAN = dict(overlooked=[], resolutions=[], steps=["Update both functions"], unresolved=[])
AGREE = dict(approved=True,reasons=["Addresses both files"],objections=[])
PREFIX = [LEAD, ARCH, PLAN, AGREE]
YES = dict(approved=True, evidence=["verified branch"], issues=[])
NO = dict(approved=False, evidence=["surcharge missing"], issues=[dict(
    requirement="R1",file="shipping.py",branch="fee return",observed="zero",expected="450",
    correction="include surcharge")])
FINAL = dict(approved=True, evidence=dict.fromkeys(["R1","C1","A1","P1"],"checked branch"), objections=[])


def simulate(sequence, context=8192):
    replies = iter(sequence)

    def model(payload):
        response = next(replies)
        if isinstance(response, Exception):
            raise response
        return dict(response=response if isinstance(response,str) else json.dumps(response),
                    done_reason="stop", prompt_eval_count=1, eval_count=1)
    state = Workflow(model, lambda:context).run()
    if next(replies, None) is not None or "StopIteration" in state["reason"]:
        raise AssertionError("workflow made unexpected number of calls")
    return state


class WorkflowTests(unittest.TestCase):
    def test_success_and_independence(self):
        state = simulate(PREFIX+[CANDIDATE, YES, FINAL, FINAL])
        self.assertEqual(state["status"], "approved")
        calls = state["calls"]
        self.assertEqual(calls[0]["payload"]["prompt"], calls[1]["payload"]["prompt"])
        self.assertEqual(calls[-1]["payload"]["prompt"], calls[-2]["payload"]["prompt"])
        evidence = json.loads(calls[-1]["payload"]["prompt"])
        self.assertEqual(evidence["candidate_files"], FILES)
        self.assertNotIn("review", evidence)
        self.assertEqual(len(evidence["tests"]),16)

    def test_failed_tests_review_and_revision(self):
        state = simulate(PREFIX+[WRONG,NO,CANDIDATE,YES,FINAL,FINAL])
        self.assertEqual(state["status"], "approved")
        self.assertIn("fee return", state["calls"][6]["payload"]["prompt"])

    def test_tests_override_reviewer_approval(self):
        state = simulate(PREFIX+[WRONG,YES,dict(WRONG, implementation="different")])
        self.assertEqual(state["status"], "failed")
        self.assertIn("unchanged",str(state["attempts"][-1]["feedback"]))
        self.assertNotIn("final_decisions",state["attempts"][0])

    def test_reviewer_veto_and_exhaustion(self):
        alternative = dict(CANDIDATE,files=dict(FILES, **{"shipping.py":FILES["shipping.py"].replace("fee + (450 if express else 0)", "(450 if express else 0) + fee")}))
        state = simulate(PREFIX+[CANDIDATE,NO,alternative,NO])
        self.assertEqual(state["status"],"failed")
        self.assertEqual(state["reason"],"implementation attempts exhausted")

    def test_final_veto_and_cosmetic_revision(self):
        veto = dict(FINAL, approved=False, objections=["check empty branch"])
        cosmetic = dict(CANDIDATE,files={n:s+"\n" for n,s in FILES.items()})
        state = simulate(PREFIX+[CANDIDATE,YES,veto,FINAL,cosmetic])
        self.assertEqual(state["status"],"failed")
        self.assertIn("unchanged",str(state["attempts"][-1]["feedback"]))

    def test_invalid_json_and_path(self):
        unsafe = dict(CANDIDATE,files={"../checkout.py":"bad", "shipping.py":"bad"})
        state = simulate(PREFIX+["{",unsafe])
        self.assertEqual(state["status"],"failed")
        self.assertTrue(all("tests" not in a for a in state["attempts"]))

    def test_prohibited_source(self):
        unsafe = dict(CANDIDATE,files=dict(FILES, **{"shipping.py":"def shipping_fee(subtotal):\n    return open(subtotal)"}))
        state = simulate(PREFIX+[unsafe,CANDIDATE,YES,FINAL,FINAL])
        self.assertNotIn("tests",state["attempts"][0])
        self.assertEqual(state["status"],"approved")

    def test_invalid_reviewer_rejection(self):
        invalid = dict(NO, issues=[{"requirement":"R1"}])
        state = simulate(PREFIX+[CANDIDATE,invalid,CANDIDATE])
        self.assertEqual(state["status"],"failed")
        self.assertIn("issues",str(state["attempts"][0]["feedback"]))

    def test_disagreement_and_reconciliation(self):
        disputed = dict(PLAN,unresolved=["fee basis"])
        veto = dict(AGREE,approved=False,objections=["resolve fee basis"])
        state = simulate([LEAD,ARCH,disputed,veto,PLAN,AGREE,CANDIDATE,YES,FINAL,FINAL])
        self.assertEqual(state["status"],"approved")
        self.assertIn("fee basis",state["calls"][4]["payload"]["prompt"])
        state = simulate([LEAD,ARCH,disputed,AGREE,disputed,AGREE])
        self.assertFalse(state["attempts"])
        self.assertEqual(state["status"],"failed")

    def test_missing_final_evidence(self):
        state = simulate(PREFIX+[CANDIDATE,YES,FINAL,dict(FINAL,evidence={}),CANDIDATE])
        self.assertEqual(state["status"],"failed")
        self.assertIn("error",state["attempts"][0]["final_decisions"][r.ARCH])

    def test_model_timeout_and_context_mismatch(self):
        for state in [simulate([TimeoutError("local server timeout")]), simulate([LEAD],4096)]:
            self.assertEqual(state["status"],"failed")
            self.assertIn("error",state["calls"][0])

    def test_worker_timeout(self):
        with patch("system_v1.workflow.test_files",side_effect=subprocess.TimeoutExpired("checks",5)):
            state = simulate(PREFIX+[CANDIDATE,YES,CANDIDATE])
        self.assertIn("timed out",state["attempts"][0]["test_error"])
        self.assertEqual(state["status"],"failed")
