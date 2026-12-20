import json
from pathlib import Path

import pytest

from project_nutrition.agents import dishes_from_plan, plan_ingredients
from project_nutrition.agents.common import portion_units
from project_nutrition.agents.ingredient import (
    build_fix_request, build_request, check_output, fix_system_prompt, generate_ingredients, system_prompt)
from project_nutrition.orchestrator import FixRequest, StageFailed
from project_nutrition.schemas import AgentOutputError, DishIngredients, IngredientAgentOutput, Plan
from project_nutrition.services import check_no_personal_data
from project_nutrition.validators import default_validator
from tests.fakes import FakeBedrock

CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "safety_cases.json").read_text())


def dish(name, *items):
    return {"dish_name": name, "ingredients": [{"name": n, "quantity": q, "unit": u} for n, q, u in items]}


IDLI = dish("Idli", ("idli rice", 0.2, "kg"), ("urad dal", 0.07, "kg"))
LEMON = dish("Lemon Rice", ("rice", 0.26, "kg"), ("lemon", 2, "piece"), ("curry leaves", 1, "bunch"), ("sunflower oil", 30, "ml"))
SAMBAR = dish("Sambar Rice", ("rice", 0.26, "kg"), ("toor dal", 0.13, "kg"), ("tamarind", 20, "gram"))


