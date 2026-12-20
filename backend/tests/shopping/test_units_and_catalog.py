import pytest

from project_nutrition.shopping import PriceCatalog, convert


@pytest.fixture(scope="module")
def catalog():
    return PriceCatalog.from_file()


def item(catalog, name):
    found = catalog.lookup(name)
    assert found is not None, name
    return found


# ---------------------------------------------------------------- units
@pytest.mark.parametrize("quantity,frm,to,expected", [
    (500, "gram", "kg", 0.5), (0.25, "kg", "gram", 250), (250, "ml", "litre", 0.25), (2, "litre", "ml", 2000),
    (24, "piece", "dozen", 2), (1, "dozen", "piece", 12), (3, "bunch", "bunch", 3), (0.3, "kg", "kg", 0.3),
])
def test_same_class_conversions_need_no_constants(catalog, quantity, frm, to, expected):
    assert convert(quantity, frm, to, item(catalog, "rice")) == pytest.approx(expected)


def test_coconut_kg_to_piece_and_back(catalog):
    coconut = item(catalog, "coconut")
    assert convert(0.8, "kg", "piece", coconut) == pytest.approx(2.0)
    assert convert(2, "piece", "kg", coconut) == pytest.approx(0.8)


def test_green_chilli_pieces_to_kg(catalog):
    assert convert(3, "piece", "kg", item(catalog, "green chilli")) == pytest.approx(0.015)


def test_lemon_juice_ml_to_pieces(catalog):
    assert convert(60, "ml", "piece", item(catalog, "lemon")) == pytest.approx(2.0)


def test_leaves_kg_to_bunch_and_back(catalog):
    spinach = item(catalog, "spinach")
    assert convert(0.5, "kg", "bunch", spinach) == pytest.approx(2.0)
    assert convert(2, "bunch", "gram", spinach) == pytest.approx(500)


def test_banana_kg_to_dozen_uses_piece_weight(catalog):
    assert convert(1.44, "kg", "dozen", item(catalog, "banana")) == pytest.approx(1.0)   # 12 bananas of 0.12 kg


def test_volume_and_mass_are_treated_as_equal(catalog):
    assert convert(500, "ml", "kg", item(catalog, "curd")) == pytest.approx(0.5)


def test_missing_constant_gives_none(catalog):
    assert convert(3, "piece", "kg", item(catalog, "toor dal")) is None            # no weight for one piece of dal
    assert convert(2, "bunch", "kg", item(catalog, "toor dal")) is None
    assert convert(2, "ml", "piece", item(catalog, "toor dal")) is None


# ---------------------------------------------------------------- catalog
@pytest.mark.parametrize("text,name", [
    ("rice", "Sona masoori rice"), ("Toor Dal", "Toor dal"), ("arhar dal", "Toor dal"), ("coconut", "Fresh coconut"),
    ("finely chopped onion", "Onion"), ("tomatoes", "Tomato"), ("curry leaf", "Curry leaves"), ("peanuts", "Raw peanuts"),
])
def test_lookup_by_name_alias_or_phrase(catalog, text, name):
    assert catalog.lookup(text).name == name


def test_unknown_names_are_not_found(catalog):
    assert catalog.lookup("zorblax root") is None and catalog.lookup("") is None


def test_the_longest_name_wins(catalog):
    assert catalog.lookup("coconut milk").name == "Coconut milk"
    assert catalog.lookup("red chilli powder").name == "Red chilli powder"


def test_a_shared_alias_picks_the_first_item_in_the_file(catalog):
    assert catalog.lookup("coriander").name == "Coriander leaves"   # leaves come before seeds in the file


def test_every_item_name_finds_an_item_of_the_same_name(catalog):
    wrong = [i.name for i in catalog.items if catalog.lookup(i.name).name != i.name]
    assert wrong == []


def test_conversion_constants_are_loaded(catalog):
    assert item(catalog, "coconut").piece_kg == 0.4
    assert item(catalog, "lemon").piece_ml == 30
    assert item(catalog, "spinach").bunch_kg == 0.25


def test_every_conversion_constant_is_positive_and_sensible(catalog):
    for i in catalog.items:
        for value in (i.piece_kg, i.bunch_kg, i.piece_ml):
            assert value is None or value > 0
        assert i.piece_kg is None or i.piece_kg <= 2.0
        assert i.bunch_kg is None or i.bunch_kg <= 1.0


def test_category_median(catalog):
    assert catalog.category_median("vegetables", "mass") > 0
    assert catalog.category_median("spices", "mass") > catalog.category_median("vegetables", "mass")
    assert catalog.category_median("dairy", "bunch") is None


def test_whole_dried_chillies_are_not_chilli_powder(catalog):
    assert catalog.lookup("red chilli").name == "Dried red chilli"
    assert catalog.lookup("dry red chilli").name == "Dried red chilli"
    assert catalog.lookup("red chilli powder").name == "Red chilli powder"
    assert convert(4, "piece", "kg", catalog.lookup("red chilli")) == pytest.approx(0.012)


def test_plain_sesame_seeds_are_found(catalog):
    assert catalog.lookup("sesame seeds").name == "White sesame seeds"
    assert catalog.lookup("black sesame seeds").name == "Black sesame seeds"


def test_plain_cream_is_found(catalog):
    assert catalog.lookup("cream").name == "Fresh cream"
    assert catalog.lookup("cream cheese").name == "Cream cheese"          # the longer name still wins
