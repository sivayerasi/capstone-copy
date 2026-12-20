"""Helpers shared by the agents: loading prompt files and describing the family in words."""
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.validators.safety_validator import SafetyValidator

PROMPT_DIR = Path(__file__).parent / "prompts"

# Bedrock refuses prompts that contain email addresses (PrivacyError), so
# scrub anything that looks like one out of user-typed text before it is
# placed into a prompt.
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def scrub(text: str) -> str:
    """Remove email addresses (and stray whitespace) from user-typed text."""
    return _EMAIL_RE.sub("", text).strip(" :-,")

DIET_TEXT = {
    "vegetarian": "vegetarian (no meat, fish or egg; dairy and honey are fine)",
    "eggetarian": "eggetarian (eggs and dairy are fine; no meat or fish)",
    "vegan": "vegan (no meat, fish, egg, dairy, ghee, honey or any animal product)",
    "non_vegetarian": "non-vegetarian (meat, fish and egg are allowed)",
}
REGION_TEXT = {"south_indian": "South Indian", "north_indian": "North Indian"}

# How much a member eats compared with an adult (used to scale quantities for the whole family).
PORTION_WEIGHT = {"child": 0.5, "adult": 1.0, "elderly": 0.75}


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    return (PROMPT_DIR / name).read_text(encoding="utf-8")


def portion_units(profile: FamilyProfile) -> float:
    """The family expressed as adult portions. A child counts as 0.5 and an elderly member as 0.75."""
    return sum(PORTION_WEIGHT[m.group] for m in profile.members)


def describe_members(profile: FamilyProfile) -> str:
    lines = []
    for m in profile.members:
        allergies = "allergic to " + ", ".join(m.allergies) if m.allergies else "no allergies"
        lines.append(f"- {scrub(m.label) or 'member'}: {m.age} years, {m.gender}, {allergies}")
    return "\n".join(lines)


def describe_allergies(profile: FamilyProfile) -> str:
    parts = []
    for allergen in profile.family_allergies:
        who = [scrub(m.label) or "member" for m in profile.members if allergen in m.allergies]
        parts.append(f"{allergen} ({', '.join(who)})")
    return ", ".join(parts) if parts else "none"


def describe_ages(profile: FamilyProfile) -> str:
    notes = []
    children = [scrub(m.label) or "member" for m in profile.members if m.group == "child"]
    elderly = [scrub(m.label) or "member" for m in profile.members if m.group == "elderly"]
    if children:
        notes.append(f"Children in this family ({', '.join(children)}): keep meals mild and easy to eat.")
    if elderly:
        notes.append(f"Elderly members ({', '.join(elderly)}): keep meals soft, easy to chew, light on oil and salt.")
    return "\n".join(notes)


def describe_feedback(feedback: Optional[list]) -> str:
    if not feedback:
        return ""
    problems = "\n".join(f"- {scrub(str(p))}" for p in feedback)
    return f"Your previous reply could not be used. Problems:\n{problems}\nReturn the complete corrected reply."


def describe_rules(profile: FamilyProfile, validator: Optional[SafetyValidator]) -> str:
    """Forbidden words and risky ingredients for this family, from the same data the validator uses."""
    if validator is None:
        return ""
    lines = []
    words = validator.forbidden_words(profile)
    if words:
        lines.append("These words must NOT appear in any dish name, ingredient or note: " + ", ".join(words) + ".")
    risky = validator.risky_items(profile)
    if risky:
        lines.append("Do not use these ingredients, because they contain or may hide an allergen: "
                     + ", ".join(risky) + ".")
    return "\n".join(lines)
