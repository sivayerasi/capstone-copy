"""The price catalog: finds the price-list item for an ingredient name, and holds the conversion constants."""
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from project_nutrition.shopping.units import FACTOR, unit_class as classify
from project_nutrition.validators.matching import normalise_tokens

DEFAULT_PRICES = Path(__file__).resolve().parents[1] / "data" / "price_reference.json"


@dataclass(frozen=True)
class PriceItem:
    id: str
    name: str
    category: str
    unit: str          # the unit the price is for: kg, gram, litre, piece, bunch or dozen
    price_inr: float   # per one `unit`
    piece_kg: Optional[float] = None   # kg in one piece
    bunch_kg: Optional[float] = None   # kg in one bunch
    piece_ml: Optional[float] = None   # ml of juice in one piece


class PriceCatalog:
    def __init__(self, data: dict):
        self.meta = data["meta"]
        self.items = [PriceItem(i["id"], i["name"], i["category"], i["unit"], float(i["price_inr"]),
                                i.get("piece_kg"), i.get("bunch_kg"), i.get("piece_ml")) for i in data["items"]]
        self._index: dict[tuple, list] = {}
        for raw, item in zip(data["items"], self.items):
            for name in [raw["name"], *raw["aliases"]]:
                key = tuple(normalise_tokens(name))
                if key and item not in self._index.setdefault(key, []):
                    self._index[key].append(item)
        self._max_len = max(len(k) for k in self._index)

    @classmethod
    def from_file(cls, path=DEFAULT_PRICES) -> "PriceCatalog":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def lookup(self, name: str) -> Optional[PriceItem]:
        """The item for an ingredient name, or None.

        An exact name or alias wins. Otherwise the longest known name found inside the text is used, so
        "finely chopped onion" finds onion. If two items share a name or alias, the first one in the file is used."""
        tokens = tuple(normalise_tokens(name))
        if tokens in self._index:
            return self._index[tokens][0]
        i = 0
        best = None
        while i < len(tokens):
            for length in range(min(self._max_len, len(tokens) - i), 0, -1):
                hit = self._index.get(tokens[i:i + length])
                if hit:
                    if best is None or length > best[0]:
                        best = (length, hit[0])
                    break
            i += 1
        return best[1] if best else None

    def category_median(self, category: str, unit_class: str) -> Optional[float]:
        """Typical price per base unit (kg, litre, piece or bunch) in a category. Used when a price is not known."""
        prices = [i.price_inr / FACTOR[i.unit]          # price per kg, litre, piece or bunch
                  for i in self.items if i.category == category and classify(i.unit) == unit_class]
        return statistics.median(prices) if prices else None
