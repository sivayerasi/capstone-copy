"""Unit conversion for the shopping list.

Units the agents use:  kg, gram, litre, ml, piece, bunch, dozen.
Units are grouped into classes: mass (kg, gram), volume (litre, ml), count (piece, dozen) and bunch.
Inside a class the conversion is exact. Between classes it needs a constant from the price list:
    mass <-> piece   needs piece_kg      mass <-> bunch   needs bunch_kg      volume <-> piece   needs piece_ml
    volume <-> mass uses 1 litre = 1 kg (good enough for oil, milk and curd)
If a constant is missing, convert() returns None and the builder falls back to a category price.
"""
from typing import Optional

# size of each unit in its base unit (kg, litre, piece, bunch)
FACTOR = {"kg": 1.0, "gram": 0.001, "litre": 1.0, "ml": 0.001, "piece": 1.0, "dozen": 12.0, "bunch": 1.0}
CLASS = {"kg": "mass", "gram": "mass", "litre": "volume", "ml": "volume", "piece": "count", "dozen": "count",
         "bunch": "bunch"}


def unit_class(unit: str) -> str:
    return CLASS[unit]


def convert(quantity: float, from_unit: str, to_unit: str, item) -> Optional[float]:
    """quantity in from_unit -> the same amount in to_unit for this item. None when it cannot be done."""
    base = quantity * FACTOR[from_unit]          # in kg, litre, piece or bunch
    source, target = CLASS[from_unit], CLASS[to_unit]
    if source != target:
        converted = _cross(base, source, target, item)
        if converted is None:
            return None
        base = converted
    return base / FACTOR[to_unit]


def _cross(base: float, source: str, target: str, item) -> Optional[float]:
    pair = (source, target)
    if pair in (("mass", "volume"), ("volume", "mass")):
        return base
    if pair == ("mass", "count"):
        return base / item.piece_kg if item.piece_kg else None
    if pair == ("count", "mass"):
        return base * item.piece_kg if item.piece_kg else None
    if pair == ("mass", "bunch"):
        return base / item.bunch_kg if item.bunch_kg else None
    if pair == ("bunch", "mass"):
        return base * item.bunch_kg if item.bunch_kg else None
    if pair == ("volume", "count"):
        return base * 1000 / item.piece_ml if item.piece_ml else None
    if pair == ("count", "volume"):
        return base * item.piece_ml / 1000 if item.piece_ml else None
    return None
