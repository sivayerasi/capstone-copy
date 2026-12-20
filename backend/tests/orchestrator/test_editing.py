import json

import pytest

from project_nutrition.orchestrator import (
    EditError, EditFailed, regenerate_all, regenerate_day, regenerate_unlocked, run_pipeline, set_locks, swap_meal)
from project_nutrition.orchestrator.editing import build_replace_request, replace_system_prompt
from project_nutrition.orchestrator.run_log import MemoryRunLogWriter
from project_nutrition.validators import default_validator
from tests.fakes import (
    PipelineFake, default_ingredient, default_planner, default_recipe, default_replace, raises, targets_in)


@pytest.fixture
def spike(profiles):
    return profiles["south_veg_nut_allergy"]


def norm(name):
    return " ".join(name.lower().split())


def make(spike, **handlers):
    """A client and a finished plan to edit. The same fake serves the edits afterwards."""
    fake = PipelineFake(**handlers)
    client = fake.client()
    base = run_pipeline(client, spike)
    fake.calls.clear()
    return fake, client, base


def meals_by_key(result):
    return {(m.day, m.slot): m for m in result.plan.meals}


def distinct_planner(prompt):
    """28 different dishes, so each dish is used by exactly one meal."""
    out = default_planner(prompt)
    for n, meal in enumerate(out["meals"]):
        meal["name"] = f"Solo {n}"
    return out


def heavy_rice(prompt):
    out = default_ingredient(prompt)
    for dish in out["dishes"]:
        dish["ingredients"][0]["quantity"] = 4 if not dish["dish_name"].startswith("Fresh") else 0.1
    return out


def fresh_rice_half(prompt):
    out = default_ingredient(prompt)
    for dish in out["dishes"]:
        if dish["dish_name"].startswith("Fresh"):
            dish["ingredients"][0]["quantity"] = 0.5
    return out


def assert_everything_safe(result, profile):
    v = default_validator()
    assert v.unsafe_meals(result.plan, profile) == []
    assert all(v.check_dish_ingredients(d, profile).safe for d in result.ingredients)
    assert v.check_shopping_list(result.shopping_list, profile).safe
    assert all(v.check_recipe(r, profile).safe for r in result.recipes)


def assert_consistent(result):
    """Ingredients and recipes exist for exactly the dishes the plan uses."""
    used = {norm(m.name) for m in result.plan.meals}
    assert {norm(d.dish_name) for d in result.ingredients} == used
    assert {norm(r.dish_name) for r in result.recipes} <= used


# ---------------------------------------------------------------- swap one meal
def test_a_swap_changes_only_that_meal_its_recipe_and_its_shopping_items(spike):
    fake, client, base = make(spike, ingredient=fresh_rice_half)
    edited = swap_meal(client, spike, base, 2, "lunch")
    before, after = meals_by_key(base), meals_by_key(edited)
    assert after[(2, "lunch")].name == "Fresh 2-lunch" and before[(2, "lunch")].name != "Fresh 2-lunch"
    assert {k: m for k, m in after.items() if k != (2, "lunch")} == {k: m for k, m in before.items() if k != (2, "lunch")}
    assert edited.changed == [(2, "lunch")] and edited.kept_old == [] and edited.new_dishes == ["Fresh 2-lunch"]
    # amounts and recipes of the old dishes are the very same objects of data
    old_ing = {norm(d.dish_name): d for d in base.ingredients}
    assert all(old_ing[norm(d.dish_name)] == d for d in edited.ingredients if norm(d.dish_name) in old_ing)
    old_rec = {norm(r.dish_name): r for r in base.recipes}
    assert all(old_rec[norm(r.dish_name)] == r for r in edited.recipes if norm(r.dish_name) in old_rec)
    # the shopping list moved by exactly the change: 27 meals x 0.2 kg + the new dish 0.5 kg of rice
    rice = lambda r: next(i for i in r.shopping_list.items if "rice" in i.name.lower())
    assert rice(base).quantity == pytest.approx(5.6) and rice(edited).quantity == pytest.approx(5.9)
    assert_consistent(edited) and assert_everything_safe(edited, spike)


def test_a_swap_needs_only_three_model_calls_and_only_for_the_new_dish(spike):
    fake, client, base = make(spike)
    edited = swap_meal(client, spike, base, 2, "lunch")
    assert fake.count("MealPlannerOutput") == 1                                      # the replacement meal
    assert fake.count("IngredientAgentOutput") == 1 and fake.count("RecipeBatchDraft") == 1
    assert len(fake.calls) == 3 and edited.usage["totals"]["calls"] == 3             # NFR-CST-03
    ingredient_prompt = next(p for s, f, p in fake.calls if s.__name__ == "IngredientAgentOutput")
    assert "- Fresh 2-lunch:" in ingredient_prompt and ingredient_prompt.count("main ingredients:") == 1


