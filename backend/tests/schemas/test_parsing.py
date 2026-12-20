import json

import pytest

from project_nutrition.schemas import AgentOutputError, MealPlannerOutput, RecipeBatchOutput, parse_agent_output

GOOD = {"meals": [{"day": 1, "slot": "lunch", "name": "Lemon Rice", "key_ingredients": ["rice", "lemon"], "est_cost_inr": 80}]}


def test_parses_a_json_string():
    assert parse_agent_output(MealPlannerOutput, json.dumps(GOOD)).meals[0].name == "Lemon Rice"


def test_parses_a_dict():
    assert len(parse_agent_output(MealPlannerOutput, GOOD).meals) == 1


def test_parses_json_inside_a_code_fence():
    raw = "```json\n" + json.dumps(GOOD) + "\n```"
    assert parse_agent_output(MealPlannerOutput, raw).meals[0].day == 1


def test_invalid_json_raises_a_clear_error():
    with pytest.raises(AgentOutputError, match="not valid JSON"):
        parse_agent_output(MealPlannerOutput, '{"meals": [')


def test_prose_instead_of_json_raises():
    with pytest.raises(AgentOutputError, match="not valid JSON"):
        parse_agent_output(MealPlannerOutput, "Here is your meal plan: Idli, Dosa")


def test_wrong_shape_lists_the_problems():
    bad = {"meals": [{"day": 9, "slot": "lunch", "name": "", "key_ingredients": [], "est_cost_inr": -1}]}
    with pytest.raises(AgentOutputError) as exc:
        parse_agent_output(MealPlannerOutput, bad)
    assert "MealPlannerOutput" in str(exc.value)
    assert len(exc.value.problems) >= 3


def test_wrong_model_for_the_output_fails():
    with pytest.raises(AgentOutputError):
        parse_agent_output(RecipeBatchOutput, GOOD)


def test_bytes_are_accepted():
    assert parse_agent_output(MealPlannerOutput, json.dumps(GOOD).encode()).meals
