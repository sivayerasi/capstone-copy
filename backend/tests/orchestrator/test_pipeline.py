import itertools
import json

import pytest

from project_nutrition.orchestrator import PipelineFailed, run_pipeline
from project_nutrition.validators import default_validator
from tests.fakes import PipelineFake, default_ingredient, default_planner, default_recipe, raises


@pytest.fixture
def spike(profiles):
    return profiles["south_veg_nut_allergy"]


def norm(name):
    return " ".join(name.lower().split())


# ---------------------------------------------------------------- the normal run
def test_a_full_run_gives_a_complete_plan(spike):
    fake = PipelineFake()
    result = run_pipeline(fake.client(), spike)
    assert len(result.plan.meals) == 28 and result.plan.is_complete and result.complete
    assert len(result.ingredients) == 14 and len(result.recipes) == 14 and result.notices == []
    assert result.shopping_list.total_inr > 0 and result.shopping_list.is_estimate is True
    assert (fake.count("FullWeekPlannerOutput"), fake.count("IngredientAgentOutput"), fake.count("RecipeBatchDraft")) == (1, 1, 4)
    assert set(result.usage["by_agent"]) == {"meal_planner", "ingredient", "recipe"}
    assert result.usage["totals"]["calls"] == 6 and result.usage["cost_usd"] > 0


def test_stats_describe_the_run(spike):
    result = run_pipeline(PipelineFake().client(), spike)
    s = result.stats
    assert (s["meals_planned"], s["meals_final"], s["dishes"], s["recipes"], s["recipe_calls"]) == (28, 28, 14, 14, 4)
    assert (s["plan_fix_calls"], s["ingredient_fix_calls"], s["recipe_fix_calls"], s["dishes_dropped_unsafe"]) == (0, 0, 0, 0)
    assert s["recipes_missing"] == [] and set(s["stage_seconds"]) == {"planning", "ingredients", "shopping_list", "recipes"}


def test_stage_times_use_the_clock(spike):
    ticks = itertools.count()
    result = run_pipeline(PipelineFake().client(), spike, clock=lambda: float(next(ticks)))
    assert all(v >= 1 for v in result.stats["stage_seconds"].values()) and result.stats["seconds"] > 0


def test_the_shopping_list_recipes_and_plan_agree(spike):
    """AC-09: the shopping list quantity equals the sum of the recipe quantities over the meals of the week."""
    result = run_pipeline(PipelineFake().client(), spike)
    recipes = {norm(r.dish_name): r for r in result.recipes}
    rice = sum(i.quantity for m in result.plan.meals for i in recipes[norm(m.name)].ingredients if i.name == "rice")
    line = next(i for i in result.shopping_list.items if "rice" in i.name.lower())
    assert rice == pytest.approx(5.6) and line.quantity == pytest.approx(rice) and line.unit == "kg"
    assert line.price_inr == pytest.approx(5.6 * 60)


def test_recipes_use_the_ingredient_agents_amounts(spike):
    result = run_pipeline(PipelineFake().client(), spike)
    amounts = {norm(d.dish_name): d.ingredients for d in result.ingredients}
    assert all(r.ingredients == amounts[norm(r.dish_name)] for r in result.recipes)


def test_everything_in_the_result_is_safe(profiles):
    validator = default_validator()
    for name, profile in profiles.items():
        result = run_pipeline(PipelineFake().client(), profile)
        assert result.complete, name
        assert validator.unsafe_meals(result.plan, profile) == []
        assert all(validator.check_dish_ingredients(d, profile).safe for d in result.ingredients)
        assert validator.check_shopping_list(result.shopping_list, profile).safe
        assert all(validator.check_recipe(r, profile).safe for r in result.recipes)
        assert all(r.servings == len(profile.members) for r in result.recipes)


def test_one_worker_or_three_gives_the_same_result(spike):
    one = run_pipeline(PipelineFake().client(), spike, max_workers=1)
    three = run_pipeline(PipelineFake().client(), spike, max_workers=3)
    assert one.shopping_list == three.shopping_list
    assert [r.model_dump() for r in one.recipes] == [r.model_dump() for r in three.recipes]


def test_the_result_can_be_stored_as_json(spike):
    result = run_pipeline(PipelineFake().client(), spike)
    for part in (result.plan, result.shopping_list, result.recipes[0], result.ingredients[0]):
        json.dumps(part.model_dump())


# ---------------------------------------------------------------- progress
def test_progress_events_go_in_order_to_one_hundred_percent(spike):
    seen = []
    run_pipeline(PipelineFake().client(), spike, progress=seen.append)
    assert [(e.stage, e.status) for e in seen] == [
        ("planning", "started"), ("planning", "finished"), ("ingredients", "started"), ("ingredients", "finished"),
        ("shopping_list", "started"), ("shopping_list", "finished"), ("recipes", "started"), ("recipes", "finished"),
        ("done", "finished")]
    percents = [e.percent for e in seen]
    assert percents == sorted(percents) and percents[0] == 0 and percents[-1] == 100
    assert all(e.message for e in seen)


def test_a_broken_progress_callback_does_not_stop_the_plan(spike):
    def broken(event):
        raise ValueError("display crashed")

    result = run_pipeline(PipelineFake().client(), spike, progress=broken)
    assert result.complete and any(e.kind == "progress_failed" for e in result.events)


