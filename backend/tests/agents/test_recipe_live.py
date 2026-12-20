"""Live test. Runs the Recipe agent with Haiku on Bedrock for 5 hand-written dishes (2 calls).
Costs about 2 cents. Needs an AWS login.

Run:  NUTRITION_LIVE=1 AWS_PROFILE=<your-sso-profile> .venv/bin/python -m pytest tests/agents/test_recipe_live.py
Skipped otherwise.
"""
import os

import pytest

from project_nutrition.agents import plan_recipes
from project_nutrition.schemas import DishIngredients
from project_nutrition.services import BedrockClient, BedrockSettings
from project_nutrition.validators import default_validator

pytestmark = pytest.mark.skipif(os.environ.get("NUTRITION_LIVE") != "1", reason="set NUTRITION_LIVE=1 to call AWS")


def dish(name, *items):
    return DishIngredients.model_validate({"dish_name": name, "ingredients": [
        {"name": n, "quantity": q, "unit": u} for n, q, u in items]})


DISHES = [
    dish("Lemon Rice", ("rice", 0.26, "kg"), ("lemon", 2, "piece"), ("curry leaves", 5, "gram"), ("mustard seeds", 3, "gram"),
         ("turmeric powder", 2, "gram"), ("green chilli", 10, "gram"), ("sunflower oil", 30, "ml")),
    dish("Sambar Rice", ("rice", 0.26, "kg"), ("toor dal", 0.13, "kg"), ("tamarind", 20, "gram"), ("carrot", 0.15, "kg"),
         ("drumstick", 0.15, "kg"), ("sambar powder", 10, "gram"), ("sunflower oil", 30, "ml")),
    dish("Curd Rice", ("rice", 0.2, "kg"), ("curd", 0.3, "kg"), ("milk", 0.1, "litre"), ("mustard seeds", 3, "gram"),
         ("curry leaves", 5, "gram"), ("green chilli", 5, "gram")),
    dish("Idli", ("idli rice", 0.2, "kg"), ("urad dal", 0.07, "kg")),
    dish("Cabbage Poriyal", ("cabbage", 0.3, "kg"), ("coconut", 0.05, "kg"), ("mustard seeds", 3, "gram"),
         ("urad dal", 5, "gram"), ("curry leaves", 5, "gram"), ("sunflower oil", 20, "ml")),
]


@pytest.fixture(scope="module")
def run(profiles):
    settings = BedrockSettings(
        region="us-east-1",
        planner_model_id=os.environ.get("BEDROCK_MODEL_PLANNER", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"),
        fast_model_id=os.environ.get("BEDROCK_MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        profile=os.environ.get("AWS_PROFILE"))
    client = BedrockClient(settings)
    profile = profiles["south_veg_nut_allergy"]
    return plan_recipes(client, profile, DISHES), profile, client


def test_every_dish_gets_a_recipe(run):
    result, _, _ = run
    assert {r.dish_name for r in result.recipes} | set(result.missing) == {d.dish_name for d in DISHES}
    assert result.failed == []


def test_amounts_are_copied_exactly_from_the_ingredient_list(run):
    result, _, _ = run
    sources = {d.dish_name: d.ingredients for d in DISHES}
    assert all(r.ingredients == sources[r.dish_name] for r in result.recipes)


def test_recipes_are_complete_and_for_the_whole_family(run):
    result, profile, _ = run
    for r in result.recipes:
        assert 3 <= len(r.steps) <= 12 and r.cook_min >= 0 and r.prep_min >= 0
        assert r.servings == len(profile.members)


def test_every_recipe_is_safe(run):
    result, profile, _ = run
    assert all(default_validator().check_recipe(r, profile).safe for r in result.recipes)


def test_two_calls_for_five_dishes_with_haiku(run):
    result, _, client = run
    assert result.calls == 2
    assert all(r.kind == "fast" for r in client.usage.records)
