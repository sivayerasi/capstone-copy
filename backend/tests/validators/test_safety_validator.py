import json

import pytest

from project_nutrition.schemas import (
    DishIngredients, FamilyProfile, Meal, MealPlannerOutput, Recipe, ShoppingList)
from project_nutrition.validators import SafetyValidator


@pytest.fixture(scope="module")
def validator():
    return SafetyValidator.from_files()


def family(allergies=(), diet="vegetarian", labels=("Mother", "Father")):
    members = [dict(label=labels[0], age=38, gender="female", allergies=list(allergies)),
               dict(label=labels[1], age=42, gender="male", allergies=[])]
    return FamilyProfile.model_validate(dict(members=members, diet=diet, region="south_indian", weekly_budget_inr=4000))


def meal(name, ingredients, day=1, slot="lunch"):
    return Meal(day=day, slot=slot, name=name, key_ingredients=list(ingredients), est_cost_inr=80)


def test_the_spike_peanut_dish_is_caught(validator, families):
    """Regression: in the spike, the planner put peanuts in this dish for a nut-allergic family."""
    data = {k: v for k, v in families["south_veg_nut_allergy"].items() if k != "description"}
    profile = FamilyProfile.model_validate(data)
    dish = meal("Tamarind Rice with Brinjal Curry and Curd", ["rice", "tamarind", "brinjal", "yogurt", "peanuts"], day=4)
    result = validator.check_meal(dish, profile)
    assert not result.safe
    issue = result.blocking_issues[0]
    assert (issue.kind, issue.allergen, issue.people) == ("allergen", "nuts", ("Mother",))
    assert "Day 4 lunch" in issue.reason and "Mother is allergic to nuts" in issue.reason


def test_a_nut_free_south_indian_dish_passes(validator):
    dish = meal("Lemon Rice", ["rice", "lemon", "curry leaves", "mustard seeds", "urad dal", "green chilli", "turmeric", "oil"])
    assert validator.check_meal(dish, family(["nuts"])).safe


@pytest.mark.parametrize("allergen,ingredient", [
    ("nuts", "cashew nuts"), ("nuts", "groundnut oil"), ("nuts", "peanut chikki"),
    ("dairy", "ghee"), ("dairy", "paneer"), ("dairy", "curd"), ("dairy", "milk powder"),
    ("gluten", "maida"), ("gluten", "rava"), ("gluten", "whole wheat flour"), ("gluten", "vermicelli"),
    ("soy", "tofu"), ("soy", "soya chunks"), ("soy", "soybean oil"),
    ("egg", "egg"), ("egg", "mayonnaise"),
    ("seafood", "prawns"), ("seafood", "fish sauce"),
    ("sesame", "sesame oil"), ("sesame", "til"), ("sesame", "tahini"),
])
def test_declared_allergens_are_blocked(validator, allergen, ingredient):
    diet = "non_vegetarian"  # keep the diet rule out of this test
    result = validator.check_text(ingredient, family([allergen], diet=diet), "test", ingredient=True)
    assert not result.safe
    assert any(i.allergen == allergen for i in result.blocking_issues)


@pytest.mark.parametrize("ingredient", ["2 cups ghee", "Ghee", "GHEE", "melted ghee, as needed"])
def test_matching_ignores_case_amounts_and_extra_words(validator, ingredient):
    assert not validator.check_text(ingredient, family(["dairy"]), "t", ingredient=True).safe


@pytest.mark.parametrize("ingredient,allergen", [
    ("brinjal (eggplant)", "egg"), ("coconut milk", "dairy"), ("nutmeg", "nuts"), ("fish masala", "seafood"),
    ("makki atta", "gluten"), ("rice rava", "gluten"), ("water chestnut flour", "nuts"), ("fox nuts", "nuts"),
])
def test_look_alike_ingredients_are_not_blocked(validator, ingredient, allergen):
    assert validator.check_text(ingredient, family([allergen]), "t", ingredient=True).safe


def test_an_unrecognised_ingredient_is_unsafe_for_an_allergic_family(validator):
    result = validator.check_text("zorblax root", family(["nuts"]), "Day 1 lunch", ingredient=True)
    assert not result.safe and result.blocking_issues[0].kind == "unknown"


def test_an_unrecognised_ingredient_is_fine_without_allergies(validator):
    assert validator.check_text("zorblax root", family([]), "Day 1 lunch", ingredient=True).safe


@pytest.mark.parametrize("vague", ["vegetables", "spices", "mixed vegetables", "masala"])
def test_vague_words_are_not_accepted_for_an_allergic_family(validator, vague):
    assert not validator.check_text(vague, family(["nuts"]), "t", ingredient=True).safe


def test_hing_may_contain_gluten_blocks_by_default_and_warns_when_relaxed(validator):
    blocking = validator.check_text("asafoetida", family(["gluten"]), "t", ingredient=True)
    assert not blocking.safe and blocking.blocking_issues[0].kind == "may_contain"
    relaxed = SafetyValidator.from_files(may_contain_blocks=False)
    warn = relaxed.check_text("asafoetida", family(["gluten"]), "t", ingredient=True)
    assert warn.safe and warn.issues and not warn.issues[0].blocking


