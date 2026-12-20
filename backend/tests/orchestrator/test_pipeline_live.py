"""Live test. Runs the WHOLE pipeline (Sonnet and Haiku on Bedrock) for the spike family.
Costs about 20 cents and takes 1 to 2 minutes. Needs an AWS login.

Run:  NUTRITION_LIVE=1 AWS_PROFILE=<your-sso-profile> .venv/bin/python -m pytest tests/orchestrator/test_pipeline_live.py
Skipped otherwise.

This is acceptance scenario AC-02 and AC-03 and the speed target NFR-PER-01 (2 minutes).
"""
import os
import time

import pytest

from project_nutrition.orchestrator import run_pipeline
from project_nutrition.services import BedrockClient, BedrockSettings
from project_nutrition.validators import default_validator

pytestmark = pytest.mark.skipif(os.environ.get("NUTRITION_LIVE") != "1", reason="set NUTRITION_LIVE=1 to call AWS")

NUT_WORDS = ["peanut", "groundnut", "cashew", "almond", "pistachio", "walnut", "hazelnut", "pecan"]


@pytest.fixture(scope="module")
def run(profiles):
    settings = BedrockSettings(
        region="us-east-1",
        planner_model_id=os.environ.get("BEDROCK_MODEL_PLANNER", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"),
        fast_model_id=os.environ.get("BEDROCK_MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        profile=os.environ.get("AWS_PROFILE"))
    profile = profiles["south_veg_nut_allergy"]
    events = []
    started = time.time()
    result = run_pipeline(BedrockClient(settings), profile, progress=events.append)
    return result, profile, time.time() - started, events


def test_a_full_plan_is_made_in_two_minutes_or_less(run):
    result, _, seconds, _ = run
    assert seconds <= 120, f"took {seconds:.0f} seconds"
    assert len(result.plan.meals) >= 26 and len(result.recipes) >= len(result.ingredients) - 2


def test_progress_ends_at_one_hundred_percent(run):
    *_, events = run
    assert events[-1].stage == "done" and events[-1].percent == 100
    assert [e.percent for e in events] == sorted(e.percent for e in events)


def test_nothing_in_the_plan_is_unsafe_for_the_nut_allergy(run):
    result, profile, _, _ = run
    v = default_validator()
    assert v.unsafe_meals(result.plan, profile) == []
    assert all(v.check_dish_ingredients(d, profile).safe for d in result.ingredients)
    assert v.check_shopping_list(result.shopping_list, profile).safe
    assert all(v.check_recipe(r, profile).safe for r in result.recipes)
    text = " ".join([m.name + " ".join(m.key_ingredients) for m in result.plan.meals]
                    + [i.name for i in result.shopping_list.items]
                    + [s for r in result.recipes for s in r.steps]).lower()
    assert not any(word in text for word in NUT_WORDS)               # AC-03


def test_recipe_amounts_equal_the_ingredient_amounts(run):
    result, _, _, _ = run
    amounts = {" ".join(d.dish_name.lower().split()): d.ingredients for d in result.ingredients}
    assert all(r.ingredients == amounts[" ".join(r.dish_name.lower().split())] for r in result.recipes)


def test_the_shopping_list_is_an_estimate_with_a_total(run):
    result, _, _, _ = run
    sl = result.shopping_list
    assert sl.is_estimate and sl.total_inr == pytest.approx(sum(i.price_inr for i in sl.items), abs=0.05)
    assert 500 < sl.total_inr < 6000


def test_the_run_reports_its_cost_and_calls(run):
    result, _, _, _ = run
    assert 0.05 < result.usage["cost_usd"] < 1.0
    assert result.usage["totals"]["calls"] >= 6
