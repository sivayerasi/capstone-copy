import json
from pathlib import Path

import pytest

from project_nutrition.agents import build_fix_request, plan_week
from project_nutrition.agents.meal_planner import fix_system_prompt, system_prompt
from project_nutrition.orchestrator import FixRequest, StageFailed
from project_nutrition.schemas import FullWeekPlannerOutput, Meal, MealPlannerOutput
from project_nutrition.schemas.plan import SLOTS
from project_nutrition.services import BedrockClient, BedrockSettings
from project_nutrition.validators import default_validator

CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "safety_cases.json").read_text())

PEANUT = {"day": 4, "slot": "lunch", "name": "Tamarind Rice with Brinjal Curry",
          "key_ingredients": ["rice", "tamarind", "brinjal", "peanuts"], "est_cost_inr": 90}
SAFE_LUNCH = {"day": 4, "slot": "lunch", "name": "Lemon Rice with Cucumber Raita",
              "key_ingredients": ["rice", "lemon", "curry leaves", "mustard seeds", "cucumber", "curd"], "est_cost_inr": 70}
LEMON_RICE = {"day": 4, "slot": "lunch", "name": "Lemon Rice",
              "key_ingredients": ["rice", "lemon", "curry leaves", "mustard seeds", "turmeric powder"], "est_cost_inr": 60}


def week(cost=100, replace=None):
    meals = [{"day": d, "slot": s, "name": f"Dish {d}-{s}", "key_ingredients": ["rice", "toor dal", "turmeric powder"],
              "est_cost_inr": cost} for d in range(1, 8) for s in SLOTS]
    for meal in replace or []:
        meals = [meal if (m["day"], m["slot"]) == (meal["day"], meal["slot"]) else m for m in meals]
    return meals


class Result:
    def __init__(self, output):
        self.structured_output = output
        self.metrics = type("M", (), {"accumulated_usage": {"inputTokens": 500, "outputTokens": 400}})()


class Scripted:
    """Fake model. Answers depend on the schema asked for: full week, or fix (a few meals)."""

    def __init__(self, week_meals, fix_outcomes=()):
        self.answers = {FullWeekPlannerOutput: [week_meals], MealPlannerOutput: list(fix_outcomes)}
        self.prompts = {FullWeekPlannerOutput: [], MealPlannerOutput: []}
        self.systems = []

    def client(self):
        outer = self

        class Agent:
            def __init__(self, system):
                self.system = system

            def __call__(self, prompt, structured_output_model=None):
                schema = structured_output_model
                outer.prompts[schema].append(prompt)
                outer.systems.append((schema, self.system))
                options = outer.answers[schema]
                outcome = options[min(len(outer.prompts[schema]), len(options)) - 1]
                if isinstance(outcome, BaseException):
                    raise outcome
                model = FullWeekPlannerOutput if schema is FullWeekPlannerOutput else MealPlannerOutput
                return Result(model.model_validate({"meals": outcome}))

        settings = BedrockSettings(region="us-east-1", planner_model_id="sonnet", fast_model_id="haiku")
        return BedrockClient(settings, model_factory=lambda kind: kind, agent_factory=lambda m, s: Agent(s),
                             sleep=lambda x: None)


@pytest.fixture
def spike(profiles):
    return profiles["south_veg_nut_allergy"]


def test_a_safe_week_needs_no_fix(spike):
    fake = Scripted(week())
    result = plan_week(fake.client(), spike)
    assert len(result.plan.meals) == 28 and result.plan.is_complete
    assert (result.initially_unsafe, result.fix_calls, result.dropped) == (0, 0, 0)
    assert result.plan.notices == [] and fake.prompts[MealPlannerOutput] == []


def test_an_unsafe_meal_is_fixed_with_one_extra_call(spike):
    fake = Scripted(week(replace=[PEANUT]), [[LEMON_RICE]])
    result = plan_week(fake.client(), spike)
    assert len(result.plan.meals) == 28 and result.plan.notices == []
    assert [m.name for m in result.plan.meals if m.day == 4 and m.slot == "lunch"] == ["Lemon Rice"]
    assert (result.initially_unsafe, result.fix_calls, result.dropped) == (1, 1, 0)
    assert default_validator().unsafe_meals(result.plan, spike) == []


def test_the_fix_request_names_the_meal_the_problem_and_the_rules(spike):
    fake = Scripted(week(replace=[PEANUT]), [[LEMON_RICE]])
    plan_week(fake.client(), spike)
    prompt = fake.prompts[MealPlannerOutput][0]
    assert "Day 4 lunch: Tamarind Rice with Brinjal Curry" in prompt
    assert "Mother is allergic to nuts" in prompt and "peanuts" in prompt
    assert "must NOT appear" in prompt and "nuts (Mother)" in prompt
    assert "Dish 1-breakfast" in prompt                       # other dishes, so the model can keep variety
    assert "Dish 4-lunch" not in prompt and "Tamarind Rice with Brinjal Curry (ingredients" in prompt
    assert "Return ONLY the replacement meals" in prompt


