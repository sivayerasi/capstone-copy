"""Live test. Runs the Ingredient agent with Haiku on Bedrock, on a plan written by hand (no Sonnet call).
Costs about 4 cents. Needs an AWS login.

Run:  NUTRITION_LIVE=1 AWS_PROFILE=<your-sso-profile> .venv/bin/python -m pytest tests/agents/test_ingredient_live.py
Skipped otherwise.
"""
import os

import pytest

from project_nutrition.agents import plan_ingredients
from project_nutrition.agents.common import portion_units
from project_nutrition.agents.ingredient import MAX_KG_PER_PORTION, dish_weight_kg
from project_nutrition.schemas import Plan
from project_nutrition.services import BedrockClient, BedrockSettings
from project_nutrition.validators import default_validator

pytestmark = pytest.mark.skipif(os.environ.get("NUTRITION_LIVE") != "1", reason="set NUTRITION_LIVE=1 to call AWS")

MEALS = [
    ("Idli with Coconut Chutney and Sambar", ["idli rice", "urad dal", "coconut", "toor dal", "tamarind"]),
    ("Lemon Rice with Cucumber Raita", ["rice", "lemon", "curry leaves", "cucumber", "curd"]),
    ("Sambar Rice with Carrot Poriyal", ["rice", "toor dal", "carrot", "drumstick", "sambar powder"]),
    ("Curd Rice with Mango Pickle", ["rice", "curd", "mustard seeds", "mango pickle"]),
    ("Rava Upma", ["rava", "onion", "green chilli", "mustard seeds", "curry leaves"]),
    ("Steamed Banana", ["banana"]),
]


@pytest.fixture(scope="module")
def plan():
    slots = ["breakfast", "lunch", "dinner", "snack"]
    meals = [{"day": 1 + i // 4, "slot": slots[i % 4], "name": n, "key_ingredients": k, "est_cost_inr": 60}
             for i, (n, k) in enumerate(MEALS)]
    return Plan.model_validate({"meals": meals})


@pytest.fixture(scope="module")
def run(plan, profiles):
    settings = BedrockSettings(
        region="us-east-1",
        planner_model_id=os.environ.get("BEDROCK_MODEL_PLANNER", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"),
        fast_model_id=os.environ.get("BEDROCK_MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        profile=os.environ.get("AWS_PROFILE"))
    client = BedrockClient(settings)
    profile = profiles["south_veg_nut_allergy"]
    return plan_ingredients(client, profile, plan), profile, client


def test_every_dish_gets_amounts(run, plan):
    result, _, _ = run
    returned = {d.dish_name for d in result.dishes} | set(result.dropped_names)
    assert returned == {n for n, _ in MEALS}


def test_the_final_lists_are_safe(run):
    result, profile, _ = run
    assert all(default_validator().check_dish_ingredients(d, profile).safe for d in result.dishes)


def test_amounts_are_sensible_for_the_family(run):
    result, profile, _ = run
    units = portion_units(profile)
    for dish in result.dishes:
        weight = dish_weight_kg(dish)          # pieces and bunches are not weighed, so a fruit-only dish weighs 0
        assert dish.ingredients and 0 <= weight <= MAX_KG_PER_PORTION * units, (dish.dish_name, weight)


def test_haiku_was_used_and_tokens_counted(run):
    _, _, client = run
    assert all(r.kind == "fast" for r in client.usage.records)
    assert client.usage.totals()["calls"] >= 1