def test_the_replacement_request_names_the_meal_the_rules_and_the_other_dishes(spike):
    fake, client, base = make(spike)
    old_name = meals_by_key(base)[(2, "lunch")].name
    swap_meal(client, spike, base, 2, "lunch")
    prompt = next(p for s, f, p in fake.calls if s.__name__ == "MealPlannerOutput")
    assert f"- Day 2 lunch: currently {old_name}. Choose a clearly different dish." in prompt
    assert "must NOT appear" in prompt and "nuts (Mother)" in prompt and "Dish A" in prompt
    assert prompt.count("- Day ") == 1 and "$" not in prompt


def test_replace_mode_extends_the_standing_rules():
    text = replace_system_prompt()
    assert "Replace mode" in text and "clearly different dish" in text and "Fix mode" not in text


def test_when_the_old_dish_is_no_longer_used_its_amounts_and_recipe_go(spike):
    fake, client, base = make(spike, planner=distinct_planner)
    old = meals_by_key(base)[(1, "lunch")].name
    edited = swap_meal(client, spike, base, 1, "lunch")
    assert old not in {d.dish_name for d in edited.ingredients} and old not in {r.dish_name for r in edited.recipes}
    assert len(edited.ingredients) == len(base.ingredients) == 28
    assert_consistent(edited)


def test_swapping_to_a_dish_already_in_the_plan_needs_no_new_amounts_or_recipe(spike):
    reuse = lambda prompt: {"meals": [{"day": d, "slot": s, "name": "Dish B", "key_ingredients": ["rice"], "est_cost_inr": 50}
                                      for d, s, _ in targets_in(prompt)]}
    fake, client, base = make(spike, plan_replace=reuse)
    edited = swap_meal(client, spike, base, 3, "dinner")
    assert meals_by_key(edited)[(3, "dinner")].name == "Dish B"
    assert (fake.count("IngredientAgentOutput"), fake.count("RecipeBatchDraft")) == (0, 0) and edited.new_dishes == []
    assert_consistent(edited)


def test_the_same_dish_again_is_sent_back_and_a_different_one_is_taken(spike):
    answers = []

    def replace(prompt):
        answers.append(prompt)
        (day, slot, old), = targets_in(prompt)
        name = old if len(answers) == 1 else "Fresh again"
        return {"meals": [{"day": day, "slot": slot, "name": name, "key_ingredients": ["rice"], "est_cost_inr": 60}]}

    fake, client, base = make(spike, plan_replace=replace)
    edited = swap_meal(client, spike, base, 2, "lunch")
    assert meals_by_key(edited)[(2, "lunch")].name == "Fresh again" and len(answers) == 2
    assert "must be a different dish" in answers[1]


def test_a_reply_for_the_wrong_slot_is_retried(spike):
    answers = []

    def replace(prompt):
        answers.append(prompt)
        slot = "dinner" if len(answers) == 1 else "lunch"
        return {"meals": [{"day": 2, "slot": slot, "name": "Fresh X", "key_ingredients": ["rice"], "est_cost_inr": 60}]}

    fake, client, base = make(spike, plan_replace=replace)
    swap_meal(client, spike, base, 2, "lunch")
    assert len(answers) == 2 and "Missing a replacement for Day 2 lunch" in answers[1]


def test_an_unsafe_replacement_is_fixed(spike):
    replace = lambda prompt: {"meals": [{"day": d, "slot": s, "name": "Peanut Rice", "key_ingredients": ["rice", "peanuts"],
                                         "est_cost_inr": 60} for d, s, _ in targets_in(prompt)]}
    fixed = lambda prompt: {"meals": [{"day": 2, "slot": "lunch", "name": "Lemon Rice", "key_ingredients": ["rice", "lemon"],
                                       "est_cost_inr": 60}]}
    fake, client, base = make(spike, plan_replace=replace, plan_fix=fixed)
    edited = swap_meal(client, spike, base, 2, "lunch")
    assert meals_by_key(edited)[(2, "lunch")].name == "Lemon Rice" and fake.count("MealPlannerOutput", fix=True) == 1
    assert_everything_safe(edited, spike)


