"""Family profile (FR-PRO-01 to FR-PRO-09).

Rules:
- Only the seven scope allergies are accepted (FR-PRO-03).
- One diet and one region (FR-PRO-04, FR-PRO-05).
- No health-condition fields: unknown fields are rejected (FR-PRO-09).
- Names and labels use a safe character set, because they are placed into model prompts (NFR-SEC-04).
"""
from typing import Literal, Optional, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator

Allergen = Literal["nuts", "dairy", "gluten", "soy", "egg", "seafood", "sesame"]
Diet = Literal["vegetarian", "non_vegetarian", "eggetarian", "vegan"]
Region = Literal["north_indian", "south_indian"]
Gender = Literal["male", "female", "other"]
AgeGroup = Literal["child", "adult", "elderly"]

ALLERGENS = get_args(Allergen)
DIETS = get_args(Diet)
REGIONS = get_args(Region)

MAX_MEMBERS = 12
MAX_AGE = 110
CHILD_MAX_AGE = 12
ELDERLY_MIN_AGE = 65

# Letters, digits, spaces and . ' - only. No angle brackets, quotes, newlines or symbols.
SAFE_TEXT = r"^[\w][\w .'\-]*$"


def age_group(age: int) -> AgeGroup:
    """Age band used for portion size and softness (FR-MP-07)."""
    if age <= CHILD_MAX_AGE:
        return "child"
    if age >= ELDERLY_MIN_AGE:
        return "elderly"
    return "adult"


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=40, pattern=SAFE_TEXT)
    age: int = Field(ge=0, le=MAX_AGE)
    gender: Gender
    allergies: list[Allergen] = Field(default_factory=list)

    @field_validator("allergies")
    @classmethod
    def _no_duplicate_allergies(cls, value):
        return list(dict.fromkeys(value))

    @property
    def group(self) -> AgeGroup:
        return age_group(self.age)


class FamilyProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=1, max_length=60, pattern=SAFE_TEXT)
    members: list[Member] = Field(min_length=1, max_length=MAX_MEMBERS)
    diet: Diet
    region: Region
    weekly_budget_inr: float = Field(gt=0, le=1_000_000)

    @property
    def family_allergies(self) -> list[str]:
        """All allergies declared by any member, in a stable order."""
        found = {a for m in self.members for a in m.allergies}
        return [a for a in ALLERGENS if a in found]
