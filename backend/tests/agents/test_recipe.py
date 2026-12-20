import json
import re
from pathlib import Path

import pytest

from project_nutrition.agents import plan_recipes
from project_nutrition.agents.recipe import (
    assemble, build_fix_request, build_request, check_coverage, chunks, fix_system_prompt, system_prompt)
from project_nutrition.orchestrator import FixRequest
from project_nutrition.schemas import AgentOutputError, DishIngredients, RecipeBatchDraft
from project_nutrition.services import check_no_personal_data
from project_nutrition.validators import default_validator
from tests.fakes import FakeBedrock

CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "safety_cases.json").read_text())


def dish(name, *items):
    return DishIngredients.model_validate({"dish_name": name, "ingredients": [
        {"name": n, "quantity": q, "unit": u} for n, q, u in items]})


def draft(name, steps=("Heat the oil.", "Cook until soft."), **kw):
    return {"dish_name": name, "steps": list(steps), "prep_min": 10, "cook_min": 20, "servings": 4, **kw}


def dishes(n):
    return [dish(f"Dish {i}", ("rice", 0.2 + i / 100, "kg"), ("toor dal", 0.1, "kg")) for i in range(1, n + 1)]


def requested_names(prompt):
    """The dish names listed in a request, in order."""
    return re.findall(r"^- ([^:\n]+):", prompt.split("Dishes (amounts")[1] if "Dishes (amounts" in prompt else prompt, re.M)


def answer_all(prompt):
    return {"recipes": [draft(n) for n in requested_names(prompt)]}


@pytest.fixture
def spike(profiles):
    return profiles["south_veg_nut_allergy"]


# ---------------------------------------------------------------- the pieces
def test_chunks_make_groups_of_four():
    assert [len(c) for c in chunks(list(range(10)))] == [4, 4, 2]
    assert chunks([]) == [] and [len(c) for c in chunks(list(range(4)))] == [4]


def test_prompt_rules():
    text = system_prompt().lower()
    for must_have in ["use only the ingredients you were given", "do not repeat the amounts", "regional style", "4 to 10 steps",
                      "copy the number of servings", "prep_min", "cook_min", "tips", "never write an allergen"]:
        assert must_have in text, must_have
    assert fix_system_prompt().startswith(system_prompt()) and "Fix mode" in fix_system_prompt()
    check_no_personal_data(system_prompt(), fix_system_prompt())


def test_request_lists_dishes_with_amounts_and_the_servings(spike):
    text = build_request(spike, [dish("Lemon Rice", ("rice", 0.26, "kg"), ("lemon", 2, "piece"))], None, default_validator())
    assert "- Lemon Rice: rice 0.26 kg, lemon 2 piece" in text and "Servings: 4" in text
    assert "must NOT appear" in text and "nuts (Mother)" in text and "$" not in text
    assert "Return one recipe for each of the 1 dishes" in text


def test_request_adds_feedback_only_on_retry(spike):
    d = dishes(1)
    assert "could not be used" not in build_request(spike, d)
    assert "- Missing recipes for: Dish 1" in build_request(spike, d, ["Missing recipes for: Dish 1"])


def test_every_family_request_is_clean(profiles):
    for profile in profiles.values():
        text = build_request(profile, dishes(4), None, default_validator())
        assert "$" not in text and f"Servings: {len(profile.members)}" in text
        check_no_personal_data(text)


def test_check_coverage_orders_trims_and_reports_missing():
    batch = dishes(3)
    out = RecipeBatchDraft.model_validate({"recipes": [draft("Dish 3"), draft("Extra"), draft("dish 1 "), draft("Dish 2")]})
    assert [r.dish_name for r in check_coverage(out, batch).recipes] == ["dish 1 ".strip(), "Dish 2", "Dish 3"]
    short = RecipeBatchDraft.model_validate({"recipes": [draft("Dish 1")]})
    with pytest.raises(AgentOutputError, match="Missing recipes for: Dish 2, Dish 3"):
        check_coverage(short, batch)


def test_assemble_takes_ingredients_from_the_ingredient_agent_and_servings_from_the_family():
    d = dish("Lemon Rice", ("rice", 0.26, "kg"), ("lemon", 2, "piece"))
    recipe = assemble(RecipeBatchDraft.model_validate({"recipes": [draft("lemon rice", servings=9)]}).recipes[0], d, 4)
    assert recipe.ingredients == d.ingredients and recipe.dish_name == "Lemon Rice" and recipe.servings == 4


# ---------------------------------------------------------------- plan_recipes
def test_ten_dishes_take_three_calls_and_keep_their_order(spike):
    ds = dishes(10)
    fake = FakeBedrock([answer_all])
    client = fake.client()
    result = plan_recipes(client, spike, ds)
    assert result.calls == 3 and len(fake.prompts["generate"]) == 3
    assert [r.dish_name for r in result.recipes] == [d.dish_name for d in ds]
    assert result.missing == [] and result.notices == [] and (result.initially_unsafe, result.fix_calls) == (0, 0)
    assert {(r.agent, r.kind) for r in client.usage.records} == {("recipe", "fast")} and len(client.usage.records) == 3


def test_recipe_amounts_are_exactly_the_ingredient_agents_amounts(spike):
    """FR-REC-03: a recipe and the shopping list must agree, so the amounts are copied, never rewritten."""
    ds = dishes(6)
    result = plan_recipes(FakeBedrock([answer_all]).client(), spike, ds)
    for recipe, source in zip(result.recipes, ds):
        assert recipe.ingredients == source.ingredients
        assert recipe.servings == len(spike.members) == 4


