import pytest

from project_nutrition.schemas import DishIngredients, FamilyProfile, Plan, ShoppingList
from project_nutrition.shopping import PriceCatalog, build_shopping_list
from project_nutrition.shopping.builder import budget_notice


def entry(id, name, category, unit, price, aliases=(), **extra):
    return {"id": id, "name": name, "aliases": list(aliases), "category": category, "subcategory": "", "unit": unit,
            "price_inr": price, **extra}


# A tiny price list with round numbers, so every expected total can be checked by hand.
MINI = PriceCatalog({"meta": {}, "items": [
    entry("rice", "Rice", "grains_pulses", "kg", 60), entry("idli_rice", "Idli rice", "grains_pulses", "kg", 50),
    entry("urad", "Urad dal", "grains_pulses", "kg", 130),
    entry("chilli", "Green chilli", "vegetables", "kg", 80, piece_kg=0.005),
    entry("lemon", "Lemon", "vegetables", "piece", 5, piece_kg=0.06, piece_ml=30),
    entry("curry", "Curry leaves", "vegetables", "bunch", 10, bunch_kg=0.03),
    entry("coconut", "Fresh coconut", "vegetables", "piece", 35, ["coconut"], piece_kg=0.4),
    entry("banana", "Banana", "vegetables", "dozen", 60, piece_kg=0.12),
    entry("onion", "Onion", "vegetables", "kg", 40),
    entry("turmeric", "Turmeric powder", "spices", "kg", 220), entry("redchilli", "Red chilli powder", "spices", "kg", 350),
    entry("oil", "Sunflower oil", "oils", "litre", 130),
    entry("sugar", "Sugar", "others", "kg", 48), entry("honey", "Honey", "others", "kg", 400),
    entry("milk", "Milk", "dairy", "litre", 60),
]})


def dish(name, *items):
    return DishIngredients.model_validate({"dish_name": name, "ingredients": [
        {"name": n, "quantity": q, "unit": u} for n, q, u in items]})


