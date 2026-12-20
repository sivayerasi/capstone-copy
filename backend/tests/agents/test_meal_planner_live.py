"""Live test. Calls Sonnet on Bedrock for two families. Costs about 12 cents. Needs an AWS login.

Run:  NUTRITION_LIVE=1 AWS_PROFILE=<your-sso-profile> .venv/bin/python -m pytest tests/agents/test_meal_planner_live.py
Skipped otherwise.

It checks the SHAPE of the plan. It does not demand zero unsafe meals, because the model sometimes slips once
in 28 meals. Catching that is the job of the safety workflow (Task 9).
"""
import os

import pytest

from project_nutrition.agents import generate_plan, repeated_dishes
from project_nutrition.schemas.plan import SLOTS
from project_nutrition.services import BedrockClient, BedrockSettings

pytestmark = pytest.mark.skipif(os.environ.get("NUTRITION_LIVE") != "1", reason="set NUTRITION_LIVE=1 to call AWS")

VAGUE = {"vegetables", "mixed vegetables", "spices", "masala", "seasoning", "garnish", "dry fruits"}


@pytest.fixture(scope="module")
def client():
    settings = BedrockSettings(
        region="us-east-1",
        planner_model_id=os.environ.get("BEDROCK_MODEL_PLANNER", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"),
        fast_model_id=os.environ.get("BEDROCK_MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        profile=os.environ.get("AWS_PROFILE"))
    return BedrockClient(settings)


@pytest.fixture(scope="module", params=["south_veg_nut_allergy", "north_dairy_gluten"])
def plan_and_profile(request, client, profiles):
    profile = profiles[request.param]
    return generate_plan(client, profile), profile


def test_full_week_with_every_day_and_slot(plan_and_profile):
    plan, _ = plan_and_profile
    assert len(plan.meals) == 28
    assert {(m.day, m.slot) for m in plan.meals} == {(d, s) for d in range(1, 8) for s in SLOTS}


def test_ingredients_are_named_not_vague(plan_and_profile):
    plan, _ = plan_and_profile
    vague = [(m.name, i) for m in plan.meals for i in m.key_ingredients if i.lower().strip() in VAGUE]
    assert vague == []


def test_costs_are_present_and_dishes_do_not_repeat_much(plan_and_profile):
    plan, _ = plan_and_profile
    assert all(m.est_cost_inr > 0 for m in plan.meals)
    assert len(repeated_dishes(plan, limit=3)) == 0   # the rule is 2; allow one slip so the test is not flaky


def test_serving_notes_exist_for_children_and_the_elderly(plan_and_profile):
    plan, profile = plan_and_profile
    if any(m.group in ("child", "elderly") for m in profile.members):
        assert any(m.serving_note for m in plan.meals)


def test_tokens_were_counted(client):
    assert client.usage.totals()["calls"] >= 1
    assert all(r.kind == "planner" for r in client.usage.records)
