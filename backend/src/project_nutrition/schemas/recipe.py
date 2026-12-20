"""Recipes (FR-REC-01 to FR-REC-06)."""
from pydantic import BaseModel, ConfigDict, Field

from project_nutrition.schemas.shopping_list import DishIngredient


class Recipe(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    dish_name: str = Field(min_length=1, max_length=120)
    ingredients: list[DishIngredient] = Field(min_length=1, max_length=60)
    steps: list[str] = Field(min_length=1, max_length=40)
    prep_min: int = Field(ge=0, le=1440)
    cook_min: int = Field(ge=0, le=1440)
    servings: int = Field(ge=1, le=50)
    tips: list[str] = Field(default_factory=list, max_length=10)


class RecipeBatchOutput(BaseModel):
    """What the Recipe agent returns for one call of about 4 dishes."""

    model_config = ConfigDict(extra="forbid")

    recipes: list[Recipe] = Field(min_length=1, max_length=8)


class RecipeDraft(BaseModel):
    """What the Recipe agent writes: no ingredient list. Code adds the amounts from the Ingredient agent,
    so a recipe and the shopping list can never disagree (FR-REC-03)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    dish_name: str = Field(min_length=1, max_length=120)
    steps: list[str] = Field(min_length=1, max_length=40)
    prep_min: int = Field(ge=0, le=1440)
    cook_min: int = Field(ge=0, le=1440)
    servings: int = Field(ge=1, le=50)
    tips: list[str] = Field(default_factory=list, max_length=10)


class RecipeBatchDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipes: list[RecipeDraft] = Field(min_length=1, max_length=8)