def test_fix_calls_use_the_planner_model_and_the_fix_system_prompt(spike):
    fake = Scripted(week(replace=[PEANUT]), [[LEMON_RICE]])
    client = fake.client()
    plan_week(client, spike)
    systems = dict(fake.systems)
    assert systems[FullWeekPlannerOutput] == system_prompt()
    assert systems[MealPlannerOutput] == fix_system_prompt()
    assert fix_system_prompt().startswith(system_prompt()) and "Fix mode" in fix_system_prompt()
    assert {r.agent for r in client.usage.records} == {"meal_planner", "meal_planner_fix"}
    assert all(r.kind == "planner" for r in client.usage.records)


def test_a_second_attempt_carries_the_new_problem(spike):
    still_bad = dict(LEMON_RICE, name="Peanut Rice", key_ingredients=["rice", "groundnut"])
    fake = Scripted(week(replace=[PEANUT]), [[still_bad], [LEMON_RICE]])
    result = plan_week(fake.client(), spike)
    second = fake.prompts[MealPlannerOutput][1]
    assert "Peanut Rice" in second and "groundnut" in second
    assert result.fix_calls == 2 and result.dropped == 0 and len(result.plan.meals) == 28


def test_a_meal_that_cannot_be_fixed_is_dropped_with_a_notice(spike):
    fake = Scripted(week(replace=[PEANUT]), [[PEANUT]])
    result = plan_week(fake.client(), spike)
    assert len(result.plan.meals) == 27 and not result.plan.is_complete
    assert result.fix_calls == 2 and result.dropped == 1
    assert len(result.plan.notices) == 1 and "Day 4 lunch" in result.plan.notices[0]
    assert default_validator().unsafe_meals(result.plan, spike) == []


def test_a_failing_fix_call_still_ends_with_a_safe_plan(spike):
    fake = Scripted(week(replace=[PEANUT]), [RuntimeError("model down")])
    result = plan_week(fake.client(), spike)
    assert result.dropped == 1 and len(result.plan.meals) == 27
    assert default_validator().unsafe_meals(result.plan, spike) == []


def test_a_locked_unsafe_meal_is_dropped_without_a_fix_call(spike):
    fake = Scripted(week(replace=[dict(PEANUT, locked=True)]), [[LEMON_RICE]])
    result = plan_week(fake.client(), spike)
    assert fake.prompts[MealPlannerOutput] == []
    assert result.dropped == 1 and "locked" in result.plan.notices[0]


def test_a_budget_notice_is_added_when_the_estimate_is_over(spike):
    result = plan_week(Scripted(week(cost=200)).client(), spike)          # 28 x 200 = 5600 > 4000
    assert len(result.plan.notices) == 1 and "above your weekly budget" in result.plan.notices[0]


def test_budget_and_dropped_notices_come_together(spike):
    result = plan_week(Scripted(week(cost=200, replace=[PEANUT]), [[PEANUT]]).client(), spike)
    assert len(result.plan.notices) == 2
    assert "left out" in result.plan.notices[0] and "budget" in result.plan.notices[1]


def test_if_nothing_is_safe_the_step_fails(spike):
    all_bad = [dict(PEANUT, day=d, slot=s, name=f"Peanut {d}-{s}") for d in range(1, 8) for s in SLOTS]
    with pytest.raises(StageFailed):
        plan_week(Scripted(all_bad, [all_bad[:3]]).client(), spike)


def test_a_failing_first_call_is_retried_then_reported(spike):
    fake = Scripted([], [])
    fake.answers[FullWeekPlannerOutput] = [RuntimeError("down")]
    with pytest.raises(StageFailed):
        plan_week(fake.client(), spike)
    assert len(fake.prompts[FullWeekPlannerOutput]) == 3


def test_build_fix_request_lists_every_unsafe_meal(spike):
    meals = [Meal.model_validate(PEANUT), Meal.model_validate(dict(PEANUT, day=5, name="Cashew Upma"))]
    requests = [FixRequest(m, ["Problem A", "Problem B"], 1) for m in meals]
    text = build_fix_request(spike, requests, FullWeekPlannerOutput.model_validate({"meals": week()}), default_validator())
    assert text.count("- Day ") == 2 and "Problem A Problem B" in text and "$" not in text


# ---------------------------------------------------------------- the main safety promise, on all sample families
@pytest.mark.parametrize("case", CASES["must_flag"], ids=[c["id"] for c in CASES["must_flag"]])
def test_no_unsafe_meal_survives_for_any_known_unsafe_dish(profiles, case):
    """Inject each known unsafe dish into a week. The fix agent keeps returning it. It must end up dropped."""
    profile = profiles[case["family"]]
    bad = {"day": 2, "slot": "dinner", "name": case["dish"], "key_ingredients": case["ingredients"], "est_cost_inr": 80}
    fake = Scripted(week(replace=[bad]), [[bad]])
    result = plan_week(fake.client(), profile)
    assert default_validator().unsafe_meals(result.plan, profile) == []
    assert result.dropped == 1 and len(result.plan.meals) == 27