def test_when_no_safe_replacement_exists_the_old_meal_is_kept(spike):
    bad = lambda prompt: {"meals": [{"day": d, "slot": s, "name": "Peanut Rice", "key_ingredients": ["rice", "peanuts"],
                                     "est_cost_inr": 60} for d, s, _ in targets_in(prompt)]}
    fake, client, base = make(spike, plan_replace=bad, plan_fix=bad)
    edited = swap_meal(client, spike, base, 2, "lunch")
    assert meals_by_key(edited) == meals_by_key(base) and edited.kept_old == [(2, "lunch")] and edited.changed == []
    assert any("kept" in n and "Day 2 lunch" in n for n in edited.notices)
    assert (fake.count("IngredientAgentOutput"), fake.count("RecipeBatchDraft")) == (0, 0)
    assert edited.shopping_list == base.shopping_list


def test_a_new_dish_with_unsafe_ingredients_falls_back_to_the_old_meal(spike):
    def ingredient(prompt):
        out = default_ingredient(prompt)
        for dish in out["dishes"]:
            if dish["dish_name"].startswith("Fresh"):
                dish["ingredients"].append({"name": "cashews", "quantity": 0.05, "unit": "kg"})
        return out

    same = lambda prompt: {"dishes": [{"dish_name": "Fresh 2-lunch", "ingredients": [
        {"name": "cashews", "quantity": 0.05, "unit": "kg"}]}]}
    fake, client, base = make(spike, ingredient=ingredient, ingredient_fix=same)
    edited = swap_meal(client, spike, base, 2, "lunch")
    assert meals_by_key(edited) == meals_by_key(base) and edited.kept_old == [(2, "lunch")]
    assert fake.count("RecipeBatchDraft") == 0 and any("kept" in n for n in edited.notices)
    assert_consistent(edited)


# ---------------------------------------------------------------- regenerate a day
def test_regenerating_a_day_replaces_that_day_only_in_one_planner_call(spike):
    fake, client, base = make(spike)
    edited = regenerate_day(client, spike, base, 3)
    before, after = meals_by_key(base), meals_by_key(edited)
    assert all(after[(3, s)].name == f"Fresh 3-{s}" for s in ("breakfast", "lunch", "dinner", "snack"))
    assert all(after[k] == before[k] for k in before if k[0] != 3)
    assert fake.count("MealPlannerOutput") == 1 and fake.count("IngredientAgentOutput") == 1
    assert fake.count("RecipeBatchDraft") == 1                                       # 4 new dishes fit in one group
    assert sorted(edited.changed) == sorted((3, s) for s in ("breakfast", "lunch", "dinner", "snack"))
    assert_consistent(edited) and assert_everything_safe(edited, spike)


def test_a_locked_meal_inside_the_day_is_left_alone(spike):
    fake, client, base = make(spike)
    locked = set_locks(base, [(3, "dinner")])
    edited = regenerate_day(client, spike, locked, 3)
    assert meals_by_key(edited)[(3, "dinner")] == meals_by_key(locked)[(3, "dinner")]
    assert meals_by_key(edited)[(3, "dinner")].locked is True
    prompt = next(p for s, f, p in fake.calls if s.__name__ == "MealPlannerOutput")
    assert prompt.count("- Day ") == 3 and "Day 3 dinner: currently" not in prompt


def test_a_day_with_every_meal_locked_cannot_be_regenerated(spike):
    fake, client, base = make(spike)
    locked = set_locks(base, [(3, s) for s in ("breakfast", "lunch", "dinner", "snack")])
    with pytest.raises(EditError, match="All meals of day 3 are locked"):
        regenerate_day(client, spike, locked, 3)
    assert fake.calls == []


# ---------------------------------------------------------------- lock meals, regenerate the rest
def test_locked_meals_stay_exactly_the_same_and_everything_else_changes(spike):
    fake, client, base = make(spike)
    keep = [(1, "breakfast"), (2, "lunch"), (5, "dinner")]
    locked = set_locks(base, keep)
    edited = regenerate_unlocked(client, spike, locked)
    before, after = meals_by_key(locked), meals_by_key(edited)
    for k in keep:
        assert after[k] == before[k] and after[k].locked is True                    # FR-EDT-07, AC-07
    others = [k for k in before if k not in keep]
    assert len(others) == 25 and all(after[k].name == f"Fresh {k[0]}-{k[1]}" for k in others)
    assert fake.count("MealPlannerOutput") == 1 and fake.count("IngredientAgentOutput") == 1
    assert fake.count("RecipeBatchDraft") == 7                                       # 25 dishes in groups of 4
    assert len(edited.plan.meals) == 28 and edited.plan.is_complete
    assert_consistent(edited) and assert_everything_safe(edited, spike)


