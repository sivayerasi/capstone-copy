"""Plain-language error messages (NFR-USE-03, FR-PRO-07).

Each message says what went wrong and what the user can do next.
"""
from pydantic import ValidationError

FIELD_NAMES = {
    "members": "Family members",
    "label": "Name or label",
    "age": "Age",
    "gender": "Gender",
    "allergies": "Allergies",
    "diet": "Diet",
    "region": "Regional style",
    "weekly_budget_inr": "Weekly budget",
    "name": "Name",
}


def _where(loc) -> str:
    parts = []
    i = 0
    loc = list(loc)
    while i < len(loc):
        part = loc[i]
        if part == "members" and i + 1 < len(loc) and isinstance(loc[i + 1], int):
            parts.append(f"Member {loc[i + 1] + 1}")
            i += 2
            continue
        if isinstance(part, int):
            parts.append(f"item {part + 1}")
        else:
            parts.append(FIELD_NAMES.get(str(part), str(part).replace("_", " ")))
        i += 1
    return " > ".join(parts) if parts else "Input"


def _num(value):
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _what(err) -> str:
    kind, ctx = err["type"], err.get("ctx", {})
    if kind == "missing":
        return "is required. Please fill it in."
    if kind == "extra_forbidden":
        return "is not accepted. Please remove it."
    if kind == "greater_than_equal":
        return f"must be at least {_num(ctx.get('ge'))}."
    if kind == "less_than_equal":
        return f"must be at most {_num(ctx.get('le'))}."
    if kind == "greater_than":
        return f"must be more than {_num(ctx.get('gt'))}."
    if kind == "less_than":
        return f"must be less than {_num(ctx.get('lt'))}."
    if kind == "literal_error":
        return f"must be one of: {ctx.get('expected')}."
    if kind == "string_pattern_mismatch":
        return "can use only letters, numbers, spaces and . ' - characters."
    if kind == "string_too_short":
        return "cannot be empty."
    if kind == "string_too_long":
        return f"is too long (at most {ctx.get('max_length')} characters)."
    if kind == "too_short":
        return f"needs at least {ctx.get('min_length')} item(s)."
    if kind == "too_long":
        return f"can have at most {ctx.get('max_length')} item(s)."
    if kind in ("int_parsing", "int_from_float", "float_parsing"):
        return "must be a number."
    if kind == "value_error":
        return err["msg"].replace("Value error, ", "") + "."
    return err["msg"] + "."


def friendly_errors(exc: ValidationError) -> list[str]:
    """Turn a pydantic error into short sentences a user can act on."""
    return [f"{_where(e['loc'])} {_what(e)}" for e in exc.errors()]
