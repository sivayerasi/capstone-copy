"""Meal Planner agent (FR-MP-01 to FR-MP-08, FR-PRO-05).

Builds the prompt from the family profile and asks the planner model (Sonnet) for a 7-day plan.
It only produces a plan. Checking the plan for safety, fixing and dropping dishes is done by the
safety workflow (orchestrator/safety_workflow.py) and joined to this agent in Task 9.

The prompt text lives in two files so it can be read and versioned on its own (NFR-MNT-01):
    prompts/meal_planner.md          standing rules (system prompt)
    prompts/meal_planner_request.md  the per-family request template
"""
from collections import Counter
from dataclasses import dataclass, field
from string import Template
from typing import Optional

from project_nutrition.agents.common import (
    DIET_TEXT, REGION_TEXT, describe_ages, describe_allergies, describe_feedback, describe_members, describe_rules,
    load_prompt)
from project_nutrition.orchestrator.safety_workflow import FixRequest, GuardOutcome, guard_meal_plan, produce_valid
from project_nutrition.schemas.plan import FullWeekPlannerOutput, MealPlannerOutput, Plan
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.validators.safety_validator import SafetyValidator, default_validator

AGENT_NAME = "meal_planner"
FIX_AGENT_NAME = "meal_planner_fix"
MAX_REPEATS = 2  # FR-MP-05: the same dish at most twice a week



def system_prompt() -> str:
    return load_prompt("meal_planner.md")


def build_request(profile: FamilyProfile, feedback: Optional[list] = None,
                  validator: Optional[SafetyValidator] = None) -> str:
    """The per-family request. feedback holds problems from an earlier attempt, so the model can correct itself.

    When a validator is given, the request also lists the words and ingredients this family must avoid."""
    count = len(profile.members)
    return Template(load_prompt("meal_planner_request.md")).substitute(
        diet=DIET_TEXT[profile.diet],
        region=REGION_TEXT[profile.region],
        budget=f"{profile.weekly_budget_inr:g}",
        count=count,
        per_head=round(profile.weekly_budget_inr / count / 7),
        members=describe_members(profile),
        allergies=describe_allergies(profile),
        age_notes=describe_ages(profile),
        rules=describe_rules(profile, validator),
        feedback=describe_feedback(feedback),
    )


def generate_plan(client, profile: FamilyProfile, *, log: Optional[list] = None,
                  validator: Optional[SafetyValidator] = None) -> FullWeekPlannerOutput:
    """Ask the planner model for the full week. Retries a failed call or a bad reply up to 2 times (NFR-REL-01).

    Raises StageFailed if the model still fails. The result is NOT yet checked for allergies or diet.
    """
    log = [] if log is None else log
    validator = validator or default_validator()
    produce = client.producer(AGENT_NAME, "planner", system_prompt(),
                              lambda feedback: build_request(profile, feedback, validator), FullWeekPlannerOutput)
    return produce_valid(AGENT_NAME, produce, FullWeekPlannerOutput, log=log)


def budget_notice(plan: MealPlannerOutput, profile: FamilyProfile) -> Optional[str]:
    """A warning when the planner's own cost estimate is above the budget (FR-MP-06). None when it fits."""
    total = round(sum(m.est_cost_inr for m in plan.meals))
    budget = profile.weekly_budget_inr
    if total <= budget:
        return None
    return (f"The estimated cost of this plan is about Rs {total}, which is above your weekly budget of "
            f"Rs {budget:g}. Costs are estimates.")


def repeated_dishes(plan: MealPlannerOutput, limit: int = MAX_REPEATS) -> dict:
    """Dish names that appear more than `limit` times (FR-MP-05)."""
    counts = Counter(" ".join(m.name.lower().split()) for m in plan.meals)
    return {name: n for name, n in counts.items() if n > limit}


# ---------------------------------------------------------------------------------------------- fix and plan_week
def fix_system_prompt() -> str:
    """The standing rules plus the fix-mode section, so the rules are written only once."""
    return system_prompt() + "\n" + load_prompt("meal_planner_fix.md")


def build_fix_request(profile: FamilyProfile, requests: list, week: MealPlannerOutput,
                      validator: Optional[SafetyValidator] = None) -> str:
    """Ask for replacements for the unsafe meals only. Each request carries the problems found for that meal."""
    replaced = {(r.item.day, r.item.slot) for r in requests}
    others = sorted({m.name for m in week.meals if (m.day, m.slot) not in replaced})
    meals = "\n".join(
        f"- Day {r.item.day} {r.item.slot}: {r.item.name} (ingredients: {', '.join(r.item.key_ingredients)}). "
        f"Problems: {' '.join(r.reasons)}" for r in requests)
    return Template(load_prompt("meal_planner_fix_request.md")).substitute(
        diet=DIET_TEXT[profile.diet], region=REGION_TEXT[profile.region], members=describe_members(profile),
        allergies=describe_allergies(profile), age_notes=describe_ages(profile),
        rules=describe_rules(profile, validator), meals=meals, others=", ".join(others) or "none")


def make_fixer(client, profile: FamilyProfile, validator: SafetyValidator, week: MealPlannerOutput):
    """Return fix(requests) for the safety workflow. One model call replaces all unsafe meals of one attempt."""
    def fix(requests: list):
        prompt = build_fix_request(profile, requests, week, validator)
        return client.run(FIX_AGENT_NAME, "planner", fix_system_prompt(), prompt, MealPlannerOutput)
    return fix


@dataclass
class PlanResult:
    plan: Plan                      # only safe meals, plus notices for the user
    outcome: GuardOutcome           # what was dropped, and why
    log: list = field(default_factory=list)
    initially_unsafe: int = 0       # meals the first answer got wrong
    fix_calls: int = 0              # extra model calls used for fixing
    repeats: dict = field(default_factory=dict)

    @property
    def dropped(self) -> int:
        return len(self.outcome.dropped)


def plan_week(client, profile: FamilyProfile, validator: Optional[SafetyValidator] = None, *,
              log: Optional[list] = None, add_budget_notice: bool = True) -> PlanResult:
    """Generate the week, make sure every meal is safe, and return the plan with notices.

    1. Ask the planner for 28 meals (retries a bad reply up to 2 times).
    2. Check every meal. Send unsafe ones back for a fix, up to 2 attempts (FR-SAF-03).
    3. Drop what is still unsafe and add a notice (FR-SAF-04). An unsafe meal is never returned.
    4. Add a budget notice if the planner's own estimate is above the budget (FR-MP-06). The pipeline switches this
       off, because the shopping list gives the real figure.
    Raises StageFailed when the model keeps failing or no safe meal is left.
    """
    log = [] if log is None else log
    validator = validator or default_validator()
    week = generate_plan(client, profile, log=log, validator=validator)
    initially_unsafe = len(validator.unsafe_meals(week, profile))
    plan, outcome = guard_meal_plan(week, profile, validator, make_fixer(client, profile, validator, week), log=log)
    notice = budget_notice(plan, profile) if add_budget_notice else None
    if notice:
        plan = plan.model_copy(update={"notices": plan.notices + [notice]})
    return PlanResult(plan=plan, outcome=outcome, log=log, initially_unsafe=initially_unsafe,
                      fix_calls=sum(1 for e in log if e.kind == "fix_requested"), repeats=repeated_dishes(plan))
