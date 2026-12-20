"""Ingredient quantities and the shopping list (FR-ING-01 to FR-ING-08)."""
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

Unit = Literal["kg", "gram", "litre", "ml", "piece", "bunch", "dozen"]
Category = Literal["vegetables", "grains_pulses", "dairy", "spices", "oils", "others"]
UNITS = get_args(Unit)
CATEGORIES = get_args(Category)

ESTIMATE_LABEL = "Estimated cost. Actual prices vary by shop, city and season."


class DishIngredient(BaseModel):
    """One ingredient of one dish, for the whole family. Shared by the Ingredient and Recipe agents."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    quantity: float = Field(gt=0, le=100_000)
    unit: Unit


class DishIngredients(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    dish_name: str = Field(min_length=1, max_length=120)
    ingredients: list[DishIngredient] = Field(min_length=1, max_length=60)


class IngredientAgentOutput(BaseModel):
    """What the Ingredient agent returns: quantities per dish, scaled to the family."""

    model_config = ConfigDict(extra="forbid")

    dishes: list[DishIngredients] = Field(min_length=1, max_length=28)


class ShoppingItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    quantity: float = Field(gt=0, le=1_000_000)
    unit: Unit
    category: Category
    price_inr: float = Field(ge=0, le=1_000_000)
    price_known: bool = True  # False when the price came from a category average


class ShoppingList(BaseModel):
    """Built by code, not by an AI. Costs are always labelled as estimates (FR-ING-06)."""

    model_config = ConfigDict(extra="forbid")

    items: list[ShoppingItem] = Field(default_factory=list)
    total_inr: float = Field(ge=0)
    is_estimate: Literal[True] = True
    estimate_label: str = ESTIMATE_LABEL
    budget_warning: bool = False
