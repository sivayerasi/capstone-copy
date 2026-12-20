"""The 8 sample families are valid and each one covers the situation it is meant for."""
import pytest

from project_nutrition.schemas import age_group

EXPECTED = {
    "south_veg_nut_allergy", "north_dairy_gluten", "vegan_family", "eggetarian_family",
    "toddler_soy_family", "elderly_couple", "low_budget_family", "large_multi_allergy",
}


def test_all_eight_families_are_present_and_valid(families, profiles):
    assert set(families) == EXPECTED
    assert set(profiles) == EXPECTED


def test_every_family_has_a_description(families):
    assert all(f["description"].strip() for f in families.values())


def test_the_four_diets_are_covered(profiles):
    assert {p.diet for p in profiles.values()} == {"vegan", "vegetarian", "eggetarian", "non_vegetarian"}


def test_both_regions_are_covered(profiles):
    assert {p.region for p in profiles.values()} == {"north_indian", "south_indian"}


def test_all_seven_allergies_appear_in_some_family(profiles):
    seen = {a for p in profiles.values() for a in p.family_allergies}
    assert seen == {"nuts", "dairy", "gluten", "soy", "egg", "seafood", "sesame"}


def test_some_families_have_no_allergies(profiles):
    assert {n for n, p in profiles.items() if not p.family_allergies} >= {"vegan_family", "eggetarian_family"}


def test_different_members_can_hold_different_allergies(profiles):
    members = profiles["north_dairy_gluten"].members
    assert {tuple(m.allergies) for m in members if m.allergies} == {("dairy",), ("gluten",)}


def test_child_and_elderly_age_groups_are_covered(profiles):
    assert profiles["toddler_soy_family"].members[2].group == "child"
    assert all(m.group == "elderly" for m in profiles["elderly_couple"].members)
    groups = {m.group for p in profiles.values() for m in p.members}
    assert groups == {"child", "adult", "elderly"}


def test_one_family_has_a_very_low_budget_per_head(profiles):
    per_head = {n: p.weekly_budget_inr / len(p.members) for n, p in profiles.items()}
    assert min(per_head, key=per_head.get) == "low_budget_family"
    assert per_head["low_budget_family"] <= 300


def test_one_family_is_large(profiles):
    assert len(profiles["large_multi_allergy"].members) == 8


def test_a_member_can_have_two_allergies(profiles):
    assert any(len(m.allergies) == 2 for m in profiles["large_multi_allergy"].members)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_a_plain_dish_is_safe_for_every_family(name, profiles):
    from project_nutrition.schemas import Meal
    from project_nutrition.validators import SafetyValidator
    dish = Meal(day=1, slot="lunch", name="Lemon Rice", est_cost_inr=50,
                key_ingredients=["rice", "lemon", "curry leaves", "mustard seeds", "urad dal", "green chilli", "turmeric", "oil"])
    assert SafetyValidator.from_files().check_meal(dish, profiles[name]).safe
