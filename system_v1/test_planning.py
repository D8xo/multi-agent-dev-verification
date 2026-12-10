import json
import unittest

from . import test_workflow as old
from .planning import PlanningWorkflow


GROUPS = {"general": ["Carry the value forward"], "conditional": [
    {"condition": "flag is set", "rule": "apply an adjustment"}]}
LEAD = dict(old.LEAD, requirements=GROUPS)
DRAFT = dict(overlooked={"general": [], "conditional": []}, resolutions=[],
             steps=["Pass input only when flagged", "Adjust flagged input"], unresolved=[])
ISSUE = dict(requirement_id="R1", step_id="P1", discrepancy="narrows a general rule",
             requested_correction="Pass input for both flag states")
VETO = dict(old.AGREE, approved=False, objections=[ISSUE])
REV = dict(steps={"P1":"Always pass input", "P2":DRAFT["steps"][1]},
           responses={"B1":"P1 now covers both flag states"}, unresolved=[])
ORIGINAL = {"request":"Propagate input. Adjust it when flagged.", "originals":dict(old.FILES)}


class PlanningTests(unittest.TestCase):
    def planner(self, *values):
        replies = iter(values)

        def model(payload):
            return dict(response=json.dumps(next(replies)), done_reason="stop")
        return PlanningWorkflow(model, lambda:8192)

    def test_scope_ids_and_revision_visible_through_consent(self):
        wf = self.planner(LEAD, old.ARCH, DRAFT, VETO, REV, old.AGREE)
        base = wf.plan(ORIGINAL)
        prompts = [json.loads(c["payload"]["prompt"]) for c in wf.state["calls"]]
        self.assertEqual(prompts[0], prompts[1])
        for i in (3, 4, 5):
            self.assertEqual(prompts[i]["requirements"], prompts[2]["requirements"])
        self.assertEqual(prompts[3]["plan"]["steps"]["P2"], base["items"]["P2"])
        self.assertEqual(base["items"]["R1"], "General: Carry the value forward")
        self.assertEqual(base["items"]["R2"], "When flag is set: apply an adjustment")
        self.assertEqual(prompts[5]["plan"]["addressed"]["B1"]["objection"], ISSUE)
        self.assertEqual(base["items"]["P1"], REV["steps"]["P1"])

    def test_malformed_or_dangling_objections(self):
        for issue in ("too vague", dict(ISSUE, requirement_id="R77"), dict(ISSUE,step_id="P8"),
                      dict(ISSUE, discrepancy=" "), dict(ISSUE,requested_correction="")):
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                self.planner(LEAD,old.ARCH,DRAFT,dict(VETO, objections=[issue])).plan(ORIGINAL)

    def test_architect_objections_checked_and_gate_consent(self):
        with self.assertRaises(ValueError):
            self.planner(LEAD,old.ARCH,dict(DRAFT,unresolved=[dict(ISSUE,step_id="P9")])).plan(ORIGINAL)
        wf = self.planner(LEAD,old.ARCH,dict(DRAFT,unresolved=[ISSUE]),old.AGREE,
                          dict(REV,unresolved=[ISSUE]),old.AGREE)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            wf.plan(ORIGINAL)
        self.assertEqual(len(wf.state["planning"]),2)

    def test_no_silent_id_loss_or_unanswered_objections(self):
        for revision in (dict(REV,responses={}), dict(REV,steps={"P9":"other"}),
                         dict(REV,responses={"B1":"resolved","B2":"extra"})):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                self.planner(LEAD,old.ARCH,DRAFT,VETO,revision).plan(ORIGINAL)

    def test_each_objection_needs_response_and_changed_step(self):
        multi = dict(VETO,objections=[ISSUE,dict(ISSUE,step_id="P2")])
        for rev in (REV,dict(REV,responses={"B1":"Corrected","B2":"Corrected"})):
            with self.subTest(rev=rev), self.assertRaises(ValueError):
                self.planner(LEAD,old.ARCH,DRAFT,multi,rev).plan(ORIGINAL)

    def test_cosmetic_changes_and_reordering_stop_before_second_consent(self):
        a,b = DRAFT["steps"]
        for pair in ((a,b), (a.upper()+"  ",b), (b,a)):
            wf = self.planner(LEAD,old.ARCH,DRAFT,VETO,dict(REV,steps=dict(zip(("P1","P2"),pair))))
            with self.assertRaisesRegex(ValueError,"unchanged"):
                wf.plan(ORIGINAL)
            self.assertEqual(len(wf.state["calls"]),5)

    def test_approved_plan_reaches_existing_gates(self):
        final = dict(old.FINAL, evidence=dict.fromkeys(["R1","R2","C1","A1","P1","P2"],"checked"))
        wf = self.planner(LEAD,old.ARCH,DRAFT,old.AGREE,old.CANDIDATE,old.YES,final,final)
        state = wf.run()
        self.assertEqual(state["status"],"approved")
        self.assertEqual(len(state["attempts"][0]["tests"]),16)
