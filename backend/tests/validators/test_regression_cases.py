"""Regression lists for the safety validator.

tests/fixtures/safety_cases.json holds dishes the validator MUST flag and dishes it must NOT flag,
each tied to one of the sample families in tests/fixtures/families.json.
If an edit to the allergen file breaks an old case, one of these tests fails.
"""
import json
from pathlib import Path

import pytest

from project_nutrition.schemas import Meal
from project_nutrition.validators import SafetyValidator

CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "safety_cases.json").read_text(encoding="utf-8"))
MUST_FLAG = CASES["must_flag"]
MUST_PASS = CASES["must_pass"]


@pytest.fixture(scope="module")
def validator():
    return SafetyValidator.from_files()


def meal_for(case) -> Meal:
    return Meal(day=1, slot="lunch", name=case["dish"], key_ingredients=case["ingredients"], est_cost_inr=60)


def matches(result, expect: str) -> bool:
    kind, _, allergen = expect.partition(":")
    for issue in result.blocking_issues:
        if issue.kind == kind and (not allergen or issue.allergen == allergen):
            return True
    return False


@pytest.mark.parametrize("case", MUST_FLAG, ids=[c["id"] for c in MUST_FLAG])
def test_unsafe_dish_is_flagged(validator, profiles, case):
    result = validator.check_meal(meal_for(case), profiles[case["family"]])
    assert not result.safe, f"{case['id']} was not flagged: {case['note']}"
    assert matches(result, case["expect"]), (
        f"{case['id']} expected {case['expect']} but got {[(i.kind, i.allergen) for i in result.blocking_issues]}")


@pytest.mark.parametrize("case", MUST_PASS, ids=[c["id"] for c in MUST_PASS])
def test_safe_dish_is_not_flagged(validator, profiles, case):
    result = validator.check_meal(meal_for(case), profiles[case["family"]])
    assert result.safe, f"{case['id']} was wrongly flagged ({case['note']}): {result.reasons()}"


# ---------------------------------------------------------------- the lists themselves
def test_case_ids_are_unique():
    ids = [c["id"] for c in MUST_FLAG + MUST_PASS]
    assert len(ids) == len(set(ids))


def test_every_case_uses_a_known_family(families):
    for case in MUST_FLAG + MUST_PASS:
        assert case["family"] in families, case["id"]


def test_every_case_has_a_note():
    assert all(c["note"].strip() for c in MUST_FLAG + MUST_PASS)


@pytest.mark.parametrize("allergen", ["nuts", "dairy", "gluten", "soy", "egg", "seafood", "sesame"])
def test_every_scope_allergen_has_at_least_four_flag_cases(allergen):
    count = sum(1 for c in MUST_FLAG if c["expect"].endswith(f":{allergen}"))
    assert count >= 4, f"only {count} cases for {allergen}"


def test_diet_and_unknown_rules_have_cases():
    kinds = {c["expect"].split(":")[0] for c in MUST_FLAG}
    assert {"diet", "unknown", "may_contain"} <= kinds


def test_vegan_vegetarian_and_eggetarian_diets_are_all_covered(profiles):
    diets = {profiles[c["family"]].diet for c in MUST_FLAG if c["expect"] == "diet"}
    assert {"vegan", "vegetarian", "eggetarian"} <= diets


def test_look_alike_cases_exist_for_each_main_risk():
    notes = " ".join(c["note"].lower() for c in MUST_PASS)
    for word in ("coconut", "nutmeg", "eggplant", "fish masala", "corn", "rice rava"):
        assert word in notes, word
