import json

import pytest

from project_nutrition.orchestrator import (
    StageFailed, guard_ingredients, guard_recipes, produce_valid, run_meal_planner)
from project_nutrition.schemas import (
    FamilyProfile, IngredientAgentOutput, MealPlannerOutput, RecipeBatchOutput)
from project_nutrition.validators import SafetyValidator

PEANUT_DISH = {"day": 4, "slot": "lunch", "name": "Tamarind Rice with Brinjal Curry and Curd",
               "key_ingredients": ["rice", "tamarind", "brinjal", "yogurt", "peanuts"], "est_cost_inr": 90}
SAFE_REPLACEMENT = {"day": 4, "slot": "lunch", "name": "Lemon Rice",
                    "key_ingredients": ["rice", "lemon", "curry leaves", "mustard seeds"], "est_cost_inr": 70}


@pytest.fixture(scope="module")
def validator():
    return SafetyValidator.from_files()


@pytest.fixture
def profile(families):
    data = {k: v for k, v in families["south_veg_nut_allergy"].items() if k != "description"}
    return FamilyProfile.model_validate(data)


def meal(day, slot, name, ingredients, **kw):
    return {"day": day, "slot": slot, "name": name, "key_ingredients": ingredients, "est_cost_inr": 60, **kw}


def planner_output(*extra):
    meals = [meal(1, "breakfast", "Idli", ["rice", "urad dal"]),
             meal(1, "lunch", "Sambar Rice", ["rice", "toor dal", "tamarind"]), *extra]
    return json.dumps({"meals": meals})


