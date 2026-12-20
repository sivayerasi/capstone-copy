import pytest
from pydantic import ValidationError

from project_nutrition.schemas import (
    DishIngredient, IngredientAgentOutput, Recipe, RecipeBatchOutput, ShoppingItem, ShoppingList)
from project_nutrition.schemas.shopping_list import CATEGORIES, ESTIMATE_LABEL, UNITS


def ing(name="rice", quantity=0.5, unit="kg"):
    return dict(name=name, quantity=quantity, unit=unit)


def recipe(name="Lemon Rice", **kw):
    base = dict(dish_name=name, ingredients=[ing()], steps=["Cook rice.", "Add lemon."], prep_min=10,
                cook_min=20, servings=4)
    base.update(kw)
    return base


def test_units_and_categories_match_the_data_files(price_reference):
    assert set(price_reference["meta"]["units"]) <= set(UNITS)
    assert set(price_reference["meta"]["categories"]) == set(CATEGORIES)


@pytest.mark.parametrize("bad", [ing(quantity=0), ing(quantity=-1), ing(unit="cup"), ing(name="")])
def test_bad_ingredients_are_rejected(bad):
    with pytest.raises(ValidationError):
        DishIngredient.model_validate(bad)


def test_ingredient_agent_output_is_valid():
    out = IngredientAgentOutput.model_validate({"dishes": [{"dish_name": "Idli", "ingredients": [ing("urad dal", 0.2)]}]})
    assert out.dishes[0].ingredients[0].unit == "kg"


def test_dish_without_ingredients_is_rejected():
    with pytest.raises(ValidationError):
        IngredientAgentOutput.model_validate({"dishes": [{"dish_name": "Idli", "ingredients": []}]})


def test_shopping_list_is_always_an_estimate():
    item = ShoppingItem.model_validate(dict(name="Rice", quantity=5, unit="kg", category="grains_pulses", price_inr=300))
    lst = ShoppingList.model_validate({"items": [item.model_dump()], "total_inr": 300})
    assert lst.is_estimate is True and lst.estimate_label == ESTIMATE_LABEL
    assert item.price_known is True


def test_shopping_list_cannot_claim_to_be_exact():
    with pytest.raises(ValidationError):
        ShoppingList.model_validate({"items": [], "total_inr": 0, "is_estimate": False})


def test_unknown_category_is_rejected():
    with pytest.raises(ValidationError):
        ShoppingItem.model_validate(dict(name="Rice", quantity=1, unit="kg", category="snacks", price_inr=1))


def test_recipe_is_valid():
    r = Recipe.model_validate(recipe())
    assert r.servings == 4 and r.tips == []


@pytest.mark.parametrize("bad", [dict(steps=[]), dict(servings=0), dict(prep_min=-1), dict(ingredients=[])])
def test_bad_recipes_are_rejected(bad):
    with pytest.raises(ValidationError):
        Recipe.model_validate(recipe(**bad))


def test_recipe_batch_holds_up_to_eight_recipes():
    RecipeBatchOutput.model_validate({"recipes": [recipe(f"Dish {i}") for i in range(4)]})
    with pytest.raises(ValidationError):
        RecipeBatchOutput.model_validate({"recipes": [recipe(f"Dish {i}") for i in range(9)]})