# ---------------------------------------------------------------- the safety steps inside the pipeline
def test_an_unsafe_meal_from_the_planner_is_fixed(spike):
    def planner(prompt):
        out = default_planner(prompt)
        out["meals"][5].update(name="Peanut Rice", key_ingredients=["rice", "peanuts"])
        return out

    def plan_fix(prompt):
        return {"meals": [{"day": 2, "slot": "lunch", "name": "Dish A", "key_ingredients": ["rice", "toor dal"],
                           "est_cost_inr": 90}]}

    fake = PipelineFake(planner=planner, plan_fix=plan_fix)
    result = run_pipeline(fake.client(), spike)
    assert result.stats["plan_fix_calls"] == 1 and result.stats["meals_unsafe_first_answer"] == 1
    assert result.complete and all("peanut" not in m.name.lower() for m in result.plan.meals)


def test_a_dish_with_unsafe_ingredients_is_removed_everywhere(spike):
    def ingredient(prompt):
        out = default_ingredient(prompt)
        for dish in out["dishes"]:
            if dish["dish_name"] == "Dish C":
                dish["ingredients"].append({"name": "cashews", "quantity": 0.05, "unit": "kg"})
        return out

    fake = PipelineFake(ingredient=ingredient, ingredient_fix=lambda p: {"dishes": [
        {"dish_name": "Dish C", "ingredients": [{"name": "cashews", "quantity": 0.05, "unit": "kg"}]}]})
    result = run_pipeline(fake.client(), spike)
    assert result.stats["dishes_dropped_unsafe"] == 1 and result.stats["ingredient_fix_calls"] == 2
    assert len(result.plan.meals) == 26 and all(m.name != "Dish C" for m in result.plan.meals)       # used twice
    assert all(norm(d.dish_name) != "dish c" for d in result.ingredients)
    assert all(r.dish_name != "Dish C" for r in result.recipes)
    rice = next(i for i in result.shopping_list.items if "rice" in i.name.lower())
    assert rice.quantity == pytest.approx(26 * 0.2)                                                   # no cashew dish counted
    assert not result.complete and any("Dish C" in n and "left out" in n for n in result.notices)


def test_a_failed_recipe_group_keeps_the_rest_of_the_plan(spike):
    def recipe(prompt):
        if "- Dish A:" in prompt:
            raise RuntimeError("model down")
        return default_recipe(prompt)

    result = run_pipeline(PipelineFake(recipe=recipe).client(), spike)
    assert len(result.plan.meals) == 28 and len(result.recipes) == 10 and not result.complete
    assert len(result.stats["recipes_missing"]) == 4 and result.shopping_list.total_inr > 0
    assert any("could not write the recipes" in n for n in result.notices)


def test_an_unsafe_recipe_that_cannot_be_fixed_is_left_out_but_the_meal_stays(spike):
    def recipe(prompt):
        out = default_recipe(prompt)
        for r in out["recipes"]:
            if r["dish_name"] == "Dish B":
                r["steps"].append("Garnish with roasted cashews.")
        return out

    result = run_pipeline(PipelineFake(recipe=recipe, recipe_fix=lambda p: {"recipes": [
        {"dish_name": "Dish B", "steps": ["Add cashews."], "prep_min": 1, "cook_min": 1, "servings": 4}]}).client(), spike)
    assert len(result.plan.meals) == 28 and len(result.recipes) == 13 and not result.complete
    assert result.stats["recipes_missing"] == ["Dish B"]


# ---------------------------------------------------------------- budget
def test_the_budget_notice_comes_from_the_shopping_list_only(profiles):
    def ingredient(prompt):
        out = default_ingredient(prompt)
        for dish in out["dishes"]:
            dish["ingredients"][0]["quantity"] = 4          # 4 kg of rice per dish
        return out

    result = run_pipeline(PipelineFake(ingredient=ingredient).client(), profiles["low_budget_family"])
    assert result.shopping_list.budget_warning is True
    assert sum("budget" in n for n in result.notices) == 1 and "shopping list" in result.notices[0]


def test_no_budget_notice_when_the_list_fits(spike):
    assert run_pipeline(PipelineFake().client(), spike).notices == []


# ---------------------------------------------------------------- failures
def test_planning_that_keeps_failing_stops_the_pipeline_with_a_clear_message(spike):
    fake = PipelineFake(planner=raises("model down"))
    seen = []
    with pytest.raises(PipelineFailed) as exc:
        run_pipeline(fake.client(), spike, progress=seen.append)
    assert exc.value.stage == "planning" and "could not plan" in str(exc.value)
    assert fake.count("FullWeekPlannerOutput") == 3 and fake.count("IngredientAgentOutput") == 0   # tried 3 times, then stopped
    assert seen[-1].status == "failed" and seen[-1].stage == "planning"
    assert [e.kind for e in exc.value.events].count("attempt_failed") == 3


def test_ingredient_stage_that_keeps_failing_stops_the_pipeline(spike):
    fake = PipelineFake(ingredient=raises("model down"))
    with pytest.raises(PipelineFailed) as exc:
        run_pipeline(fake.client(), spike)
    assert exc.value.stage == "ingredients" and fake.count("IngredientAgentOutput") == 3
    assert fake.count("RecipeBatchDraft") == 0


def test_if_every_dish_is_dropped_the_pipeline_fails(spike):
    def ingredient(prompt):
        out = default_ingredient(prompt)
        for dish in out["dishes"]:
            dish["ingredients"].append({"name": "cashews", "quantity": 0.05, "unit": "kg"})
        return out

    fake = PipelineFake(ingredient=ingredient, ingredient_fix=ingredient)
    with pytest.raises(PipelineFailed, match="No safe meals"):
        run_pipeline(fake.client(), spike)
    assert fake.count("RecipeBatchDraft") == 0


def test_a_failed_run_does_not_leak_usage_into_the_next(spike):
    fake = PipelineFake()
    client = fake.client()
    run_pipeline(client, spike)
    second = run_pipeline(client, spike)
    assert second.usage["totals"]["calls"] == 6          # only this run's calls, though the client was reused
