"""Live test. Makes a real plan, then edits it with the real models (Sonnet and Haiku on Bedrock).
Costs about 50 cents and takes 3 to 4 minutes. Needs an AWS login.

Run:  NUTRITION_LIVE=1 AWS_PROFILE=<your-sso-profile> .venv/bin/python -m pytest tests/orchestrator/test_editing_live.py
Skipped otherwise.

Acceptance scenarios AC-06 (swap), AC-07 (lock three, regenerate the rest) and AC-08 (regenerate a day),
and the speed target NFR-PER-02 (a swap in 30 seconds or less).
"""
import os
import time

import pytest

from project_nutrition.orchestrator import regenerate_day, regenerate_unlocked, run_pipeline, set_locks, swap_meal
from project_nutrition.services import BedrockClient, BedrockSettings
from project_nutrition.validators import default_validator

pytestmark = pytest.mark.skipif(os.environ.get("NUTRITION_LIVE") != "1", reason="set NUTRITION_LIVE=1 to call AWS")

SLOTS = ("breakfast", "lunch", "dinner", "snack")
KEEP = [(1, "breakfast"), (3, "lunch"), (6, "dinner")]


def by_key(result):
    return {(m.day, m.slot): m for m in result.plan.meals}


@pytest.fixture(scope="module")
def story(profiles):
    settings = BedrockSettings(
        region="us-east-1",
        planner_model_id=os.environ.get("BEDROCK_MODEL_PLANNER", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"),
        fast_model_id=os.environ.get("BEDROCK_MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        profile=os.environ.get("AWS_PROFILE"))
    client = BedrockClient(settings)
    profile = profiles["south_veg_nut_allergy"]
    base = run_pipeline(client, profile)
    started = time.time()
    swapped = swap_meal(client, profile, base, 2, "lunch")
    swap_seconds = time.time() - started
    day = regenerate_day(client, profile, swapped, 4)
    locked = set_locks(day, KEEP)
    rest = regenerate_unlocked(client, profile, locked)
    return dict(profile=profile, base=base, swapped=swapped, swap_seconds=swap_seconds, day=day, locked=locked, rest=rest)


def test_a_swap_takes_30_seconds_or_less(story):
    assert story["swap_seconds"] <= 30, f"{story['swap_seconds']:.0f} seconds"


def test_a_swap_changes_only_that_meal(story):
    before, after = by_key(story["base"]), by_key(story["swapped"])
    assert after[(2, "lunch")].name != before[(2, "lunch")].name
    assert all(after[k] == before[k] for k in before if k != (2, "lunch"))                   # AC-06
    assert story["swapped"].usage["totals"]["calls"] <= 5                                    # not a whole new plan


def test_regenerating_a_day_changes_only_that_day(story):
    before, after = by_key(story["swapped"]), by_key(story["day"])
    assert all(after[k] == before[k] for k in before if k[0] != 4)                            # AC-08
    assert any(after[(4, s)].name != before[(4, s)].name for s in SLOTS)


def test_locked_meals_stay_the_same_and_the_rest_change(story):
    locked, after = by_key(story["locked"]), by_key(story["rest"])
    assert all(after[k] == locked[k] for k in KEEP)                                           # AC-07
    changed = sum(after[k].name != locked[k].name for k in locked if k not in KEEP)
    assert changed >= 22                                                                      # nearly all of the other 25


def test_every_result_is_safe_and_consistent(story):
    v, profile = default_validator(), story["profile"]
    for key in ("swapped", "day", "rest"):
        r = story[key]
        assert v.unsafe_meals(r.plan, profile) == []
        assert all(v.check_dish_ingredients(d, profile).safe for d in r.ingredients)
        assert v.check_shopping_list(r.shopping_list, profile).safe
        assert all(v.check_recipe(x, profile).safe for x in r.recipes)
        used = {" ".join(m.name.lower().split()) for m in r.plan.meals}
        assert {" ".join(d.dish_name.lower().split()) for d in r.ingredients} == used


def test_recipe_amounts_still_equal_the_ingredient_amounts(story):
    r = story["rest"]
    amounts = {" ".join(d.dish_name.lower().split()): d.ingredients for d in r.ingredients}
    assert all(x.ingredients == amounts[" ".join(x.dish_name.lower().split())] for x in r.recipes)
