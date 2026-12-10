import json
import unittest

from . import test_workflow as fixture
from .advisory import AdvisoryWorkflow

LEAD = dict(fixture.LEAD, requirements={"general": ["Extend checkout"], "conditional": []})
DRAFT = dict(overlooked={"general": [], "conditional": []}, resolutions=[],
             steps=["Apply credit to the combined charge"], unresolved=[])
ISSUE = dict(requirement_id="R1", step_id="P1", discrepancy="Credit would cover delivery",
             requested_correction="Check the request's restriction on credit")
DISPUTED = dict(DRAFT, unresolved=[ISSUE])
VETO = dict(approved=False, reasons=["Conflicting interpretation"], objections=[ISSUE])
DEVIATION = dict(item_id="P1", candidate_behavior="Credit is deducted only from merchandise",
                 request_basis="Credit pays only for merchandise, down to zero.")
FINAL = dict(approved=True, objections=[], deviations=[DEVIATION],
             evidence=dict.fromkeys(["request", "R1", "C1", "A1", "P1"], "Checked candidate"))
PREFIX = [LEAD, fixture.ARCH, DISPUTED, VETO]


class AdvisoryTests(unittest.TestCase):
    def simulate(self, replies):
        sequence = iter(replies)

        def model(payload):
            return dict(response=json.dumps(next(sequence)), done_reason="stop")

        state = AdvisoryWorkflow(model, lambda: 8192).run()
        self.assertNotIn("StopIteration", state["reason"])
        self.assertIsNone(next(sequence, None))
        return state

    def test_disagreement_reaches_all_roles_and_deviation_is_logged(self):
        state = self.simulate(PREFIX + [fixture.CANDIDATE, fixture.YES, FINAL, FINAL])
        self.assertEqual(state["status"], "approved")
        phases = [e["phase"] for e in state["transitions"]]
        self.assertIn("plan_with_disagreements", phases)
        self.assertNotIn("plan_agreed", phases)
        self.assertNotIn("revise_plan", phases)
        self.assertEqual(state["planning"][0]["lead_decision"], VETO)
        for call in state["calls"][4:]:
            data = json.loads(call["payload"]["prompt"])
            self.assertEqual(data["request"], state["request"])
            self.assertEqual(data["investigation_priorities"], {
                "B1": dict(ISSUE, source="Software Architect"), "B2": dict(ISSUE, source="Lead Engineer")})
        decisions = state["attempts"][0]["final_decisions"]
        self.assertEqual(len(decisions), 2)
        for d in decisions.values():
            self.assertEqual(d["deviations"], [DEVIATION])

    def test_agreed_and_single_agent_disputes_are_distinct(self):
        for plan, lead, status in ((DRAFT, fixture.AGREE, "plan_agreed"),
                                   (DRAFT, VETO, "plan_with_disagreements"),
                                   (DISPUTED, fixture.AGREE, "plan_with_disagreements")):
            with self.subTest(status=status, lead=lead):
                state = self.simulate([LEAD, fixture.ARCH, plan, lead, fixture.CANDIDATE,
                                       fixture.YES, FINAL, FINAL])
                self.assertEqual(state["planning_status"], status)
                self.assertEqual(state["status"], "approved")

    def test_malformed_disagreement_stops_before_implementation(self):
        bad = dict(DRAFT, unresolved=[dict(ISSUE, step_id="P999")])
        state = self.simulate([LEAD, fixture.ARCH, bad])
        self.assertEqual(state["status"], "failed")
        self.assertFalse(state["attempts"])

    def test_failed_tests_and_unchanged_revision_block_approval(self):
        state = self.simulate(PREFIX + [fixture.WRONG, fixture.YES, fixture.WRONG])
        self.assertEqual(state["status"], "failed")
        first, second = state["attempts"]
        self.assertTrue(any(not c["ok"] for c in first["tests"]))
        self.assertNotIn("final_decisions", first)
        self.assertIn("unchanged", str(second["feedback"]))

    def test_final_rejection_or_invalid_deviation_blocks_success(self):
        for final in (dict(FINAL, approved=False, objections=["Unmet original requirement"]),
                      dict(FINAL, deviations=[dict(DEVIATION, item_id="request")]),
                      dict(FINAL, deviations=[dict(DEVIATION, request_basis="")])):
            with self.subTest(final=final):
                state = self.simulate(PREFIX + [fixture.CANDIDATE, fixture.YES, FINAL, final, fixture.CANDIDATE])
                self.assertEqual(state["status"], "failed")
                self.assertTrue(all(c["ok"] for c in state["attempts"][0]["tests"]))
                self.assertEqual(len(state["attempts"]), 2)

    def test_reviewer_veto_and_unsafe_revision_block_success(self):
        unsafe = dict(fixture.CANDIDATE, files=dict(fixture.FILES, **{
            "shipping.py": "def shipping_fee(subtotal):\n    return open(subtotal)"}))
        state = self.simulate(PREFIX + [fixture.CANDIDATE, fixture.NO, unsafe])
        self.assertEqual(state["status"], "failed")
        self.assertNotIn("final_decisions", state["attempts"][0])
        self.assertNotIn("tests", state["attempts"][1])
