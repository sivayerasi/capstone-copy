import pytest

from project_nutrition.validators.matching import Matcher, normalise_tokens


@pytest.fixture(scope="module")
def matcher(allergen_lexicon):
    return Matcher(allergen_lexicon)


@pytest.mark.parametrize("text,expected", [
    ("Tomatoes", ["tomato"]), ("potatoes", ["potato"]), ("Eggs", ["egg"]), ("Berries", ["berry"]),
    ("2 cups  Ghee!", ["2", "cup", "ghee"]), ("curry leaves", ["curry", "leaf"]), ("curry leaf", ["curry", "leaf"]),
    ("cloves", ["clove"]), ("clove", ["clove"]), ("grass", ["grass"]), ("Idli, Sambar", ["idli", "sambar"]),
])
def test_normalise_tokens(text, expected):
    assert normalise_tokens(text) == expected


@pytest.mark.parametrize("text,allergen", [
    ("peanuts", "nuts"), ("Cashew nuts", "nuts"), ("groundnut oil", "nuts"), ("almond flour", "nuts"),
    ("ghee", "dairy"), ("Paneer", "dairy"), ("curd", "dairy"), ("khoya", "dairy"), ("buttermilk", "dairy"),
    ("maida", "gluten"), ("sooji", "gluten"), ("semolina", "gluten"), ("2 chapatis", "gluten"), ("soy sauce", "gluten"),
    ("tofu", "soy"), ("soya chunks", "soy"), ("soy sauce", "soy"),
    ("eggs", "egg"), ("mayonnaise", "egg"), ("egg noodles", "egg"),
    ("prawns", "seafood"), ("surmai", "seafood"), ("fish sauce", "seafood"), ("anchovies", "seafood"),
    ("sesame oil", "sesame"), ("til", "sesame"), ("gingelly oil", "sesame"), ("tahini", "sesame"),
])
def test_hidden_and_plain_allergen_sources_are_found(matcher, text, allergen):
    assert allergen in matcher.scan(text).allergens


@pytest.mark.parametrize("text", [
    "eggplant", "nutmeg", "nutmeg powder", "coconut", "coconut milk", "coconut cream", "fish masala", "fish tamarind",
    "makki ka atta", "water chestnut flour", "fox nuts", "nutritional yeast", "cocoa butter", "butternut squash",
    "rice rava", "idli rava", "pav bhaji masala", "rice noodles", "glass noodles", "meat masala", "chicken masala",
])
def test_look_alike_words_are_not_allergens(matcher, text):
    scan = matcher.scan(text)
    assert scan.allergens == set(), (text, scan.allergens)


def test_look_alikes_do_not_hide_a_real_allergen_next_to_them(matcher):
    assert matcher.scan("coconut milk and peanuts").allergens == {"nuts"}
    assert matcher.scan("eggplant with egg").allergens == {"egg"}


def test_plant_milks_carry_their_own_allergen_only(matcher):
    assert matcher.scan("almond milk").allergens == {"nuts"}
    assert matcher.scan("soy milk").allergens == {"soy"}
    assert matcher.scan("peanut butter").allergens == {"nuts"}


def test_phrases_report_every_allergen_they_hold(matcher):
    assert matcher.scan("soy sauce").allergens == {"soy", "gluten"}


@pytest.mark.parametrize("text,diet", [
    ("rice", "vegan"), ("ghee", "vegetarian"), ("honey", "vegetarian"), ("egg", "eggetarian"),
    ("chicken curry", "non_vegetarian"), ("prawns", "non_vegetarian"), ("gelatin", "non_vegetarian"),
    ("paneer tikka", "vegetarian"), ("mutton keema", "non_vegetarian"),
])
def test_diet_level_of_text(matcher, text, diet):
    assert matcher.scan(text).diet == diet


def test_honey_words_are_whole_phrases(matcher):
    assert matcher.scan("royal jelly").diet == "vegetarian"
    assert matcher.scan("fruit jelly").diet == "vegan"      # "jelly" alone is not honey
    assert matcher.scan("bee pollen").diet == "vegetarian"
    assert matcher.scan("a bee").diet == "vegan"


def test_extra_neutral_words_apply_to_one_scan_only(matcher):
    assert matcher.scan("Cook the roti.").allergens == {"gluten"}
    assert matcher.scan("Cook the roti.", ["roti"]).allergens == set()
    assert matcher.scan("Cook the roti.").allergens == {"gluten"}            # the next scan is back to normal
    assert matcher.scan("Add wheat roti.", ["roti"]).allergens == {"gluten"}  # "wheat" is still caught


def test_has_term(matcher):
    assert matcher.has_term("roti", "gluten") and matcher.has_term("rotis", "gluten")
    assert not matcher.has_term("rice", "gluten") and not matcher.has_term("roti", "dairy")
