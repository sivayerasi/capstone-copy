"""Meal plan (FR-MP-01, FR-MP-08, FR-EDT-03)."""
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Slot = Literal["breakfast", "lunch", "dinner", "snack"]
SLOTS = get_args(Slot)
DAYS = 7
FULL_PLAN_MEALS = DAYS * len(SLOTS)


class Meal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    day: int = Field(ge=1, le=DAYS)
    slot: Slot
    name: str = Field(min_length=1, max_length=120)
    key_ingredients: list[str] = Field(min_length=1, max_length=30)
    est_cost_inr: float = Field(ge=0, le=10_000)
    serving_note: str = Field(default="", max_length=200)  # e.g. "Mash and serve soft for the elderly" (FR-MP-07)
    locked: bool = False

    @model_validator(mode="after")
    def _ingredient_names_are_short(self):
        for item in self.key_ingredients:
            if not item.strip() or len(item) > 80:
                raise ValueError("each key ingredient must be 1 to 80 characters")
        return self


class MealPlannerOutput(BaseModel):
    """What the Meal Planner agent returns. A meal may be missing after a safety drop."""

    model_config = ConfigDict(extra="forbid")

    meals: list[Meal] = Field(min_length=1, max_length=FULL_PLAN_MEALS)

    @model_validator(mode="after")
    def _one_meal_per_slot(self):
        seen = set()
        for meal in self.meals:
            key = (meal.day, meal.slot)
            if key in seen:
                raise ValueError(f"two meals for day {meal.day} {meal.slot}")
            seen.add(key)
        return self


class FullWeekPlannerOutput(MealPlannerOutput):
    """What the Meal Planner must return: the whole week, exactly 28 meals (FR-MP-01)."""

    meals: list[Meal] = Field(min_length=FULL_PLAN_MEALS, max_length=FULL_PLAN_MEALS)


class Plan(MealPlannerOutput):
    """The plan shown to the user. Notices explain left-out dishes and warnings."""

    notices: list[str] = Field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        return len(self.meals) == FULL_PLAN_MEALS

    @property
    def total_est_cost_inr(self) -> float:
        return round(sum(m.est_cost_inr for m in self.meals), 2)