def test_old_dishes_that_nothing_uses_any_more_are_removed(spike):
    fake, client, base = make(spike)
    edited = regenerate_unlocked(client, spike, set_locks(base, [(1, "breakfast")]))
    names = {d.dish_name for d in edited.ingredients}
    assert "Dish A" in names                                       # the locked meal still uses it
    assert not names & {f"Dish {c}" for c in "BCDEFGHIJKLMN"}     # none of the other old dishes is left
    assert_consistent(edited)
    assert len(names) == 1 + 27                                    # one old dish, 27 new ones


def test_nothing_to_change_when_everything_is_locked(spike):
    fake, client, base = make(spike)
    every = [(d, s) for d in range(1, 8) for s in ("breakfast", "lunch", "dinner", "snack")]
    with pytest.raises(EditError, match="Every meal is locked"):
        regenerate_unlocked(client, spike, set_locks(base, every))
    assert fake.calls == []


def test_regenerate_unlocked_also_fills_slots_that_were_left_empty(spike):
    fake, client, base = make(spike)
    gap = base.plan.model_copy(update={"meals": [m for m in base.plan.meals if (m.day, m.slot) != (4, "snack")]})
    gappy = type(base)(**{**base.__dict__, "plan": gap})
    edited = regenerate_unlocked(client, spike, set_locks(gappy, [(1, "breakfast")]))
    assert (4, "snack") in meals_by_key(edited) and len(edited.plan.meals) == 28


def test_regenerate_all_makes_a_new_plan_without_locks(spike):
    fake, client, base = make(spike)
    locked = set_locks(base, [(1, "breakfast")])
    fresh = regenerate_all(client, spike)
    assert fresh.complete and all(m.locked is False for m in fresh.plan.meals)
    assert locked.plan.meals[0].locked is True                       # the earlier plan object is unchanged


# ---------------------------------------------------------------- locks
def test_set_locks_marks_exactly_those_meals_and_calls_no_model(spike):
    fake, client, base = make(spike)
    one = set_locks(base, [(1, "breakfast"), (2, "lunch")])
    assert {k for k, m in meals_by_key(one).items() if m.locked} == {(1, "breakfast"), (2, "lunch")}
    again = set_locks(one, [(3, "dinner")])
    assert {k for k, m in meals_by_key(again).items() if m.locked} == {(3, "dinner")}   # replaces the earlier set
    assert set_locks(again, []).plan.meals == base.plan.meals
    assert fake.calls == [] and all(m.locked is False for m in base.plan.meals)         # the original is untouched


def test_locking_a_meal_that_does_not_exist_is_an_error(spike):
    fake, client, base = make(spike)
    with pytest.raises(EditError, match="Day 9 lunch"):
        set_locks(base, [(9, "lunch")])


def test_a_locked_meal_cannot_be_swapped(spike):
    fake, client, base = make(spike)
    with pytest.raises(EditError, match="locked"):
        swap_meal(client, spike, set_locks(base, [(2, "lunch")]), 2, "lunch")
    assert fake.calls == []


def test_swapping_a_meal_that_is_not_in_the_plan_is_an_error(spike):
    fake, client, base = make(spike)
    with pytest.raises(EditError, match="no meal"):
        swap_meal(client, spike, base, 9, "lunch")
    with pytest.raises(EditError, match="from 1 to 7"):
        regenerate_day(client, spike, base, 8)


# ---------------------------------------------------------------- failures leave the plan alone
def test_if_the_model_keeps_failing_the_plan_is_unchanged(spike):
    fake, client, base = make(spike, plan_replace=raises("model down"))
    snapshot = json.dumps(base.plan.model_dump(), sort_keys=True)
    with pytest.raises(EditFailed, match="could not find new meals"):
        swap_meal(client, spike, base, 2, "lunch")
    assert json.dumps(base.plan.model_dump(), sort_keys=True) == snapshot
    assert fake.count("MealPlannerOutput") == 3


def test_if_the_ingredient_step_fails_the_edit_fails(spike):
    fake, client, base = make(spike)
    fake.handlers[next(k for k in fake.handlers if k[0].__name__ == "IngredientAgentOutput" and not k[1])] = raises("down")
    with pytest.raises(EditFailed, match="ingredients"):
        swap_meal(client, spike, base, 2, "lunch")


def test_a_failed_recipe_group_keeps_the_new_meal_and_tells_the_user(spike):
    fake, client, base = make(spike)
    fake.handlers[next(k for k in fake.handlers if k[0].__name__ == "RecipeBatchDraft" and not k[1])] = raises("down")
    edited = swap_meal(client, spike, base, 2, "lunch")
    assert meals_by_key(edited)[(2, "lunch")].name == "Fresh 2-lunch" and not edited.complete
    assert any("could not write the recipes" in n for n in edited.notices)
    assert edited.stats["recipes_missing"] == ["Fresh 2-lunch"]