def plan_of(*names):
    slots = ["breakfast", "lunch", "dinner", "snack"]
    return Plan.model_validate({"meals": [
        {"day": 1 + i // 4, "slot": slots[i % 4], "name": n, "key_ingredients": ["rice"], "est_cost_inr": 50}
        for i, n in enumerate(names)]})


def profile(budget=4000):
    return FamilyProfile.model_validate(dict(members=[dict(label="A", age=30, gender="male", allergies=[])],
                                             diet="vegetarian", region="south_indian", weekly_budget_inr=budget))


def build(names, dishes, budget=4000):
    return build_shopping_list(plan_of(*names), dishes, profile(budget), MINI)


def line(result, name):
    return next(i for i in result.shopping_list.items if i.name == name)


IDLI = dish("Idli", ("idli rice", 0.2, "kg"), ("urad dal", 0.07, "kg"), ("green chilli", 3, "piece"))
LEMON = dish("Lemon Rice", ("rice", 0.26, "kg"), ("lemon", 2, "piece"), ("curry leaves", 1, "bunch"),
             ("turmeric powder", 2, "gram"), ("sunflower oil", 30, "ml"), ("coconut", 0.1, "kg"))


def test_amounts_are_multiplied_by_how_often_the_dish_is_used():
    result = build(["Idli", "Idli", "Lemon Rice"], [IDLI, LEMON])
    assert (line(result, "Idli rice").quantity, line(result, "Idli rice").unit) == (0.4, "kg")      # 0.2 x 2
    assert line(result, "Idli rice").price_inr == pytest.approx(20.0)                                 # 0.4 x 50
    assert (line(result, "Urad dal").quantity, line(result, "Urad dal").price_inr) == (0.14, 18.2)
    assert line(result, "Rice").quantity == 0.26                                                       # used once


def test_the_same_ingredient_in_several_dishes_is_one_line():
    a = dish("Dish A", ("rice", 0.2, "kg"), ("onion", 0.1, "kg"))
    b = dish("Dish B", ("Rice", 0.3, "kg"), ("onion", 0.15, "kg"))
    result = build(["Dish A", "Dish B", "Dish B"], [a, b])
    assert [i.name for i in result.shopping_list.items].count("Rice") == 1
    assert line(result, "Rice").quantity == 0.8 and line(result, "Onion").quantity == 0.4              # 0.2+0.6, 0.1+0.3


def test_small_amounts_are_shown_in_grams_and_ml():
    result = build(["Lemon Rice"], [LEMON])
    assert (line(result, "Turmeric powder").quantity, line(result, "Turmeric powder").unit) == (2, "gram")
    assert line(result, "Turmeric powder").price_inr == pytest.approx(0.44)                           # 0.002 kg x 220
    assert (line(result, "Sunflower oil").quantity, line(result, "Sunflower oil").unit) == (30, "ml")
    assert line(result, "Sunflower oil").price_inr == pytest.approx(3.9)


def test_larger_amounts_switch_back_to_kg_and_litre():
    d = dish("Big", ("sunflower oil", 150, "ml"), ("turmeric powder", 150, "gram"))
    result = build(["Big"], [d])
    assert (line(result, "Sunflower oil").quantity, line(result, "Sunflower oil").unit) == (0.15, "litre")
    assert (line(result, "Turmeric powder").quantity, line(result, "Turmeric powder").unit) == (0.15, "kg")


def test_a_tiny_amount_is_never_shown_as_zero():
    result = build(["Tiny"], [dish("Tiny", ("turmeric powder", 0.2, "gram"))])
    assert line(result, "Turmeric powder").quantity == 1


def test_pieces_and_bunches_are_bought_whole():
    result = build(["Lemon Rice"], [LEMON])
    coconut = line(result, "Fresh coconut")                      # 0.1 kg = 0.25 coconut, so buy 1
    assert (coconut.quantity, coconut.unit, coconut.price_inr) == (1, "piece", 35.0)
    assert (line(result, "Lemon").quantity, line(result, "Lemon").price_inr) == (2, 10.0)
    assert (line(result, "Curry leaves").quantity, line(result, "Curry leaves").unit) == (1, "bunch")


def test_pieces_of_a_kg_item_are_converted():
    result = build(["Idli", "Idli"], [IDLI])
    chilli = line(result, "Green chilli")                        # 6 pieces x 0.005 kg = 0.03 kg = 30 gram
    assert (chilli.quantity, chilli.unit) == (30, "gram") and chilli.price_inr == pytest.approx(2.4)


def test_dozen_priced_items_show_dozens_and_price_by_piece():
    result = build(["Fruit"], [dish("Fruit", ("banana", 0.6, "kg"))])    # 5 bananas
    banana = line(result, "Banana")
    assert (banana.quantity, banana.unit, banana.price_inr) == (0.42, "dozen", 25.0)


def test_an_unknown_ingredient_gets_a_category_price_and_is_marked():
    result = build(["Odd"], [dish("Odd", ("zorblax root", 0.5, "kg"), ("rice", 0.1, "kg"))])
    odd = line(result, "zorblax root")
    assert odd.category == "others" and odd.price_known is False
    assert odd.price_inr == pytest.approx(0.5 * 224)                     # median of sugar 48 and honey 400
    assert line(result, "Rice").price_known is True
    assert result.estimated == ["zorblax root"] and any("zorblax root" in n for n in result.notices)


def test_a_known_item_in_a_unit_that_cannot_be_converted_is_marked():
    result = build(["Odd"], [dish("Odd", ("red chilli powder", 3, "piece"))])
    odd = line(result, "Red chilli powder")
    assert odd.price_known is False and odd.unit == "piece" and odd.category == "spices"


def test_dishes_that_are_not_in_the_plan_add_nothing():
    result = build(["Lemon Rice"], [IDLI, LEMON])
    assert all(i.name != "Idli rice" for i in result.shopping_list.items)


def test_meals_without_an_ingredient_entry_are_reported():
    result = build(["Idli", "Mystery Dish"], [IDLI])
    assert result.missing_dishes == ["Mystery Dish"]


def test_total_is_the_sum_of_the_lines():
    result = build(["Idli", "Idli", "Lemon Rice"], [IDLI, LEMON])
    assert result.shopping_list.total_inr == pytest.approx(sum(i.price_inr for i in result.shopping_list.items), abs=0.01)
    assert result.shopping_list.total_inr == pytest.approx(115.54, abs=0.01)


def test_budget_warning_and_notice():
    within = build(["Idli", "Idli", "Lemon Rice"], [IDLI, LEMON], budget=4000)
    over = build(["Idli", "Idli", "Lemon Rice"], [IDLI, LEMON], budget=100)
    assert within.shopping_list.budget_warning is False and within.notices == []
    assert over.shopping_list.budget_warning is True
    assert "above your weekly budget of Rs 100" in over.notices[0] and "Rs 116" in over.notices[0]
    assert budget_notice(100, 100) is None and budget_notice(100.5, 100) is not None


def test_the_list_is_always_an_estimate_and_follows_the_schema():
    sl = build(["Idli", "Lemon Rice"], [IDLI, LEMON]).shopping_list
    assert sl.is_estimate is True and "Estimated cost" in sl.estimate_label
    assert ShoppingList.model_validate(sl.model_dump()) == sl


def test_items_are_grouped_by_category_in_a_fixed_order():
    sl = build(["Idli", "Lemon Rice"], [IDLI, LEMON]).shopping_list
    order = ["vegetables", "grains_pulses", "dairy", "spices", "oils", "others"]
    seen = [order.index(i.category) for i in sl.items]
    assert seen == sorted(seen)


def test_the_same_input_gives_the_same_list():
    a = build(["Idli", "Lemon Rice"], [IDLI, LEMON]).shopping_list
    b = build(["Idli", "Lemon Rice"], [IDLI, LEMON]).shopping_list
    assert a == b


def test_works_with_the_real_price_list():
    plan = plan_of("Idli", "Lemon Rice", "Idli")
    result = build_shopping_list(plan, [IDLI, LEMON], profile(4000))
    assert result.estimated == [] and result.missing_dishes == []
    assert 0 < result.shopping_list.total_inr < 500