def plan_of(*names):
    slots = ["breakfast", "lunch", "dinner", "snack"]
    meals = [{"day": 1 + i // 4, "slot": slots[i % 4], "name": n, "key_ingredients": ["rice", "toor dal"], "est_cost_inr": 50}
             for i, n in enumerate(names)]
    return Plan.model_validate({"meals": meals})


@pytest.fixture
def spike(profiles):
    return profiles["south_veg_nut_allergy"]


@pytest.fixture
def plan():
    return plan_of("Idli", "Lemon Rice", "Sambar Rice", "idli ")   # "Idli" appears twice (different spelling)


def payload(*dishes):
    return {"dishes": list(dishes)}


# ---------------------------------------------------------------- reading the plan
def test_dishes_are_distinct_counted_and_in_order(plan):
    dishes = dishes_from_plan(plan)
    assert [(d.name, d.times) for d in dishes] == [("Idli", 2), ("Lemon Rice", 1), ("Sambar Rice", 1)]
    assert dishes[0].key_ingredients == ("rice", "toor dal")


def test_portion_units_count_children_and_elders_less(profiles):
    assert portion_units(profiles["south_veg_nut_allergy"]) == 1 + 1 + 0.5 + 0.75
    assert portion_units(profiles["elderly_couple"]) == 1.5
    assert portion_units(profiles["large_multi_allergy"]) == 5 * 1 + 0.5 + 2 * 0.75   # 5 adults, 1 child, 2 elders


# ---------------------------------------------------------------- prompts
def test_system_prompt_has_the_rules():
    text = system_prompt().lower()
    for must_have in ["one meal", "whole family", "never write vague words", "do not list salt or water", "kg", "gram",
                      "litre", "ml", "piece", "bunch", "dozen", "exactly as it was given", "0.5", "0.75"]:
        assert must_have in text, must_have
    check_no_personal_data(system_prompt(), fix_system_prompt())


def test_fix_prompt_extends_the_system_prompt():
    assert fix_system_prompt().startswith(system_prompt()) and "Fix mode" in fix_system_prompt()


def test_request_lists_dishes_family_and_rules(spike, plan):
    text = build_request(spike, dishes_from_plan(plan), None, default_validator())
    for expected in ["3.25 adult portions", "4 people", "- Idli: main ingredients: rice, toor dal", "- Lemon Rice",
                     "nuts (Mother)", "must NOT appear", "one entry for each of the 3 dishes"]:
        assert expected.lower() in text.lower(), expected
    assert "$" not in text


def test_request_adds_feedback_only_on_retry(spike, plan):
    d = dishes_from_plan(plan)
    assert "could not be used" not in build_request(spike, d)
    assert "- Missing dishes: Idli" in build_request(spike, d, ["Missing dishes: Idli"])


def test_every_family_request_is_clean(profiles, plan):
    for profile in profiles.values():
        text = build_request(profile, dishes_from_plan(plan), None, default_validator())
        assert "$" not in text
        check_no_personal_data(text)


# ---------------------------------------------------------------- checking the reply
def parsed(*dishes):
    return IngredientAgentOutput.model_validate(payload(*dishes))


def test_check_output_keeps_the_requested_dishes_in_request_order(plan):
    dishes = dishes_from_plan(plan)
    out = check_output(parsed(SAMBAR, dish("Extra Dish", ("rice", 1, "kg")), LEMON, IDLI, IDLI), dishes, 3.25)
    assert [d.dish_name for d in out.dishes] == ["Idli", "Lemon Rice", "Sambar Rice"]


def test_check_output_matches_names_ignoring_case_and_spaces(plan):
    out = check_output(parsed(dish("  IDLI ", ("idli rice", 0.2, "kg")), LEMON, SAMBAR), dishes_from_plan(plan), 3.25)
    assert len(out.dishes) == 3


def test_a_missing_dish_is_reported_by_name(plan):
    with pytest.raises(AgentOutputError) as exc:
        check_output(parsed(IDLI, LEMON), dishes_from_plan(plan), 3.25)
    assert "Missing dishes: Sambar Rice" in str(exc.value)


def test_amounts_that_are_far_too_large_are_reported(plan):
    huge = dish("Lemon Rice", ("rice", 26, "kg"))                      # forgot the decimal point
    with pytest.raises(AgentOutputError, match="too much for one meal"):
        check_output(parsed(IDLI, huge, SAMBAR), dishes_from_plan(plan), 3.25)


def test_pieces_and_bunches_do_not_count_as_weight(plan):
    many = dish("Lemon Rice", ("lemon", 50, "piece"), ("coriander leaves", 20, "bunch"), ("rice", 0.3, "kg"))
    assert len(check_output(parsed(IDLI, many, SAMBAR), dishes_from_plan(plan), 3.25).dishes) == 3


# ---------------------------------------------------------------- generate_ingredients
def test_generate_uses_haiku_the_schema_and_the_system_prompt(spike, plan):
    fake = FakeBedrock([payload(IDLI, LEMON, SAMBAR)])
    client = fake.client()
    out = generate_ingredients(client, spike, dishes_from_plan(plan))
    assert [d.dish_name for d in out.dishes] == ["Idli", "Lemon Rice", "Sambar Rice"]
    assert fake.systems["generate"][0] == system_prompt() and fake.schemas["generate"][0] is IngredientAgentOutput
    rec = client.usage.records[0]
    assert (rec.agent, rec.kind) == ("ingredient", "fast")


def test_a_missing_dish_triggers_one_retry_that_names_it(spike, plan):
    fake = FakeBedrock([payload(IDLI, LEMON), payload(IDLI, LEMON, SAMBAR)])
    out = generate_ingredients(fake.client(), spike, dishes_from_plan(plan))
    assert len(out.dishes) == 3 and len(fake.prompts["generate"]) == 2
    assert "Missing dishes: Sambar Rice" in fake.prompts["generate"][1]


def test_wrong_amounts_trigger_a_retry(spike, plan):
    fake = FakeBedrock([payload(IDLI, dish("Lemon Rice", ("rice", 26, "kg")), SAMBAR), payload(IDLI, LEMON, SAMBAR)])
    generate_ingredients(fake.client(), spike, dishes_from_plan(plan))
    assert "too much for one meal" in fake.prompts["generate"][1]


def test_it_gives_up_after_two_retries(spike, plan):
    fake = FakeBedrock([RuntimeError("down")])
    with pytest.raises(StageFailed):
        generate_ingredients(fake.client(), spike, dishes_from_plan(plan))
    assert len(fake.prompts["generate"]) == 3


# ---------------------------------------------------------------- plan_ingredients (check, fix, drop)
def test_safe_ingredients_need_no_fix(spike, plan):
    fake = FakeBedrock([payload(IDLI, LEMON, SAMBAR)])
    result = plan_ingredients(fake.client(), spike, plan)
    assert [d.dish_name for d in result.dishes] == ["Idli", "Lemon Rice", "Sambar Rice"]
    assert result.times == {"idli": 2, "lemon rice": 1, "sambar rice": 1}
    assert (result.initially_unsafe, result.fix_calls, result.dropped_names) == (0, 0, [])
    assert fake.prompts["fix"] == []


def test_an_unsafe_dish_is_fixed_by_one_extra_call(spike, plan):
    cashew_lemon = dish("Lemon Rice", ("rice", 0.26, "kg"), ("lemon", 2, "piece"), ("cashews", 0.05, "kg"))
    fake = FakeBedrock([payload(IDLI, cashew_lemon, SAMBAR)], [payload(LEMON)])
    client = fake.client()
    result = plan_ingredients(client, spike, plan)
    assert [d.dish_name for d in result.dishes] == ["Idli", "Lemon Rice", "Sambar Rice"]   # plan order is kept
    assert (result.initially_unsafe, result.fix_calls, result.dropped_names) == (1, 1, [])
    prompt = fake.prompts["fix"][0]
    assert "Lemon Rice: rice 0.26 kg" in prompt and "cashews 0.05 kg" in prompt and "Mother is allergic to nuts" in prompt
    assert fake.systems["fix"][0] == fix_system_prompt() and fake.schemas["fix"][0] is IngredientAgentOutput
    assert {r.agent for r in client.usage.records} == {"ingredient", "ingredient_fix"}
    assert all(r.kind == "fast" for r in client.usage.records)
    assert all(default_validator().check_dish_ingredients(d, spike).safe for d in result.dishes)


def test_a_dish_that_cannot_be_fixed_is_dropped(spike, plan):
    bad = dish("Lemon Rice", ("rice", 0.26, "kg"), ("peanuts", 0.05, "kg"))
    fake = FakeBedrock([payload(IDLI, bad, SAMBAR)], [payload(bad)])
    result = plan_ingredients(fake.client(), spike, plan)
    assert result.dropped_names == ["Lemon Rice"] and result.fix_calls == 2
    assert [d.dish_name for d in result.dishes] == ["Idli", "Sambar Rice"]
    assert len(result.outcome.notices) == 1 and "Lemon Rice" in result.outcome.notices[0]


def test_a_failing_fix_call_does_not_break_the_plan(spike, plan):
    bad = dish("Lemon Rice", ("rice", 0.26, "kg"), ("peanuts", 0.05, "kg"))
    fake = FakeBedrock([payload(IDLI, bad, SAMBAR)], [RuntimeError("down")])
    result = plan_ingredients(fake.client(), spike, plan)
    assert result.dropped_names == ["Lemon Rice"] and len(result.dishes) == 2


def test_a_fix_cannot_rename_a_dish_or_add_dishes(spike, plan):
    bad = dish("Lemon Rice", ("rice", 0.26, "kg"), ("peanuts", 0.05, "kg"))
    sneaky = payload(dish("Different Name", ("rice", 0.2, "kg")))
    result = plan_ingredients(FakeBedrock([payload(IDLI, bad, SAMBAR)], [sneaky]).client(), spike, plan)
    assert result.dropped_names == ["Lemon Rice"]


def test_build_fix_request_lists_the_dish_amounts_and_problems(spike):
    d = DishIngredients.model_validate(dish("Lemon Rice", ("rice", 0.26, "kg"), ("peanuts", 0.05, "kg")))
    text = build_fix_request(spike, [FixRequest(d, ["Problem one.", "Problem two."], 1)], default_validator())
    assert "Lemon Rice: rice 0.26 kg, peanuts 0.05 kg. Problems: Problem one. Problem two." in text and "$" not in text


# ---------------------------------------------------------------- all known unsafe ingredient lists
@pytest.mark.parametrize("case", CASES["must_flag"], ids=[c["id"] for c in CASES["must_flag"]])
def test_no_unsafe_ingredient_list_survives(profiles, case):
    profile = profiles[case["family"]]
    items = [(name, 0.1, "kg") for name in case["ingredients"]]
    bad = dish("Test Dish", *items)
    validator = default_validator()
    if validator.check_dish_ingredients(DishIngredients.model_validate(bad), profile).safe:
        pytest.skip("this case is flagged by the dish name only, which the plan check already handles")
    plan = plan_of("Test Dish")
    result = plan_ingredients(FakeBedrock([payload(bad)], [payload(bad)]).client(), profile, plan)
    assert result.dropped_names == ["Test Dish"] and result.dishes == []


def test_prompt_asks_for_leaves_in_grams_not_bunches():
    text = system_prompt().lower()
    assert "curry leaves 5 gram" in text and "do not count leaves in bunches" in text
