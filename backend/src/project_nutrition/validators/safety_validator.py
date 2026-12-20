"""Rule-based safety validator (FR-SAF-01, FR-SAF-02, FR-SAF-05, FR-MP-02, FR-MP-03, FR-ING-07).

No AI is used here. The validator checks agent output against the family's allergies and diet using the
allergen lexicon and the price list (which supplies the known ingredient names and their tags).

Rules:
- A dish is unsafe if any ingredient contains an allergen declared by ANY member. Every member eats every meal.
- "May contain" tags count as unsafe too (conservative). Set may_contain_blocks=False to make them warnings.
- For a family with at least one allergy, an ingredient the validator does not recognise is unsafe (FR-SAF-05).
- An ingredient above the family's diet level (for example egg for a vegetarian family) is unsafe.
- Dish names, recipe steps and tips are scanned for allergen and diet words, but are not required to be known.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from project_nutrition.schemas.plan import Meal, MealPlannerOutput
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.recipe import Recipe
from project_nutrition.schemas.shopping_list import DishIngredients, ShoppingList
from project_nutrition.validators.matching import DIET_LEVEL, Matcher, _BREAK, max_diet, normalise_tokens

PACKAGE = Path(__file__).resolve().parents[1]
DEFAULT_LEXICON = PACKAGE / "validators" / "allergen_lexicon.json"
DEFAULT_PRICES = PACKAGE / "data" / "price_reference.json"

DIET_WORDS = {
    "vegetarian": "dairy or honey",
    "eggetarian": "egg",
    "non_vegetarian": "meat or fish",
}
DIET_LABELS = {"vegan": "vegan", "vegetarian": "vegetarian", "eggetarian": "eggetarian", "non_vegetarian": "non-vegetarian"}


@dataclass(frozen=True)
class Issue:
    kind: str  # "allergen", "may_contain", "unknown" or "diet"
    where: str
    text: str
    reason: str
    allergen: Optional[str] = None
    people: tuple = ()
    blocking: bool = True


@dataclass
class CheckResult:
    issues: list = field(default_factory=list)

    @property
    def safe(self) -> bool:
        return not any(i.blocking for i in self.issues)

    @property
    def blocking_issues(self) -> list:
        return [i for i in self.issues if i.blocking]

    def reasons(self) -> list[str]:
        """Short sentences that can be sent to an agent so it can fix the output."""
        return [i.reason for i in self.blocking_issues]

    def extend(self, other: "CheckResult") -> None:
        self.issues.extend(other.issues)


@dataclass(frozen=True)
class _Item:
    id: str
    contains: frozenset
    may_contain: frozenset
    diet: str


class SafetyValidator:
    def __init__(self, lexicon: dict, prices: dict, may_contain_blocks: bool = True):
        self.matcher = Matcher(lexicon)
        self._lexicon = lexicon
        self._prices = prices
        self.may_contain_blocks = may_contain_blocks
        self._items: dict[tuple, list[_Item]] = {}
        tags = lexicon["items"]
        for entry in prices["items"]:
            tag = tags[entry["id"]]
            item = _Item(entry["id"], frozenset(tag["contains"]), frozenset(tag["may_contain"]), tag["diet"])
            for name in [entry["name"], *entry["aliases"]]:
                key = tuple(normalise_tokens(name))
                if key:
                    self._items.setdefault(key, []).append(item)
        self._item_keys = frozenset(self._items)
        self._max_item_len = max(len(k) for k in self._items)

    @classmethod
    def from_files(cls, lexicon_path=DEFAULT_LEXICON, prices_path=DEFAULT_PRICES, may_contain_blocks: bool = True):
        lexicon = json.loads(Path(lexicon_path).read_text(encoding="utf-8"))
        prices = json.loads(Path(prices_path).read_text(encoding="utf-8"))
        return cls(lexicon, prices, may_contain_blocks)

    # ------------------------------------------------------------------ rules for the planner prompt
    def forbidden_words(self, profile: FamilyProfile) -> list[str]:
        """Words that must not appear for this family: allergen words and words that break the diet.

        Built from the same lexicon the checks use, so the prompt and the validator always agree."""
        terms = self._lexicon["terms"]
        words = set()
        for allergen in profile.family_allergies:
            words.update(terms[allergen])
        diet = profile.diet
        meat = set(self._lexicon["diet_terms"]["non_vegetarian"]) | set(terms["seafood"])
        if diet == "vegan":
            words.update(terms["dairy"], terms["egg"], self._lexicon["diet_terms"]["honey"], meat)
        elif diet == "vegetarian":
            words.update(terms["egg"], meat)
        elif diet == "eggetarian":
            words.update(meat)
        return sorted(words)

    def risky_items(self, profile: FamilyProfile) -> list[str]:
        """Known ingredients that contain, or may hide, an allergen of this family."""
        family = set(profile.family_allergies)
        tags = self._lexicon["items"]
        names = {tags[e["id"]]["name"] for e in self._prices["items"]
                 if family & (set(tags[e["id"]]["contains"]) | set(tags[e["id"]]["may_contain"]))}
        return sorted(names, key=str.lower)

    # ------------------------------------------------------------------ core text checks
    def _match_items(self, text: str) -> list[_Item]:
        """Find known ingredients in the text. Longest match first; matched words are used up."""
        tokens, _ = self.matcher.blank_neutral(normalise_tokens(text), keep=self._item_keys)
        found, i = [], 0
        while i < len(tokens):
            for length in range(min(self._max_item_len, len(tokens) - i), 0, -1):
                key = tuple(tokens[i:i + length])
                if _BREAK not in key and key in self._items:
                    found.extend(self._items[key])
                    i += length
                    break
            else:
                i += 1
        return found

    def _people(self, profile: FamilyProfile, allergen: str) -> tuple:
        return tuple(m.label for m in profile.members if allergen in m.allergies)

    def check_text(self, text: str, profile: FamilyProfile, where: str, *, ingredient: bool,
                   neutral_words: tuple = ()) -> CheckResult:
        """Check one piece of text. ingredient=True also uses the known-ingredient list and the unknown rule.

        neutral_words are ignored in this text only (see check_recipe)."""
        scan = self.matcher.scan(text, neutral_words)
        contains, may, diet = set(scan.allergens), set(), scan.diet
        known = scan.recognised
        if ingredient:
            for item in self._match_items(text):
                known = True
                contains |= item.contains
                may |= item.may_contain
                diet = max_diet(diet, item.diet)
        may -= contains
        family = set(profile.family_allergies)
        result = CheckResult()

        for allergen in sorted(contains & family):
            people = self._people(profile, allergen)
            result.issues.append(Issue(
                "allergen", where, text, allergen=allergen, people=people,
                reason=f"{where}: '{text}' contains {allergen}, and {', '.join(people)} is allergic to {allergen}."))
        for allergen in sorted(may & family):
            people = self._people(profile, allergen)
            result.issues.append(Issue(
                "may_contain", where, text, allergen=allergen, people=people, blocking=self.may_contain_blocks,
                reason=f"{where}: '{text}' may contain {allergen}, and {', '.join(people)} is allergic to {allergen}."))
        if ingredient and family and not known:
            result.issues.append(Issue(
                "unknown", where, text,
                reason=f"{where}: '{text}' is not a recognised ingredient, so it cannot be confirmed safe for a family with allergies."))
        if DIET_LEVEL[diet] > DIET_LEVEL[profile.diet]:
            result.issues.append(Issue(
                "diet", where, text,
                reason=f"{where}: '{text}' contains {DIET_WORDS.get(diet, diet)}, which a {DIET_LABELS[profile.diet]} family does not eat."))
        return result

    def _check_texts(self, texts: Iterable[str], profile, where, *, ingredient: bool) -> CheckResult:
        result = CheckResult()
        for text in texts:
            result.extend(self.check_text(text, profile, where, ingredient=ingredient))
        return result

    # ------------------------------------------------------------------ agent outputs
    def check_meal(self, meal: Meal, profile: FamilyProfile) -> CheckResult:
        where = f"Day {meal.day} {meal.slot} '{meal.name}'"
        result = self.check_text(meal.name, profile, where, ingredient=False)
        result.extend(self._check_texts(meal.key_ingredients, profile, where, ingredient=True))
        if meal.serving_note:
            result.extend(self.check_text(meal.serving_note, profile, where + " note", ingredient=False))
        return result

    def check_plan(self, plan: MealPlannerOutput, profile: FamilyProfile) -> dict:
        """Result for each meal, keyed by (day, slot)."""
        return {(m.day, m.slot): self.check_meal(m, profile) for m in plan.meals}

    def unsafe_meals(self, plan: MealPlannerOutput, profile: FamilyProfile) -> list:
        """(meal, result) pairs for meals that are not safe."""
        out = []
        for meal in plan.meals:
            result = self.check_meal(meal, profile)
            if not result.safe:
                out.append((meal, result))
        return out

    def check_dish_ingredients(self, dish: DishIngredients, profile: FamilyProfile) -> CheckResult:
        where = f"Ingredients of '{dish.dish_name}'"
        result = self.check_text(dish.dish_name, profile, where, ingredient=False)
        result.extend(self._check_texts([i.name for i in dish.ingredients], profile, where, ingredient=True))
        return result

    def check_shopping_list(self, shopping: ShoppingList, profile: FamilyProfile) -> CheckResult:
        return self._check_texts([i.name for i in shopping.items], profile, "Shopping list", ingredient=True)

    def _flatbread_words(self, dish_name: str) -> tuple:
        """Gluten words that the dish name has already cleared. "Jowar Roti" is gluten free, so the bare word "roti" in
        its steps is fine too. A plain "Roti" or "Chapati" dish is not cleared, and "wheat roti" is still caught."""
        words = []
        for phrase in self.matcher.scan(dish_name).neutral_phrases:
            last = phrase.split()[-1]
            if self.matcher.has_term(last, "gluten"):
                words.append(last)
        return tuple(words)

    def check_recipe(self, recipe: Recipe, profile: FamilyProfile) -> CheckResult:
        where = f"Recipe '{recipe.dish_name}'"
        cleared = self._flatbread_words(recipe.dish_name)
        result = self.check_text(recipe.dish_name, profile, where, ingredient=False)
        result.extend(self._check_texts([i.name for i in recipe.ingredients], profile, where, ingredient=True))
        for n, step in enumerate(recipe.steps, 1):
            result.extend(self.check_text(step, profile, f"{where} step {n}", ingredient=False, neutral_words=cleared))
        for tip in recipe.tips:
            result.extend(self.check_text(tip, profile, f"{where} tip", ingredient=False, neutral_words=cleared))
        return result


_default = None


def default_validator() -> "SafetyValidator":
    """One shared validator built from the data files (loading takes a few milliseconds)."""
    global _default
    if _default is None:
        _default = SafetyValidator.from_files()
    return _default
