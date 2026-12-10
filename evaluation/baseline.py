"""One model role, using the same candidate path and attempt loop as the four-role system."""
from system_v1.workflow import Workflow


class SingleAgent(Workflow):
    developer_task = ("Implement the original request. Return the complete source files. "
                      "On correction use the previous submission and test or inspection feedback.")
    success_status = "visible_tests_passed"
    success_reason = "candidate passed inspection and all visible tests"

    def plan(self, original):
        return dict(original, planning_status=None)

    def evaluate(self, base, attempt, previous):
        return self.implement_and_test(base, attempt, previous)