# ---------------------------------------------------------------- notices, chains, log
def test_the_budget_notice_is_recomputed_and_not_repeated(profiles):
    low = profiles["low_budget_family"]
    fake, client, base = make(low, ingredient=heavy_rice)
    assert base.shopping_list.budget_warning and sum("budget" in n for n in base.notices) == 1
    edited = swap_meal(client, low, base, 2, "lunch")
    assert edited.shopping_list.budget_warning and sum("budget" in n for n in edited.notices) == 1
    assert edited.shopping_list.total_inr < base.shopping_list.total_inr          # the new dish is much cheaper


def test_earlier_notices_that_still_apply_are_kept(spike):
    def ingredient(prompt):
        out = default_ingredient(prompt)
        for dish in out["dishes"]:
            if dish["dish_name"] == "Dish C":
                dish["ingredients"].append({"name": "cashews", "quantity": 0.05, "unit": "kg"})
        return out

    same = lambda p: {"dishes": [{"dish_name": "Dish C", "ingredients": [{"name": "cashews", "quantity": 0.05, "unit": "kg"}]}]}
    fake, client, base = make(spike, ingredient=ingredient, ingredient_fix=same)
    assert any("Dish C" in n for n in base.notices)
    edited = swap_meal(client, spike, base, 2, "lunch")
    assert any("Dish C" in n for n in edited.notices)


def test_edits_can_follow_each_other_and_locks_survive(spike):
    fake, client, base = make(spike)
    step1 = swap_meal(client, spike, set_locks(base, [(1, "breakfast")]), 2, "lunch")
    step2 = regenerate_day(client, spike, step1, 4)
    step3 = regenerate_unlocked(client, spike, step2)
    original = meals_by_key(base)[(1, "breakfast")]
    for result in (step1, step2, step3):
        kept = meals_by_key(result)[(1, "breakfast")]
        assert kept == original.model_copy(update={"locked": True}) and kept.locked is True
        assert_consistent(result) and assert_everything_safe(result, spike)


def test_an_edit_writes_its_own_run_log(spike):
    fake, client, base = make(spike)
    writer = MemoryRunLogWriter()
    edited = swap_meal(client, spike, base, 2, "lunch", run_log=writer, job_id="edit-1")
    calls = [i for i in writer.items if i["kind"] == "model_call"]
    assert len(calls) == 3 and {c["agent"] for c in calls} == {"meal_planner_replace", "ingredient", "recipe"}
    assert writer.items[-1]["kind"] == "summary" and writer.items[-1]["status"] == "complete"
    assert {i["job_id"] for i in writer.items} == {"edit-1"} and edited.job_id == "edit-1"
    assert json.loads(writer.items[-1]["stats"])["edit"] == "swap_meal"


def test_a_failed_edit_is_logged_too(spike):
    fake, client, base = make(spike, plan_replace=raises("model down"))
    writer = MemoryRunLogWriter()
    with pytest.raises(EditFailed):
        swap_meal(client, spike, base, 2, "lunch", run_log=writer)
    assert writer.items[-1]["status"] == "failed"


def test_a_meal_that_is_no_longer_safe_is_dropped_even_if_it_is_locked(profiles):
    """FR-EDT-06: the whole plan is checked again. Here the family's allergy list changed after the plan was made."""
    from project_nutrition.schemas import FamilyProfile
    base_profile = profiles["vegan_family"]
    fake, client, base = make(base_profile)
    stricter = FamilyProfile.model_validate({**base_profile.model_dump(), "members": [
        {**m.model_dump(), "allergies": ["gluten"] if i == 0 else []} for i, m in enumerate(base_profile.members)]})
    locked = set_locks(base, [(1, "breakfast"), (2, "lunch")])
    risky = locked.plan.meals[0].model_copy(update={"name": "Maida Paratha", "key_ingredients": ["maida"]})
    tampered = type(locked)(**{**locked.__dict__, "plan": locked.plan.model_copy(
        update={"meals": [risky, *locked.plan.meals[1:]]})})
    edited = swap_meal(client, stricter, tampered, 3, "dinner")
    assert (1, "breakfast") not in meals_by_key(edited)
    assert any("no longer safe" in n and "Day 1 breakfast" in n for n in edited.notices)
    assert default_validator().unsafe_meals(edited.plan, stricter) == []