def test_the_same_result_with_one_worker_or_three(spike):
    ds = dishes(9)
    one = plan_recipes(FakeBedrock([answer_all]).client(), spike, ds, max_workers=1)
    three = plan_recipes(FakeBedrock([answer_all]).client(), spike, ds, max_workers=3)
    assert [r.model_dump() for r in one.recipes] == [r.model_dump() for r in three.recipes]


def test_a_missing_recipe_triggers_a_retry_that_names_it(spike):
    calls = []

    def reply(prompt):
        calls.append(prompt)
        names = requested_names(prompt)
        return {"recipes": [draft(n) for n in names[:-1]]} if len(calls) == 1 else answer_all(prompt)

    result = plan_recipes(FakeBedrock([reply]).client(), spike, dishes(3), max_workers=1)
    assert len(result.recipes) == 3 and len(calls) == 2 and "Missing recipes for: Dish 3" in calls[1]


# ---------------------------------------------------------------- safety
def test_an_unsafe_step_is_fixed_with_one_extra_call(spike):
    def generate(prompt):
        return {"recipes": [draft(n, ("Cook the rice.", "Garnish with roasted cashews.") if n == "Dish 2" else
                                 ("Cook the rice.",)) for n in requested_names(prompt)]}

    fix = FakeBedrock([generate], [lambda p: {"recipes": [draft("Dish 2", ("Cook the rice.", "Add curry leaves."), servings=7)]}])
    client = fix.client()
    result = plan_recipes(client, spike, dishes(3))
    assert (result.initially_unsafe, result.fix_calls, result.missing) == (1, 1, [])
    assert "Garnish with roasted cashews" in fix.prompts["fix"][0] and "Mother is allergic to nuts" in fix.prompts["fix"][0]
    assert fix.systems["fix"][0] == fix_system_prompt()
    fixed = next(r for r in result.recipes if r.dish_name == "Dish 2")
    assert "curry leaves" in fixed.steps[1] and fixed.servings == 4 and fixed.ingredients == dishes(3)[1].ingredients
    assert {r.agent for r in client.usage.records} == {"recipe", "recipe_fix"}
    assert all(default_validator().check_recipe(r, spike).safe for r in result.recipes)


def test_an_unfixable_recipe_is_dropped_with_a_notice(spike):
    bad = draft("Dish 2", ("Stir in the cashews.",))

    def generate(prompt):
        return {"recipes": [bad if n == "Dish 2" else draft(n) for n in requested_names(prompt)]}

    result = plan_recipes(FakeBedrock([generate], [{"recipes": [bad]}]).client(), spike, dishes(3))
    assert result.dropped == ["Dish 2"] and result.fix_calls == 2 and result.missing == ["Dish 2"]
    assert [r.dish_name for r in result.recipes] == ["Dish 1", "Dish 3"]
    assert len(result.notices) == 1 and "Dish 2" in result.notices[0]


def test_a_failing_fix_call_still_ends_safely(spike):
    bad = draft("Dish 1", ("Add peanuts.",))
    fake = FakeBedrock([lambda p: {"recipes": [bad] + [draft(n) for n in requested_names(p)[1:]]}], [RuntimeError("down")])
    result = plan_recipes(fake.client(), spike, dishes(2))
    assert result.dropped == ["Dish 1"] and len(result.recipes) == 1


# ---------------------------------------------------------------- one failed group does not stop the rest
def test_a_failed_group_is_reported_and_the_other_groups_continue(spike):
    def generate(prompt):
        if "- Dish 1:" in prompt:
            raise RuntimeError("model down")
        return answer_all(prompt)

    result = plan_recipes(FakeBedrock([generate]).client(), spike, dishes(10))
    assert result.failed == ["Dish 1", "Dish 2", "Dish 3", "Dish 4"]
    assert [r.dish_name for r in result.recipes] == [f"Dish {i}" for i in range(5, 11)]
    assert result.missing == result.failed and "Dish 1" in result.notices[0]
    assert any(e.kind == "group_failed" for e in result.log)


def test_every_recipe_returned_is_safe(spike):
    result = plan_recipes(FakeBedrock([answer_all]).client(), spike, dishes(8))
    assert all(default_validator().check_recipe(r, spike).safe for r in result.recipes)


# ---------------------------------------------------------------- known unsafe wording in steps
def test_build_fix_request_lists_the_steps_and_problems(spike):
    recipe = assemble(RecipeBatchDraft.model_validate({"recipes": [draft("Dish 1", ("Cook.", "Add cashews."))]}).recipes[0],
                      dishes(1)[0], 4)
    text = build_fix_request(spike, [FixRequest(recipe, ["Step 2 has cashews."], 1)], default_validator())
    assert "Dish 1. Steps: 1. Cook. 2. Add cashews. Problems: Step 2 has cashews." in text and "$" not in text


@pytest.mark.parametrize("case", CASES["must_flag"], ids=[c["id"] for c in CASES["must_flag"]])
def test_no_unsafe_recipe_survives(profiles, case):
    profile = profiles[case["family"]]
    step = "Add " + ", ".join(case["ingredients"]) + "."
    validator = default_validator()
    if validator.check_text(step, profile, "t", ingredient=False).safe:
        pytest.skip("this case is not caught in free text (for example an unknown ingredient)")
    bad = draft("Dish 1", ("Cook.", step))
    fake = FakeBedrock([{"recipes": [bad]}], [{"recipes": [bad]}])
    result = plan_recipes(fake.client(), profile, dishes(1))
    assert result.recipes == [] and result.dropped == ["Dish 1"]