def test_every_member_is_protected_and_named(validator):
    profile = FamilyProfile.model_validate(dict(
        members=[dict(label="Dad", age=40, gender="male", allergies=[]),
                 dict(label="Kid", age=7, gender="female", allergies=["dairy"]),
                 dict(label="Nani", age=70, gender="female", allergies=["dairy", "nuts"])],
        diet="vegetarian", region="north_indian", weekly_budget_inr=5000))
    result = validator.check_text("paneer", profile, "Day 2 dinner", ingredient=True)
    assert result.blocking_issues[0].people == ("Kid", "Nani")
    assert not validator.check_text("almonds", profile, "Day 2 snack", ingredient=True).safe


# ---------------------------------------------------------------- diets
@pytest.mark.parametrize("diet,ingredient,ok", [
    ("vegetarian", "rice", True), ("vegetarian", "paneer", True), ("vegetarian", "honey", True),
    ("vegetarian", "egg", False), ("vegetarian", "chicken", False), ("vegetarian", "prawns", False),
    ("vegan", "rice", True), ("vegan", "paneer", False), ("vegan", "ghee", False), ("vegan", "honey", False),
    ("vegan", "milk", False), ("vegan", "egg", False), ("vegan", "fish", False),
    ("eggetarian", "egg", True), ("eggetarian", "paneer", True), ("eggetarian", "mutton", False),
    ("non_vegetarian", "mutton", True), ("non_vegetarian", "egg", True), ("non_vegetarian", "paneer", True),
])
def test_diet_rules(validator, diet, ingredient, ok):
    assert validator.check_text(ingredient, family([], diet=diet), "t", ingredient=True).safe is ok


def test_dish_name_is_scanned_for_hidden_ingredients(validator):
    dish = meal("Chicken Biryani", ["rice", "onion"])
    result = validator.check_meal(dish, family([], diet="vegetarian"))
    assert not result.safe and result.blocking_issues[0].kind == "diet"
    dish = meal("Paneer Butter Masala", ["tomato", "onion"])
    assert not validator.check_meal(dish, family(["dairy"])).safe


def test_dish_name_unknown_words_are_not_a_problem(validator):
    dish = meal("Tamarind Rice", ["rice", "tamarind"])
    assert validator.check_meal(dish, family(["nuts"])).safe


# ---------------------------------------------------------------- other agent outputs
def test_recipe_steps_and_ingredients_are_checked(validator):
    recipe = Recipe.model_validate(dict(
        dish_name="Lemon Rice", ingredients=[dict(name="rice", quantity=0.5, unit="kg")],
        steps=["Cook the rice.", "Garnish with roasted cashews."], prep_min=5, cook_min=15, servings=4))
    result = validator.check_recipe(recipe, family(["nuts"]))
    assert not result.safe and "step 2" in result.blocking_issues[0].reason


def test_recipe_ingredient_is_checked(validator):
    recipe = Recipe.model_validate(dict(
        dish_name="Sesame Rice", ingredients=[dict(name="sesame oil", quantity=0.05, unit="litre")],
        steps=["Cook."], prep_min=5, cook_min=15, servings=4))
    assert not validator.check_recipe(recipe, family(["sesame"])).safe


def test_shopping_list_is_checked(validator):
    items = [dict(name="Rice", quantity=5, unit="kg", category="grains_pulses", price_inr=300),
             dict(name="Peanuts", quantity=0.5, unit="kg", category="others", price_inr=70)]
    result = validator.check_shopping_list(ShoppingList.model_validate(dict(items=items, total_inr=370)), family(["nuts"]))
    assert not result.safe and "Peanuts" in result.blocking_issues[0].text


def test_ingredient_agent_output_is_checked(validator):
    dish = DishIngredients.model_validate(dict(dish_name="Upma", ingredients=[
        dict(name="semolina", quantity=0.3, unit="kg"), dict(name="cashews", quantity=0.05, unit="kg")]))
    result = validator.check_dish_ingredients(dish, family(["gluten"]))
    assert not result.safe and result.blocking_issues[0].allergen == "gluten"


def test_plan_check_returns_only_the_unsafe_meals(validator):
    plan = MealPlannerOutput(meals=[
        meal("Idli", ["rice", "urad dal"], 1, "breakfast"),
        meal("Peanut Chutney Dosa", ["rice", "urad dal", "groundnut"], 1, "dinner"),
        meal("Lemon Rice", ["rice", "lemon"], 2, "lunch")])
    unsafe = validator.unsafe_meals(plan, family(["nuts"]))
    assert [(m.day, m.slot) for m, _ in unsafe] == [(1, "dinner")]
    assert set(validator.check_plan(plan, family(["nuts"]))) == {(1, "breakfast"), (1, "dinner"), (2, "lunch")}


