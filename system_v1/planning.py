"""Planning gate used by the CLI. All implementation and approval gates are inherited."""
from . import roles as r
from .workflow import Workflow


SCOPED = r.obj(general=r.array(r.TEXT), conditional=r.array(r.obj(condition=r.TEXT, rule=r.TEXT)))
SCOPE = ("Separate general rules (apply in all cases) from conditional rules (give their "
         "trigger and effect). Split compound statements. Apply a condition only to the "
         "clause it qualifies, using the original request as the authority.")
LEAD = r.obj(requirements=SCOPED, constraints=r.LIST, acceptance=r.LIST)


def numbered(prefix, values):
    return {f"{prefix}{n}": value for n, value in enumerate(values, 1)}


def scoped_items(prefix, groups):
    rules = [f"General: {rule}" for rule in groups["general"]]
    rules.extend(f"When {item['condition']}: {item['rule']}" for item in groups["conditional"])
    return numbered(prefix, rules)


def objection(requirements, steps):
    return r.obj(requirement_id=requirements, step_id=steps, discrepancy=r.TEXT,
                 requested_correction=r.TEXT)


def normalized(value):
    return " ".join(value.casefold().split())


def check_edits(old, new, objections):
    before = {k: normalized(v) for k, v in old.items()}
    after = {k: normalized(v) for k, v in new.items()}
    if sorted(before.values()) == sorted(after.values()):
        raise ValueError("unchanged rejected plan steps")
    for key, issue in objections.items():
        step = issue["step_id"]
        if after[step] == before[step]:
            raise ValueError(f"{key}: disputed step {step} was not revised")


class PlanningWorkflow(Workflow):
    planning_review_task = r.AGREE_TASK

    def handoff(self, original, rules, plan, consent):
        if consent["approved"] and not plan["unresolved"]:
            items = {**rules, **plan["steps"]}
            self.state.update(plan=plan, items=items)
            return dict(**original, items=items, plan=plan)
        return None

    def plan(self, original):
        lead_schema = r.obj(**LEAD["properties"], affected_files=r.array(r.choice(original["originals"]), 1))
        lead = self.ask(r.LEAD, "requirements", r.LEAD_TASK + " " + SCOPE, original, lead_schema, 768)
        rules = scoped_items("R", lead["requirements"])
        if not rules:
            raise ValueError("Lead supplied no requirements")
        rules.update(numbered("C", lead["constraints"]))
        rules.update(numbered("A", lead["acceptance"]))
        self.state["lead"] = lead
        independent = self.ask(r.ARCH, "independent_analysis", r.ARCH_TASK + " " + SCOPE,
                               original, r.ANALYSIS, 640)
        self.state["architect"] = independent
        inputs = dict(**original, requirements=rules.copy(), affected_files=lead["affected_files"],
                      independent_analysis=independent)
        # The first draft establishes step IDs in order. Validate its forward references
        # after the steps and any newly identified requirements have received IDs.
        draft_schema = r.obj(overlooked=SCOPED, resolutions=r.array(r.TEXT), steps=r.LIST,
                             unresolved=r.array(objection(r.TEXT, r.TEXT)))
        draft = self.ask(r.ARCH, "reconcile", r.PLAN_TASK + " " + SCOPE +
                         " For unresolved issues use the supplied requirement IDs or new O1, O2, ... "
                         "(general overlooked rules first), and P1, P2, ... in draft step order.",
                         inputs, draft_schema, 896)
        rules.update(scoped_items("O", draft["overlooked"]))
        steps = numbered("P", draft["steps"])
        issue_schema = objection(r.choice(rules), r.choice(steps))
        r.validate(draft["unresolved"], r.array(issue_schema))
        plan = dict(steps=steps, resolutions=draft["resolutions"], unresolved=draft["unresolved"])
        consent_schema = r.obj(approved=r.BOOL, reasons=r.LIST, objections=r.array(issue_schema))
        for round_number in (1, 2):
            proposal = {"plan": plan}
            self.state["planning"].append(proposal)
            review_input = dict(**original, requirements=rules, plan=plan)
            self.event("plan_submitted", round=round_number, requirements=rules, plan=plan)
            consent = self.ask(r.LEAD, "plan_consent", self.planning_review_task + " " + SCOPE +
                               " Read the cited step in full before objecting. Compare its scope to the "
                               "cited rule. If a rule is omitted, cite the step that should implement it.",
                               review_input, consent_schema, 480, "objections")
            proposal["lead_decision"] = consent
            handoff = self.handoff(original, rules, plan, consent)
            if handoff is not None:
                return handoff

            objections = numbered("B", plan["unresolved"] + consent["objections"])
            self.event("plan_disputed", round=round_number, objections=objections)
            if round_number == 2:
                break
            revision_schema = r.obj(steps=r.obj(**dict.fromkeys(steps, r.TEXT)),
                                    responses=r.obj(**dict.fromkeys(objections, r.TEXT)),
                                    unresolved=r.array(issue_schema))
            revision = self.ask(r.ARCH, "revise_plan",
                                "Revise each disputed step under its existing ID. Preserve other "
                                "steps and IDs. For each objection ID explain exactly how the edited "
                                "step addresses its discrepancy and requested correction. Report any "
                                "remaining unresolved issues. " + SCOPE,
                                dict(**review_input, objections=objections), revision_schema, 896)
            check_edits(plan["steps"], revision["steps"], objections)
            plan = dict(steps=revision["steps"], resolutions=plan["resolutions"],
                        addressed={key: dict(objection=issue, response=revision["responses"][key])
                                   for key, issue in objections.items()},
                        unresolved=revision["unresolved"])
        raise ValueError("planning ended with unresolved objections")
