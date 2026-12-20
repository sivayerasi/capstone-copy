import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "src" / "project_nutrition"


@pytest.fixture(scope="session")
def families():
    return json.loads((Path(__file__).parent / "fixtures" / "families.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def price_reference():
    return json.loads((DATA / "data" / "price_reference.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def allergen_lexicon():
    return json.loads((DATA / "validators" / "allergen_lexicon.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def profiles(families):
    """Every sample family as a validated FamilyProfile, keyed by name."""
    from project_nutrition.schemas import FamilyProfile
    return {name: FamilyProfile.model_validate({k: v for k, v in data.items() if k != "description"})
            for name, data in families.items()}