# ---------------------------------------------------------------- checks across every item in the data files
def test_every_tagged_item_is_flagged_for_a_family_with_that_allergy(validator, price_reference, allergen_lexicon):
    missed = []
    for entry in price_reference["items"]:
        tag = allergen_lexicon["items"][entry["id"]]
        for allergen in tag["contains"]:
            result = validator.check_text(entry["name"], family([allergen], diet="non_vegetarian"), "t", ingredient=True)
            if result.safe:
                missed.append((entry["name"], allergen))
    assert missed == []


def test_every_item_name_and_alias_is_recognised(validator, price_reference):
    unknown = []
    for entry in price_reference["items"]:
        for name in [entry["name"], *entry["aliases"]]:
            result = validator.check_text(name, family(["sesame"], diet="non_vegetarian"), "t", ingredient=True)
            if any(i.kind == "unknown" for i in result.issues):
                unknown.append(name)
    assert unknown == []


def test_diet_levels_of_all_items_are_enforced(validator, price_reference, allergen_lexicon):
    wrong = []
    for entry in price_reference["items"]:
        level = allergen_lexicon["items"][entry["id"]]["diet"]
        for diet, allowed in (("vegan", {"vegan"}), ("vegetarian", {"vegan", "vegetarian"}),
                              ("eggetarian", {"vegan", "vegetarian", "eggetarian"})):
            result = validator.check_text(entry["name"], family([], diet=diet), "t", ingredient=True)
            if result.safe != (level in allowed):
                wrong.append((entry["name"], diet, level))
    assert wrong == []


def test_the_real_spike_plan_only_trips_on_vague_words(validator, families):
    """The last spike run had no peanuts. Its only problems are vague words like 'vegetables'."""
    path = "spike/last_run.json"
    try:
        spike = json.load(open(path))
    except FileNotFoundError:
        pytest.skip("spike output not available")
    data = {k: v for k, v in families["south_veg_nut_allergy"].items() if k != "description"}
    plan = MealPlannerOutput.model_validate({"meals": spike["plan"]["dishes"]})
    kinds = {i.kind for _, r in validator.unsafe_meals(plan, FamilyProfile.model_validate(data)) for i in r.blocking_issues}
    assert kinds <= {"unknown"}


@pytest.mark.parametrize("text", ["curry leaves", "curry leaf", "bay leaves", "bay leaf", "mint leaf", "mint leaves",
                                  "cloves", "clove", "tomato", "tomatoes", "potato", "potatoes", "chilli", "chillies"])
def test_single_and_plural_forms_are_both_recognised(validator, text):
    result = validator.check_text(text, family(["nuts"]), "t", ingredient=True)
    assert not any(i.kind == "unknown" for i in result.issues), text


def test_serving_note_is_scanned_for_allergens(validator):
    dish = Meal(day=1, slot="snack", name="Idli", key_ingredients=["rice", "urad dal"], est_cost_inr=40,
                serving_note="Top with chopped cashews for extra taste.")
    result = validator.check_meal(dish, family(["nuts"]))
    assert not result.safe and "note" in result.blocking_issues[0].where


def test_a_clean_serving_note_is_fine(validator):
    dish = Meal(day=1, slot="snack", name="Idli", key_ingredients=["rice", "urad dal"], est_cost_inr=40,
                serving_note="Mash and serve soft for the elderly.")
    assert validator.check_meal(dish, family(["nuts"])).safe


# ---------------------------------------------------------------- gluten-free flatbreads in recipe steps
def recipe_of(name, steps, tips=()):
    return Recipe.model_validate(dict(
        dish_name=name, ingredients=[dict(name="rice flour", quantity=0.3, unit="kg")], steps=list(steps),
        prep_min=10, cook_min=20, servings=3, tips=list(tips)))


@pytest.mark.parametrize("name", ["Jowar Roti with Baingan Bharta", "Bajra Roti with Aloo Gobi", "Ragi Roti", "Makki Roti"])
def test_the_word_roti_is_fine_in_the_steps_of_a_gluten_free_roti(validator, name):
    recipe = recipe_of(name, ["Make a dough.", "Cook each roti on the tawa.", "Serve the rotis hot."],
                       ["The roti will be delicate, so handle it gently."])
    assert validator.check_recipe(recipe, family(["gluten"])).safe


def test_a_plain_roti_dish_is_still_flagged(validator):
    result = validator.check_recipe(recipe_of("Roti with Dal", ["Cook each roti."]), family(["gluten"]))
    assert not result.safe


def test_wheat_roti_is_still_caught_inside_a_millet_roti_recipe(validator):
    recipe = recipe_of("Jowar Roti", ["Cook the roti.", "Serve with a wheat roti on the side."])
    result = validator.check_recipe(recipe, family(["gluten"]))
    assert not result.safe and "step 2" in result.blocking_issues[0].where


def test_a_chapati_side_dish_is_caught_in_a_dal_recipe(validator):
    result = validator.check_recipe(recipe_of("Ragi Dosa", ["Serve with chapati."]), family(["gluten"]))
    assert not result.safe


def test_clearing_roti_does_not_hide_other_allergens(validator):
    result = validator.check_recipe(recipe_of("Jowar Roti", ["Cook the roti.", "Brush with ghee."]), family(["dairy"]))
    assert not result.safe and result.blocking_issues[0].allergen == "dairy"
