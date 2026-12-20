import pytest
from pydantic import ValidationError

from project_nutrition.schemas import Meal, MealPlannerOutput, Plan
from project_nutrition.schemas.plan import FULL_PLAN_MEALS, SLOTS


def meal(day=1, slot="breakfast", name="Idli", ingredients=("rice", "urad dal"), cost=60, **kw):
    return dict(day=day, slot=slot, name=name, key_ingredients=list(ingredients), est_cost_inr=cost, **kw)


def full_week():
    return [meal(d, s, f"Dish {d}-{s}") for d in range(1, 8) for s in SLOTS]


def test_a_meal_is_valid_and_unlocked_by_default():
    m = Meal.model_validate(meal())
    assert m.locked is False


@pytest.mark.parametrize("day", [0, 8, -1])
def test_day_must_be_1_to_7(day):
    with pytest.raises(ValidationError):
        Meal.model_validate(meal(day=day))


def test_slot_must_be_one_of_four():
    with pytest.raises(ValidationError):
        Meal.model_validate(meal(slot="brunch"))


@pytest.mark.parametrize("bad", [dict(name=""), dict(ingredients=()), dict(cost=-1)])
def test_bad_meals_are_rejected(bad):
    with pytest.raises(ValidationError):
        Meal.model_validate(meal(**bad))


def test_blank_ingredient_is_rejected():
    with pytest.raises(ValidationError):
        Meal.model_validate(meal(ingredients=("rice", "   ")))


def test_full_week_has_28_meals():
    plan = Plan.model_validate({"meals": full_week()})
    assert plan.is_complete and len(plan.meals) == FULL_PLAN_MEALS == 28


def test_plan_with_a_dropped_dish_is_valid_but_not_complete():
    plan = Plan.model_validate({"meals": full_week()[:-1], "notices": ["Day 7 snack left out for safety."]})
    assert not plan.is_complete
    assert plan.notices


def test_two_meals_in_the_same_slot_are_rejected():
    with pytest.raises(ValidationError):
        MealPlannerOutput.model_validate({"meals": [meal(1, "lunch", "A"), meal(1, "lunch", "B")]})


def test_more_than_28_meals_is_rejected():
    with pytest.raises(ValidationError):
        MealPlannerOutput.model_validate({"meals": full_week() + [meal(1, "breakfast", "Extra")]})


def test_total_cost_is_the_sum_of_meals():
    plan = Plan.model_validate({"meals": [meal(1, "breakfast", cost=50.5), meal(1, "lunch", "Rice", cost=100)]})
    assert plan.total_est_cost_inr == 150.5


def test_extra_fields_are_rejected():
    with pytest.raises(ValidationError):
        Meal.model_validate(meal(calories=500))


def test_serving_note_is_optional_and_limited():
    assert Meal.model_validate(meal()).serving_note == ""
    assert Meal.model_validate(meal(serving_note="Mash and serve soft for the elderly.")).serving_note
    with pytest.raises(ValidationError):
        Meal.model_validate(meal(serving_note="x" * 201))


def test_full_week_output_needs_exactly_28_meals():
    from project_nutrition.schemas import FullWeekPlannerOutput
    assert len(FullWeekPlannerOutput.model_validate({"meals": full_week()}).meals) == 28
    with pytest.raises(ValidationError):
        FullWeekPlannerOutput.model_validate({"meals": full_week()[:27]})
    with pytest.raises(ValidationError):
        FullWeekPlannerOutput.model_validate({"meals": full_week() + [meal(1, "breakfast", "Extra")]})
