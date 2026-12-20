"""Shopping list builder (FR-ING-01, 03, 04, 05, 06 and FR-MP-06). Plain code, no AI.

Steps:
1. For every dish, take its amounts (for ONE meal) and multiply by how many meals in the final plan use that dish.
2. Add the same ingredient together across dishes. Amounts are first changed into the item's price unit.
3. Price each item from the price list. If an amount cannot be converted, or the name is not in the list, the price
   comes from the median price of the same kind of item in that category, and the line is marked price_known=False.
4. Show quantities in buying units (gram below 0.1 kg, ml below 0.1 litre, whole pieces and bunches),
   group by category, add up the total, and warn if it is above the weekly budget.
"""
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Optional

from project_nutrition.schemas.plan import MealPlannerOutput
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.shopping_list import CATEGORIES, DishIngredients, ShoppingItem, ShoppingList
from project_nutrition.shopping.catalog import PriceCatalog, PriceItem
from project_nutrition.shopping.units import FACTOR, convert, unit_class

SMALL = 0.1  # below this many kg or litres, show gram or ml


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


@dataclass
class ShoppingResult:
    shopping_list: ShoppingList
    notices: list = field(default_factory=list)       # sentences for the user
    estimated: list = field(default_factory=list)     # lines whose price is a guess
    missing_dishes: list = field(default_factory=list)  # dishes in the plan that have no ingredient entry


def budget_notice(total: float, budget: float) -> Optional[str]:
    if total <= budget:
        return None
    return (f"The estimated cost of your shopping list is about Rs {round(total)}, which is above your weekly budget "
            f"of Rs {budget:g}. Costs are estimates.")


def _display(base: float, kind: str, dozen: bool):
    """Quantity and unit to show for an amount in base units (kg, litre, piece or bunch)."""
    if kind == "mass":
        return (max(1, round(base * 1000)), "gram") if base < SMALL else (round(base, 2), "kg")
    if kind == "volume":
        return (max(1, round(base * 1000)), "ml") if base < SMALL else (round(base, 2), "litre")
    if kind == "bunch":
        return math.ceil(base), "bunch"
    if dozen:
        return round(base / 12, 2), "dozen"
    return math.ceil(base), "piece"


def build_shopping_list(plan: MealPlannerOutput, dishes: list, profile: FamilyProfile,
                        catalog: Optional[PriceCatalog] = None) -> ShoppingResult:
    """Build the weekly list from the final plan and the per-dish amounts of the Ingredient agent."""
    catalog = catalog or PriceCatalog.from_file()
    uses = Counter(_norm(m.name) for m in plan.meals)
    by_dish = {_norm(d.dish_name): d for d in dishes}
    missing = sorted({m.name for m in plan.meals if _norm(m.name) not in by_dish})

    # key -> [display name, category, price item or None, unit class, total in base units, price is a guess]
    groups: dict = {}
    for key, dish in by_dish.items():
        times = uses.get(key, 0)
        if not times:
            continue                                   # a dish no longer in the plan adds nothing
        for ing in dish.ingredients:
            item = catalog.lookup(ing.name)
            amount = ing.quantity * times
            if item is not None:
                converted = convert(amount, ing.unit, item.unit, item)
                if converted is not None:
                    _add(groups, ("id", item.id), item.name, item.category, item, unit_class(item.unit),
                         converted * FACTOR[item.unit], False)
                    continue
                label, category = item.name, item.category   # a known item, but this amount cannot be converted
            else:
                label, category = ing.name.strip().lower(), "others"
            _add(groups, ("loose", _norm(label), ing.unit), label, category, None, unit_class(ing.unit),
                 amount * FACTOR[ing.unit], True)

    lines, estimated = [], []
    for name, category, item, kind, base, guess in groups.values():
        by_dozen = item is not None and not guess and item.unit == "dozen"
        if guess:
            per_base = catalog.category_median(category, kind) or 0.0
            estimated.append(name)
        else:
            per_base = item.price_inr / FACTOR[item.unit]
        quantity, unit = _display(base, kind, by_dozen)
        whole = kind in ("count", "bunch") and not by_dozen    # pieces and bunches are bought whole
        price = (math.ceil(base) if whole else base) * per_base
        lines.append(ShoppingItem(name=name, quantity=quantity, unit=unit, category=category,
                                  price_inr=round(price, 2), price_known=not guess))

    order = {c: n for n, c in enumerate(CATEGORIES)}
    lines.sort(key=lambda l: (order.get(l.category, len(order)), l.name.lower()))
    total = round(sum(l.price_inr for l in lines), 2)
    notices = []
    over = budget_notice(total, profile.weekly_budget_inr)
    if over:
        notices.append(over)
    if estimated:
        notices.append("Some prices are rough guesses because we could not match the item or its unit: "
                       + ", ".join(sorted(set(estimated))) + ".")
    return ShoppingResult(ShoppingList(items=lines, total_inr=total, budget_warning=total > profile.weekly_budget_inr),
                          notices, sorted(set(estimated)), missing)


def _add(groups: dict, key, name, category, item, kind, base, guess) -> None:
    if key in groups:
        groups[key][4] += base
    else:
        groups[key] = [name, category, item, kind, base, guess]
