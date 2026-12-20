"""What is stored for one saved plan (FR-DAT-01, FR-DAT-04, ADR-0008).

One item holds everything needed to open the plan again and to edit it later: the meals, the shopping list, the
recipes, the amounts per dish (an edit re-uses them) and a copy of the family profile the plan was made for.
"""
from pydantic import BaseModel, ConfigDict, Field

from project_nutrition.schemas.plan import Plan
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.recipe import Recipe
from project_nutrition.schemas.shopping_list import DishIngredients, ShoppingList


class SavedPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str = ""            # set by the database when the plan is created
    created_at: str = ""
    updated_at: str = ""
    job_id: str = ""             # the run that made it, so its run log can be found
    complete: bool = True
    profile: FamilyProfile       # copy of the profile used (FR-DAT-04)
    plan: Plan
    shopping_list: ShoppingList
    recipes: list[Recipe] = Field(default_factory=list)
    ingredients: list[DishIngredients] = Field(default_factory=list)


class StoredProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str = ""
    created_at: str = ""
    updated_at: str = ""
    profile: FamilyProfile


class PlanSummary(BaseModel):
    """One line in the list of saved plans. Small, so the list does not load whole plans."""

    plan_id: str
    created_at: str
    updated_at: str
    family_name: str = ""
    complete: bool = True
    total_inr: float = 0
    meals: int = 0
