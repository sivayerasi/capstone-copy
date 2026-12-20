"""Builds backend/src/project_nutrition/validators/allergen_lexicon.json from term lists and the price list.

DRAFT. Written from general knowledge, NOT reviewed by a dietitian or allergist.
It is conservative: when unsure, an item is flagged. The self-test matcher below is only a check
for this script. The real validator is built later in validators/safety_validator.py.
Run: python3 scripts/build_allergen_lexicon.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRICE = ROOT / "backend/src/project_nutrition/data/price_reference.json"
OUT = ROOT / "backend/src/project_nutrition/validators/allergen_lexicon.json"

ALLERGENS = ["nuts", "dairy", "gluten", "soy", "egg", "seafood", "sesame"]

TERMS = {
    "nuts": """almond badam badaam cashew kaju mundiri walnut akhrot pistachio pista hazelnut pecan macadamia
        brazil nut nuts peanut groundnut moongfali verkadalai chironji charoli marzipan praline nutella
        gianduja pesto thandai chestnut mixed dry fruits dry fruits nut butter peanut butter almond butter
        almond milk almond flour peanut oil groundnut oil pine nut chilgoza""",
    "dairy": """milk doodh dahi curd yogurt yoghurt thayir mor chaas buttermilk lassi butter makhan ghee paneer
        cheese cream malai khoya mawa khova whey casein lactose kheer rabri kulfi basundi shrikhand raita
        condensed milk milk powder cheddar mozzarella parmesan dairy skimmed khoa""",
    "gluten": """wheat atta maida semolina sooji suji rava rawa dalia barley jau rye seitan bread pav bun rusk
        biscuit noodle pasta macaroni spaghetti vermicelli semiya sevai couscous bulgur malt malted roti chapati
        chapathi paratha naan kulcha puri poori bhatura thepla khakhra tortilla spelt kamut farro pizza
        refined flour all purpose flour soy sauce cornflake multigrain""",
    "soy": """soy soya soybean tofu tempeh edamame miso tamari natto meal maker nutrela lecithin soy sauce
        soy milk soya milk soya chunks soya nuggets""",
    "egg": """egg anda muttai mayonnaise mayo meringue albumen aioli omelette omelet bhurji eggnog quiche frittata
        egg white egg noodles""",
    "seafood": """fish prawn shrimp jhinga crab lobster squid calamari octopus mussel clam oyster scallop sardine
        mackerel tuna salmon pomfret rohu catla hilsa ilish anchovy anchovies basa tilapia surmai bangda
        vanjaram kingfish seafood worcestershire belacan surimi caviar tarli ayala nethili mandeli karuvadu
        bombil eral nandu paplet mathi dry fish seer fish fish sauce king fish""",
    "sesame": """sesame til gingelly ellu nallennai tahini benne gomashio sesame oil sesame seeds til oil
        gingelly oil hummus""",
}

# Terms that make an item non-vegetarian, egg-containing, or dairy/honey (for diet checks).
NON_VEG_TERMS = """chicken mutton lamb goat beef pork bacon ham meat keema liver kebab gelatin gelatine lard tallow
    suet carmine cochineal isinglass rennet parmesan kimchi""".split()
HONEY_TERMS = ["honey", "shahad", "royal jelly", "bee pollen"]

# Phrases that contain an allergen word but are NOT that allergen. Removed before matching.
NEUTRAL_PHRASES = """coconut milk|coconut milk powder|coconut cream|soy milk|almond milk|oat milk|peanut butter|
almond butter|cocoa butter|butter beans|butternut|cream of tartar|vegan butter|vegan cheese|milk masala|
fish masala|fish curry masala|fish tamarind|kudampuli|fox nuts|water chestnut|water chestnut flour|singhara|
makki atta|makki ka atta|kuttu atta|singhara atta|rajgira atta|rice rava|idli rava|eggplant|nutmeg|nutritional yeast|
butter fruit|tender coconut|coconut|pav bhaji masala|rice noodles|glass noodles|rice semolina|makai dalia|pizza cheese|pizza sauce|pasta sauce|makki roti|makki di roti|ragi roti|jowar roti|bajra roti|rice roti|akki roti|kuttu roti|millet roti|ragi mudde|meat masala|chicken masala""".replace("\n", "").split("|")
# Words that stay allergens even though they appear inside the neutral phrases above.
# (soy milk -> soy, almond milk -> nuts, peanut butter -> nuts) are caught by the explicit rules below.
PHRASE_ALLERGENS = {
    "soy milk": ["soy"], "almond milk": ["nuts"], "peanut butter": ["nuts"], "almond butter": ["nuts"],
    "vegan cheese": [], "vegan butter": [],
}

# Items whose allergens cannot be found from the name. Keyed by price-list item id.
EXTRA_CONTAINS = {
    "biscuits": ["gluten"], "rusk": ["gluten"], "white_bread": ["gluten"], "brown_bread": ["gluten"],
    "pav": ["gluten"], "burger_bun": ["gluten"], "pizza_base": ["gluten"], "whole_wheat_tortilla": ["gluten"],
    "instant_noodles": ["gluten"], "egg_noodles": ["gluten", "egg"], "khakhra": ["gluten"],
    "namkeen_mixture": ["nuts"], "upma_mix": ["gluten"], "poha_mix": ["nuts"],
    "ready_chapati": ["gluten"], "ready_paratha": ["gluten"], "mysore_pak": ["dairy"],
    "rava_laddu": ["gluten", "dairy", "nuts"], "gulab_jamun_mix": ["dairy", "gluten"],
    "kheer_mix": ["dairy"], "malted_drink_powder": ["dairy", "gluten"], "milk_masala": ["nuts"],
    "chocolate_chips": ["soy"], "dark_chocolate": ["soy"], "chocolate_syrup": ["soy"],
    "hummus": ["sesame"], "soy_sauce": ["soy", "gluten"], "worcestershire_sauce": ["seafood"],
    "thepla_mix": ["gluten"], "bhatura_mix": ["gluten"], "muesli": ["gluten"], "cornflakes": ["gluten"],
    "til_chikki": ["sesame"], "peanut_chikki": ["nuts"], "mixed_dry_fruits": ["nuts"],
    "vermicelli": ["gluten"], "dalia_oats_mix": ["gluten"], "pasta_sauce": ["dairy"],
    "dhokla_mix": ["gluten"], "mayonnaise": ["egg"], "kimchi": ["seafood"],
}
EXTRA_MAY = {
    "oats": ["gluten"], "asafoetida": ["gluten"], "buckwheat_flour": ["gluten"], "baking_powder": ["gluten"],
    "biscuits": ["dairy", "egg", "soy"], "rusk": ["dairy", "egg", "soy"], "white_bread": ["dairy", "soy"],
    "brown_bread": ["dairy", "soy"], "pav": ["dairy", "soy"], "burger_bun": ["dairy", "soy"],
    "pizza_base": ["dairy", "soy"], "whole_wheat_tortilla": ["soy"], "instant_noodles": ["soy"],
    "rice_noodles": ["soy"], "glass_noodles": ["soy"], "khakhra": ["sesame"], "namkeen_mixture": ["gluten", "sesame"],
    "chips": ["dairy"], "upma_mix": ["nuts"], "idli_mix": ["gluten"], "dosa_mix": ["gluten"],
    "ready_paratha": ["dairy"], "frozen_french_fries": ["gluten"], "canned_baked_beans": ["gluten", "soy"],
    "murukku": ["sesame"], "thattai": ["nuts"], "papad": ["gluten", "sesame"], "chocolate_chips": ["dairy", "nuts"],
    "dark_chocolate": ["dairy", "nuts"], "chocolate_syrup": ["dairy"], "cocoa_powder": ["dairy", "nuts"],
    "malted_drink_powder": ["soy", "nuts"], "margarine": ["dairy", "soy"], "vegan_butter": ["soy"],
    "vegan_cheese": ["nuts", "soy"], "cheese_slices": ["soy"], "whey_protein": ["soy"],
    "schezwan_sauce": ["soy", "gluten", "sesame"], "green_chilli_sauce": ["soy", "gluten"],
    "red_chilli_sauce": ["soy", "gluten"], "mustard_sauce": ["gluten"], "pasta_sauce": ["gluten"],
    "pizza_sauce": ["dairy", "gluten"], "barbecue_sauce": ["gluten", "soy"], "worcestershire_sauce": ["gluten"],
    "kimchi": [], "mango_pickle": ["sesame"], "lemon_pickle": ["sesame"], "mixed_pickle": ["sesame"],
    "garlic_pickle": ["sesame"], "gongura_pickle": ["sesame"], "thokku": ["sesame"], "pickled_onion": [],
    "muesli": ["nuts", "dairy"], "cornflakes": ["soy"], "dhokla_mix": [], "kheer_mix": ["nuts"],
    "gulab_jamun_mix": ["nuts"], "tempeh": ["gluten"], "tofu": [], "peanut_butter": ["soy"],
    "tahini": ["nuts"], "roasted_peanuts": [], "almond_butter": [], "pesto": [],
    "mysore_pak": ["nuts"], "mixed_dry_fruits": ["sesame"], "peanut_chikki": ["sesame"],
    "til_chikki": ["nuts"], "multigrain_atta": ["soy"], "garam_masala": ["nuts"],
    "paneer_masala": ["nuts", "dairy"], "biryani_masala": ["nuts"], "kitchen_king_masala": [],
    "sambar_powder": ["gluten"], "rasam_powder": ["gluten"], "curry_powder": ["gluten"],
}
DIET_FLOOR = {  # minimum diet level that can eat the item, when the name does not show it
    "kimchi": "non_vegetarian", "worcestershire_sauce": "non_vegetarian", "rusk": "eggetarian",
}


def norm_token(t):
    return t[:-1] if len(t) > 3 and t.endswith("s") else t


def normalise(text):
    words = re.sub(r"[^a-z0-9]+", " ", text.lower()).split()
    return " " + " ".join(norm_token(w) for w in words) + " "


NEUTRAL = sorted({normalise(p) for p in NEUTRAL_PHRASES if p.strip()}, key=len, reverse=True)


def strip_neutral(text):
    n = normalise(text)
    for p in NEUTRAL:
        n = n.replace(p, " ")
    return n


def term_list(raw):
    """Split a whitespace list into terms. Multi-word terms are written as known phrases below."""
    phrases = ["dry fruits", "mixed dry fruits", "nut butter", "peanut butter", "almond butter", "almond milk",
               "almond flour", "peanut oil", "groundnut oil", "pine nut", "brazil nut", "condensed milk",
               "milk powder", "refined flour", "all purpose flour", "soy sauce", "soy milk", "soya milk",
               "soya chunks", "soya nuggets", "meal maker", "egg white", "egg noodles", "dry fish", "seer fish",
               "fish sauce", "king fish", "sesame oil", "sesame seeds", "til oil", "gingelly oil"]
    out, rest = [], " " + raw.replace("\n", " ") + " "
    for p in sorted(phrases, key=len, reverse=True):
        if (" " + p + " ") in rest:
            out.append(p)
            rest = rest.replace(" " + p + " ", " ")
    out += rest.split()
    return sorted({t.strip().lower() for t in out if t.strip()})


LEX = {a: term_list(TERMS[a]) for a in ALLERGENS}
NONVEG = sorted({t.strip().lower() for t in NON_VEG_TERMS})
HONEY = sorted({t.strip().lower() for t in HONEY_TERMS})


sys.path.insert(0, str(ROOT / "backend" / "src"))
from project_nutrition.validators.matching import Matcher  # noqa: E402  (same matcher the validator uses)


def lexicon_dict():
    return {
        "meta": {"allergens": ALLERGENS},
        "terms": LEX,
        "diet_terms": {"non_vegetarian": NONVEG, "honey": HONEY},
        "neutral_phrases": sorted({p.strip() for p in NEUTRAL_PHRASES if p.strip()}),
        "phrase_allergens": PHRASE_ALLERGENS,
    }


MATCHER = Matcher(lexicon_dict())


def find(text):
    """Return (allergens, diet_level) for free text, using the same matcher as the validator."""
    scan = MATCHER.scan(text)
    return sorted(scan.allergens), scan.diet


ORDER = ["vegan", "vegetarian", "eggetarian", "non_vegetarian"]


def build_items():
    price = json.loads(PRICE.read_text(encoding="utf-8"))
    items = {}
    for it in price["items"]:
        text = it["name"] + " " + " ".join(it["aliases"])
        found, diet = find(it["name"])  # name first
        for al in it["aliases"]:
            f2, d2 = find(al)
            # an alias match only counts when the alias itself names the allergen
            found = sorted(set(found) | set(f2))
            if ORDER.index(d2) > ORDER.index(diet):
                diet = d2
        contains = sorted(set(found) | set(EXTRA_CONTAINS.get(it["id"], [])))
        may = sorted(set(EXTRA_MAY.get(it["id"], [])) - set(contains))
        if "dairy" in contains or "dairy" in may and ORDER.index(diet) < 1:
            diet = max(diet, "vegetarian", key=ORDER.index)
        if "egg" in contains or "egg" in may:
            diet = max(diet, "eggetarian", key=ORDER.index)
        if it["id"] in DIET_FLOOR:
            diet = max(diet, DIET_FLOOR[it["id"]], key=ORDER.index)
        if "seafood" in contains:
            diet = "non_vegetarian"
        items[it["id"]] = {"name": it["name"], "contains": contains, "may_contain": may, "diet": diet}
    return items


def self_test():
    cases = [
        ("peanuts", ["nuts"], "vegan"), ("ghee", ["dairy"], "vegetarian"), ("maida", ["gluten"], "vegan"),
        ("eggplant", [], "vegan"), ("coconut milk", [], "vegan"), ("peanut butter", ["nuts"], "vegan"),
        ("fish masala", [], "vegan"), ("almond milk", ["nuts"], "vegan"), ("soy milk", ["soy"], "vegan"),
        ("makki ka atta", [], "vegan"), ("nutmeg powder", [], "vegan"), ("fox nuts", [], "vegan"),
        ("paneer tikka", ["dairy"], "vegetarian"), ("tahini", ["sesame"], "vegan"),
        ("cashew nuts", ["nuts"], "vegan"), ("chicken curry cut", [], "non_vegetarian"),
        ("prawns", ["seafood"], "non_vegetarian"), ("honey", [], "vegetarian"), ("2 eggs", ["egg"], "eggetarian"),
        ("rice rava", [], "vegan"), ("idli rava", [], "vegan"), ("rava", ["gluten"], "vegan"),
        ("sesame oil", ["sesame"], "vegan"), ("curd", ["dairy"], "vegetarian"), ("buttermilk", ["dairy"], "vegetarian"),
        ("tamarind rice", [], "vegan"), ("nutritional yeast", [], "vegan"), ("soy sauce", ["gluten", "soy"], "vegan"),
        ("vegan cheese", [], "vegan"), ("lemon", [], "vegan"), ("tofu", ["soy"], "vegan"),
    ]
    bad = 0
    for text, exp_al, exp_diet in cases:
        got_al, got_diet = find(text)
        # soy sauce carries gluten through the term list too
        if sorted(exp_al) != got_al or exp_diet != got_diet:
            bad += 1
            print("TEST FAIL:", text, "expected", exp_al, exp_diet, "got", got_al, got_diet)
    print(f"self-test: {len(cases) - bad}/{len(cases)} passed")
    return bad


def main():
    bad = self_test()
    items = build_items()
    for name, table in (("EXTRA_CONTAINS", EXTRA_CONTAINS), ("EXTRA_MAY", EXTRA_MAY), ("DIET_FLOOR", DIET_FLOOR)):
        unknown = sorted(k for k in table if k not in items)
        if unknown:
            print("note:", name, "has ids not in the price list:", unknown)
    out = {
        "meta": {
            "status": "DRAFT. Not reviewed by a dietitian or allergist. Review before real use.",
            "version": "0.1",
            "allergens": ALLERGENS,
            "diet_levels": ORDER,
            "how_to_use": [
                "Use the matcher in validators/matching.py: lowercase, split into words, reduce simple plurals (tomatoes to tomato, eggs to egg). Terms in this file are stored in plain form and normalised the same way when loaded.",
                "Remove every phrase in neutral_phrases, then match terms on whole words or whole phrases.",
                "Also add the allergens of phrase_allergens when the phrase is present.",
                "A known price-list item uses its entry in items (contains and may_contain).",
                "Treat may_contain as unsafe for a member with that allergy (conservative default).",
                "If an ingredient matches nothing and is not in the price list, treat it as unsafe for a member with an allergy (FR-SAF-05).",
                "diet is the most permissive diet that can eat the item: vegan, vegetarian, eggetarian or non_vegetarian.",
            ],
            "decisions_to_confirm": [
                "Coconut is NOT treated as a nut. Change if your reviewer wants it flagged.",
                "Peanuts count as 'nuts', as in the scope allergy list.",
                "Refined soybean and groundnut oil are flagged as soy and nuts (conservative).",
                "Honey is vegetarian but not vegan. Sugar is treated as vegan.",
                "Parmesan and kimchi are treated as non-vegetarian (animal rennet, fish sauce).",
                "Rotis made from corn, ragi, jowar, bajra, rice or millet are not treated as gluten. Plain 'roti' or 'chapati' is treated as wheat.",
                "Packaged bread, biscuits and rusk are flagged may contain milk, soy or egg (conservative).",
                "Asafoetida (hing) is flagged may_contain gluten because it is often mixed with wheat flour.",
            ],
        },
        "terms": LEX,
        "diet_terms": {"non_vegetarian": NONVEG, "honey": HONEY},
        "neutral_phrases": sorted({p.strip() for p in NEUTRAL_PHRASES if p.strip()}),
        "phrase_allergens": PHRASE_ALLERGENS,
        "items": items,
    }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = {a: sum(1 for v in items.values() if a in v["contains"]) for a in ALLERGENS}
    may_counts = {a: sum(1 for v in items.values() if a in v["may_contain"]) for a in ALLERGENS}
    diets = {d: sum(1 for v in items.values() if v["diet"] == d) for d in ORDER}
    print(len(items), "items;", "contains:", counts, "may:", may_counts, "diet:", diets)
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