class FakeAgent:
    """Records every call and answers from a list. A callable in the list is run, an exception is raised."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, arg=None):
        self.calls.append(arg)
        answer = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer(arg) if callable(answer) else answer


def fixed(*meals):
    return json.dumps({"meals": list(meals)})


# ---------------------------------------------------------------- guard: meals
def test_a_safe_plan_needs_no_fix(validator, profile):
    fix = FakeAgent()
    plan, outcome = run_meal_planner(FakeAgent(planner_output()), fix, profile, validator)
    assert fix.calls == [] and plan.notices == [] and len(plan.meals) == 2 and outcome.dropped == []


def test_unsafe_meal_is_fixed_on_the_first_try(validator, profile):
    fix = FakeAgent(fixed(SAFE_REPLACEMENT))
    plan, outcome = run_meal_planner(FakeAgent(planner_output(PEANUT_DISH)), fix, profile, validator)
    assert len(fix.calls) == 1
    request = fix.calls[0][0]
    assert request.item.name.startswith("Tamarind Rice") and request.attempt == 1
    assert "Mother is allergic to nuts" in request.reasons[0]
    assert [m.name for m in plan.meals] == ["Idli", "Sambar Rice", "Lemon Rice"]
    assert plan.notices == [] and outcome.dropped == []


def test_fix_can_succeed_on_the_second_try(validator, profile):
    still_bad = dict(SAFE_REPLACEMENT, name="Peanut Rice", key_ingredients=["rice", "groundnut"])
    fix = FakeAgent(fixed(still_bad), fixed(SAFE_REPLACEMENT))
    plan, _ = run_meal_planner(FakeAgent(planner_output(PEANUT_DISH)), fix, profile, validator)
    assert len(fix.calls) == 2
    assert fix.calls[1][0].attempt == 2 and "Peanut Rice" in fix.calls[1][0].item.name
    assert plan.meals[-1].name == "Lemon Rice"


def test_meal_that_is_never_fixed_is_dropped_after_two_tries(validator, profile):
    fix = FakeAgent(fixed(PEANUT_DISH))  # always returns the same unsafe dish
    log = []
    plan, outcome = run_meal_planner(FakeAgent(planner_output(PEANUT_DISH)), fix, profile, validator, log=log)
    assert len(fix.calls) == 2
    assert [m.name for m in plan.meals] == ["Idli", "Sambar Rice"] and not plan.is_complete
    assert len(plan.notices) == 1 and "Day 4 lunch" in plan.notices[0] and "left out" in plan.notices[0]
    assert outcome.dropped[0].reasons
    assert [e.kind for e in log if e.kind in ("fix_requested", "still_unsafe", "dropped")] == [
        "fix_requested", "still_unsafe", "fix_requested", "still_unsafe", "dropped"]


def test_an_unsafe_meal_is_never_returned(validator, profile):
    fix = FakeAgent(fixed(PEANUT_DISH))
    plan, _ = run_meal_planner(FakeAgent(planner_output(PEANUT_DISH)), fix, profile, validator)
    assert validator.unsafe_meals(plan, profile) == []


@pytest.mark.parametrize("bad_fix", ["not json at all", '{"meals": [{"day": 9}]}', RuntimeError("model timeout")])
def test_a_broken_fix_call_uses_up_an_attempt_and_the_dish_is_dropped(validator, profile, bad_fix):
    fix = FakeAgent(bad_fix)
    plan, outcome = run_meal_planner(FakeAgent(planner_output(PEANUT_DISH)), fix, profile, validator)
    assert len(fix.calls) == 2 and len(outcome.dropped) == 1 and len(plan.meals) == 2


def test_fix_cannot_change_other_meals_or_add_new_ones(validator, profile):
    sneaky = fixed(dict(SAFE_REPLACEMENT, day=5), meal(1, "breakfast", "Changed Idli", ["rice"]))
    fix = FakeAgent(sneaky)
    plan, outcome = run_meal_planner(FakeAgent(planner_output(PEANUT_DISH)), fix, profile, validator)
    assert [m.name for m in plan.meals] == ["Idli", "Sambar Rice"]
    assert len(outcome.dropped) == 1


def test_a_locked_unsafe_meal_is_dropped_without_a_fix(validator, profile):
    locked = dict(PEANUT_DISH, locked=True)
    other_bad = meal(2, "dinner", "Cashew Upma", ["semolina", "cashews"])
    fix = FakeAgent(fixed(dict(SAFE_REPLACEMENT, day=2, slot="dinner")))
    plan, outcome = run_meal_planner(FakeAgent(planner_output(locked, other_bad)), fix, profile, validator)
    sent = [r.item.name for r in fix.calls[0]]
    assert sent == ["Cashew Upma"]
    assert any("locked" in n for n in plan.notices)
    assert [m.name for m in plan.meals] == ["Idli", "Sambar Rice", "Lemon Rice"]


def test_vague_ingredient_is_sent_back_with_a_clear_reason(validator, profile):
    vague = meal(2, "lunch", "Veg Pulao", ["rice", "vegetables", "spices"])
    fix = FakeAgent(fixed(meal(2, "lunch", "Veg Pulao", ["rice", "carrot", "green peas", "cumin"])))
    plan, _ = run_meal_planner(FakeAgent(planner_output(vague)), fix, profile, validator)
    assert "not a recognised ingredient" in fix.calls[0][0].reasons[0]
    assert plan.meals[-1].key_ingredients == ["rice", "carrot", "green peas", "cumin"]


def test_if_nothing_is_safe_the_stage_fails(validator, profile):
    only_bad = json.dumps({"meals": [PEANUT_DISH]})
    with pytest.raises(StageFailed, match="no safe meals"):
        run_meal_planner(FakeAgent(only_bad), FakeAgent(only_bad), profile, validator)


def test_results_for_other_families_are_also_safe(validator):
    """Whatever the fix agent returns, nothing unsafe comes out, for several families."""
    cases = [("dairy", "vegetarian", "ghee"), ("gluten", "vegetarian", "maida"), ("egg", "eggetarian", "egg"),
             ("seafood", "non_vegetarian", "prawns"), ("sesame", "vegan", "sesame oil"), (None, "vegan", "paneer")]
    for allergen, diet, bad in cases:
        profile = FamilyProfile.model_validate(dict(
            members=[dict(label="A", age=30, gender="female", allergies=[allergen] if allergen else [])],
            diet=diet, region="north_indian", weekly_budget_inr=3000))
        planner = json.dumps({"meals": [meal(1, "lunch", "Test dish", ["rice", bad])]})
        fix = FakeAgent(planner)  # keeps returning the bad dish
        try:
            plan, _ = run_meal_planner(FakeAgent(planner), fix, profile, validator)
        except StageFailed:
            continue  # nothing safe left is also acceptable
        assert validator.unsafe_meals(plan, profile) == [], (allergen, diet, bad)


# ---------------------------------------------------------------- produce_valid
def test_invalid_json_is_retried_with_feedback_then_succeeds():
    agent = FakeAgent("oops", "{bad json", planner_output())
    log = []
    out = produce_valid("meal_planner", agent, MealPlannerOutput, log=log)
    assert len(agent.calls) == 3 and len(out.meals) == 2
    assert agent.calls[0] is None and "not valid JSON" in agent.calls[1][0]
    assert [e.kind for e in log] == ["attempt_failed", "attempt_failed"]


def test_gives_up_after_two_retries_and_reports():
    agent = FakeAgent("nope")
    with pytest.raises(StageFailed) as exc:
        produce_valid("meal_planner", agent, MealPlannerOutput, log=[])
    assert len(agent.calls) == 3  # first call plus 2 retries
    assert exc.value.stage == "meal_planner" and len(exc.value.problems) == 3


def test_a_failed_agent_call_is_retried_too():
    agent = FakeAgent(TimeoutError("slow"), planner_output())
    out = produce_valid("meal_planner", agent, MealPlannerOutput, log=[])
    assert len(agent.calls) == 2 and out.meals


def test_wrong_shape_is_retried():
    agent = FakeAgent('{"meals": []}', planner_output())
    assert produce_valid("meal_planner", agent, MealPlannerOutput, log=[]).meals
    assert len(agent.calls) == 2


def test_run_meal_planner_reports_a_stage_failure():
    with pytest.raises(StageFailed):
        run_meal_planner(FakeAgent("bad"), FakeAgent(), None, None)


# ---------------------------------------------------------------- other agents
def dish_ing(name, *ingredients):
    return {"dish_name": name, "ingredients": [{"name": n, "quantity": 0.2, "unit": "kg"} for n in ingredients]}


def test_ingredient_dish_is_fixed_or_dropped(validator, profile):
    output = IngredientAgentOutput.model_validate({"dishes": [
        dish_ing("Lemon Rice", "rice", "lemon"), dish_ing("Coconut Chutney", "peanuts", "coconut"),
        dish_ing("Cashew Upma", "semolina", "cashews")]})
    good = {"dishes": [dish_ing("Coconut Chutney", "coconut", "green chilli")]}
    fix = FakeAgent(json.dumps(good), json.dumps({"dishes": [dish_ing("Cashew Upma", "cashews")]}))
    outcome = guard_ingredients(output, profile, validator, fix, log=[])
    assert [d.dish_name for d in outcome.items] == ["Lemon Rice", "Coconut Chutney"]
    assert [d.label for d in outcome.dropped] == ["'Cashew Upma'"]
    assert len(outcome.notices) == 1


def test_recipe_with_a_nut_garnish_is_fixed(validator, profile):
    def recipe(name, steps):
        return {"dish_name": name, "ingredients": [{"name": "rice", "quantity": 0.5, "unit": "kg"}], "steps": steps,
                "prep_min": 5, "cook_min": 15, "servings": 4}
    output = RecipeBatchOutput.model_validate({"recipes": [
        recipe("Lemon Rice", ["Cook rice.", "Garnish with roasted cashews."]), recipe("Plain Rice", ["Cook rice."])]})
    fix = FakeAgent(json.dumps({"recipes": [recipe("Lemon Rice", ["Cook rice.", "Garnish with curry leaves."])]}))
    outcome = guard_recipes(output, profile, validator, fix, log=[])
    assert [r.dish_name for r in outcome.items] == ["Lemon Rice", "Plain Rice"]
    assert "step 2" in fix.calls[0][0].reasons[0]
    assert outcome.dropped == []


def test_the_fix_request_event_records_the_reasons(validator, profile):
    log = []
    run_meal_planner(FakeAgent(planner_output(PEANUT_DISH)), FakeAgent(fixed(SAFE_REPLACEMENT)), profile, validator, log=log)
    event = next(e for e in log if e.kind == "fix_requested")
    assert "Day 4 lunch" in event.detail and "Mother is allergic to nuts" in event.detail
