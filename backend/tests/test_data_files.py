"""Starter tests: the two data files are consistent with each other."""


def test_price_and_lexicon_have_same_items(price_reference, allergen_lexicon):
    price_ids = {i["id"] for i in price_reference["items"]}
    assert price_ids == set(allergen_lexicon["items"])


def test_price_rows_are_valid(price_reference):
    meta = price_reference["meta"]
    for item in price_reference["items"]:
        assert item["price_inr"] > 0, item["name"]
        assert item["unit"] in meta["units"], item["name"]
        assert item["category"] in meta["categories"], item["name"]


def test_lexicon_uses_known_allergens_and_diets(allergen_lexicon):
    allergens = set(allergen_lexicon["meta"]["allergens"])
    diets = set(allergen_lexicon["meta"]["diet_levels"])
    for item in allergen_lexicon["items"].values():
        assert set(item["contains"]) <= allergens
        assert set(item["may_contain"]) <= allergens
        assert item["diet"] in diets


def test_lexicon_covers_the_seven_scope_allergens(allergen_lexicon):
    assert set(allergen_lexicon["meta"]["allergens"]) == {
        "nuts", "dairy", "gluten", "soy", "egg", "seafood", "sesame"}
