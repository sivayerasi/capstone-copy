"""Word and phrase matching for allergens and diets (FR-SAF-02).

Text is lower-cased, split into words, and simple plurals are reduced ("eggs" and "egg" match,
"tomatoes" and "tomato" match). Matching is on whole words and whole phrases, never on parts of a word,
so "eggplant" does not match "egg" and "nutmeg" does not match "nut".

The matcher is deliberately cautious. It never uses up a word once matched, so a phrase like
"egg noodles" reports both egg and gluten.
"""
import re
from dataclasses import dataclass, field

DIET_ORDER = ["vegan", "vegetarian", "eggetarian", "non_vegetarian"]
DIET_LEVEL = {name: i for i, name in enumerate(DIET_ORDER)}

_BREAK = "\x00"  # replaces a neutral phrase so words on both sides do not join up


def _singular(word: str) -> str:
    """Simple plural rules: tomatoes -> tomato, berries -> berry, eggs -> egg. Same rule for text and terms.

    "leaves" is handled as its own case. A general rule for words ending in "ves" would break "cloves"."""
    if word == "leaves":
        return "leaf"
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("oes"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def normalise_tokens(text: str) -> list[str]:
    return [_singular(w) for w in re.sub(r"[^a-z0-9]+", " ", text.lower()).split()]


def _phrase(text: str) -> tuple[str, ...]:
    return tuple(normalise_tokens(text))


def max_diet(a: str, b: str) -> str:
    return a if DIET_LEVEL[a] >= DIET_LEVEL[b] else b


@dataclass
class Scan:
    allergens: set = field(default_factory=set)
    diet: str = "vegan"
    neutral_phrases: list = field(default_factory=list)  # neutral phrases found
    found_terms: list = field(default_factory=list)  # allergen or diet terms found

    @property
    def recognised(self) -> bool:
        return bool(self.neutral_phrases or self.found_terms)


class Matcher:
    """Matches allergen and diet terms in free text. Built from the allergen lexicon JSON."""

    def __init__(self, lexicon: dict):
        self.allergens = list(lexicon["meta"]["allergens"]) if "meta" in lexicon else list(lexicon["terms"])
        self._terms: dict[tuple, set] = {}
        for allergen, terms in lexicon["terms"].items():
            for term in terms:
                self._terms.setdefault(_phrase(term), set()).add(allergen)
        self._nonveg = {_phrase(t) for t in lexicon["diet_terms"]["non_vegetarian"]}
        self._honey = {_phrase(t) for t in lexicon["diet_terms"]["honey"]}
        self._neutral = {_phrase(p): None for p in lexicon["neutral_phrases"] if p.strip()}
        self._phrase_allergens = {_phrase(k): set(v) for k, v in lexicon["phrase_allergens"].items()}
        self._max_len = max(len(k) for k in [*self._terms, *self._nonveg, *self._honey, *self._neutral] if k)

    def has_term(self, word: str, allergen: str) -> bool:
        """True if this single word is on the list for the allergen."""
        return allergen in self._terms.get(_phrase(word), ())

    def blank_neutral(self, tokens: list[str], keep=frozenset(), extra=frozenset()) -> tuple[list[str], list[tuple]]:
        """Replace neutral phrases (like "coconut milk") with a break marker. Returns tokens and phrases found.

        Phrases listed in keep are left in place. The validator keeps phrases that are known item names
        (for example "milk masala"), so the item's own tags are not lost. Phrases in extra are treated as neutral
        for this call only."""
        out, found, i = [], [], 0
        longest = max(self._max_len, max((len(k) for k in extra), default=0))
        while i < len(tokens):
            for length in range(min(longest, len(tokens) - i), 0, -1):
                key = tuple(tokens[i:i + length])
                if (key in self._neutral or key in extra) and key not in keep:
                    found.append(key)
                    out.append(_BREAK)
                    i += length
                    break
            else:
                out.append(tokens[i])
                i += 1
        return out, found

    def scan(self, text: str, extra_neutral=()) -> Scan:
        """Find allergen and diet words. extra_neutral lists words to ignore in this text only."""
        extra = frozenset(_phrase(p) for p in extra_neutral)
        tokens, neutral = self.blank_neutral(normalise_tokens(text), extra=extra)
        result = Scan()
        for key in neutral:
            result.neutral_phrases.append(" ".join(key))
            result.allergens |= self._phrase_allergens.get(key, set())
        for i in range(len(tokens)):
            for length in range(1, min(self._max_len, len(tokens) - i) + 1):
                key = tuple(tokens[i:i + length])
                if _BREAK in key:
                    break
                if key in self._terms:
                    result.allergens |= self._terms[key]
                    result.found_terms.append(" ".join(key))
                if key in self._nonveg:
                    result.diet = max_diet(result.diet, "non_vegetarian")
                    result.found_terms.append(" ".join(key))
                if key in self._honey:
                    result.diet = max_diet(result.diet, "vegetarian")
                    result.found_terms.append(" ".join(key))
        if "dairy" in result.allergens:
            result.diet = max_diet(result.diet, "vegetarian")
        if "egg" in result.allergens:
            result.diet = max_diet(result.diet, "eggetarian")
        if "seafood" in result.allergens:
            result.diet = max_diet(result.diet, "non_vegetarian")
        return result
