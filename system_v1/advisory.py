"""Current checkout workflow. Semantic plan objections travel with the candidate."""
from . import roles as r
from .planning import PlanningWorkflow, numbered


AUTHORITY = ("The original user request is authoritative. Agent-generated requirements, "
             "plan steps and objections are advisory. Investigate each priority against "
             "the request and actual source.")


class AdvisoryWorkflow(PlanningWorkflow):
    planning_review_task = ("Assess whether the proposed plan reflects the original request. "
                            "Record semantic objections for investigation by the Developer and Reviewer. "
                            "An approval records agreement with this interpretation.")
    developer_task = (AUTHORITY + " Implement the request and return complete modified files. "
                      "Describe necessary departures from advisory items in the implementation summary. "
                      "On revision use the rejected source, failures and feedback to correct the code.")
    reviewer_task = (AUTHORITY + " Verify the candidate files, diff and actual test results. "
                     "Approve only if tests pass and the candidate satisfies the full original request. "
                     "Give specific evidence. For a rejection identify the relevant item ID "
                     "(use 'request' for an omitted requirement), file, responsible branch, "
                     "observed behavior, expected behavior and correction. On approval leave issues empty.")
    final_task = (AUTHORITY + " Independently verify all original requirements, including omissions "
                  "from the advisory items, against actual code and test evidence. Give evidence for "
                  "each ID. Record every departure from an advisory item with its ID, the candidate "
                  "behavior and the request language that justifies or contradicts it. An incorrect "
                  "advisory item may be set aside when the original request supports the code. Reject "
                  "any unmet original requirement or unjustified deviation with actionable objections. "
                  "Use an empty deviations array if none; approval requires empty objections.")

    @staticmethod
    def final_schema(items):
        fields = r.final_schema(items)["properties"]
        deviation = r.obj(item_id=r.choice(k for k in items if k != "request"),
                          candidate_behavior=r.TEXT, request_basis=r.TEXT)
        return r.obj(**fields, deviations=r.array(deviation))

    def handoff(self, original, rules, plan, consent):
        issues = [dict(source=r.ARCH, **issue) for issue in plan["unresolved"]]
        issues.extend(dict(source=r.LEAD, **issue) for issue in consent["objections"])
        priorities = numbered("B", issues)
        status = "plan_with_disagreements" if priorities else "plan_agreed"
        items = {"request": "Verify every requirement directly in the original request.",
                 **rules, **plan["steps"]}
        context = dict(items=items, plan=plan, planning_status=status,
                       investigation_priorities=priorities)
        self.state.update(context)
        self.event("planning_handoff", status=status, investigation_priorities=priorities)
        return dict(**original, **context)
