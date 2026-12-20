"""Live test. Runs the whole Meal Planner step (generate, check, fix, drop) with Sonnet on Bedrock.
Costs about 10 to 20 cents. Needs an AWS login.

Run:  NUTRITION_LIVE=1 AWS_PROFILE=<your-sso-profile> .venv/bin/python -m pytest tests/agents/test_plan_week_live.py
Skipped otherwise.

The key promise: whatever the model gets wrong, the final plan holds NO unsafe meal.
"""
import os

import pytest

from project_nutrition.agents import plan_week
from project_nutrition.schemas.plan import SLOTS
from project_nutrition.services import BedrockClient, BedrockSettings
from project_nutrition.validators import default_validator

pytestmark = pytest.mark.skipif(os.environ.get("NUTRITION_LIVE") != "1", reason="set NUTRITION_LIVE=1 to call AWS")


@pytest.fixture(scope="module")
def client():
    settings = BedrockSettings(
        region="us-east-1",
        planner_model_id=os.environ.get("BEDROCK_MODEL_PLANNER", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"),
        fast_model_id=os.environ.get("BEDROCK_MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        profile=os.environ.get("AWS_PROFILE"))
    return BedrockClient(settings)


@pytest.fixture(scope="module", params=["south_veg_nut_allergy", "vegan_family"])
def result_and_profile(request, client, profiles):
    profile = profiles[request.param]
    return plan_week(client, profile), profile


def test_the_final_plan_has_no_unsafe_meal(result_and_profile):
    result, profile = result_and_profile
    assert default_validator().unsafe_meals(result.plan, profile) == []


def test_the_plan_is_nearly_or_fully_complete(result_and_profile):
    result, _ = result_and_profile
    assert len(result.plan.meals) >= 26                      # at most 2 meals may be left out
    assert len(result.plan.meals) + result.dropped == 28
    assert {(m.day, m.slot) for m in result.plan.meals} <= {(d, s) for d in range(1, 8) for s in SLOTS}


def test_every_dropped_meal_has_a_notice(result_and_profile):
    result, _ = result_and_profile
    left_out = [n for n in result.plan.notices if "left out" in n]
    assert len(left_out) == result.dropped


def test_fix_calls_are_few(result_and_profile):
    result, _ = result_and_profile
    assert result.fix_calls <= 2
