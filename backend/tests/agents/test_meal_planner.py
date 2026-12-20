import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from project_nutrition.agents import budget_notice, build_request, generate_plan, repeated_dishes
from project_nutrition.agents.meal_planner import load_prompt, system_prompt
from project_nutrition.orchestrator import StageFailed
from project_nutrition.schemas import FullWeekPlannerOutput, Plan
from project_nutrition.schemas.plan import SLOTS
from project_nutrition.services import BedrockClient, BedrockSettings, check_no_personal_data


def week(cost=100, name=lambda d, s: f"Dish {d}-{s}"):
    return [{"day": d, "slot": s, "name": name(d, s), "key_ingredients": ["rice", "toor dal", "turmeric powder"],
             "est_cost_inr": cost} for d in range(1, 8) for s in SLOTS]


# ---------------------------------------------------------------- the prompt files
def test_system_prompt_contains_the_rules_the_validator_depends_on():
    text = system_prompt()
    for must_have in ["exactly 28 meals", "NEVER write vague words", "vegetables", "spices", "asafoetida",
                      "vegan", "eggetarian", "no dish name appears more than twice", "Never understate a cost",
                      "serving_note", "Do not list salt or water"]:
        assert must_have.lower() in text.lower(), must_have


@pytest.mark.parametrize("allergen,hidden", [("nuts", "groundnut"), ("dairy", "ghee"), ("gluten", "maida"),
                                             ("soy", "soy sauce"), ("egg", "mayonnaise"), ("seafood", "fish sauce"),
                                             ("sesame", "gingelly oil")])
def test_system_prompt_names_hidden_sources_for_each_allergen(allergen, hidden):
    text = system_prompt().lower()
    assert allergen in text and hidden in text


def test_system_prompt_has_no_email_and_gives_no_medical_advice():
    text = system_prompt()
    check_no_personal_data(text)
    assert "medical advice" in text.lower()


def test_prompt_files_exist_and_are_not_empty():
    for name in ("meal_planner.md", "meal_planner_request.md"):
        assert len(load_prompt(name).strip()) > 100


# ---------------------------------------------------------------- the request
def test_request_for_the_spike_family(profiles):
    text = build_request(profiles["south_veg_nut_allergy"])
    for expected in ["vegetarian (no meat", "South Indian", "Rs 4000 for 4 people", "about Rs 143 per person per day",
                     "- Mother: 38 years, female, allergic to nuts", "nuts (Mother)",
                     "Children in this family (Child)", "Elderly members (Grandmother)", "28 meals"]:
        assert expected in text, expected
    assert "$" not in text


def test_request_without_allergies_says_none(profiles):
    assert "Allergies that apply to EVERY dish: none" in build_request(profiles["vegan_family"])


def test_request_lists_each_allergy_with_who_has_it(profiles):
    text = build_request(profiles["north_dairy_gluten"])
    assert "dairy (Mom)" in text and "gluten (Kid)" in text
    assert "soy (Toddler)" in build_request(profiles["toddler_soy_family"])


def test_age_notes_appear_only_when_needed(profiles):
    couple = build_request(profiles["elderly_couple"])
    assert "Elderly members (Thatha, Patti)" in couple and "Children in this family" not in couple
    assert "Elderly members" not in build_request(profiles["eggetarian_family"])


def test_diet_and_region_are_described_for_every_family(profiles):
    for name, profile in profiles.items():
        text = build_request(profile)
        assert ("South Indian" if profile.region == "south_indian" else "North Indian") in text, name
        assert "$" not in text, name


def test_feedback_is_added_only_on_a_retry(profiles):
    p = profiles["south_veg_nut_allergy"]
    assert "could not be used" not in build_request(p)
    retry = build_request(p, ["Output is not valid JSON.", "Day must be at most 7."])
    assert "- Output is not valid JSON." in retry and "- Day must be at most 7." in retry


def test_no_request_contains_personal_data(profiles):
    for profile in profiles.values():
        check_no_personal_data(build_request(profile))


# ---------------------------------------------------------------- generate_plan with a fake model
class FakeResult:
    def __init__(self, output):
        self.structured_output = output
        self.metrics = type("M", (), {"accumulated_usage": {"inputTokens": 900, "outputTokens": 2300}})()


def fake_client(outcomes):
    calls, seen = [], []

    class FakeAgent:
        def __call__(self, prompt, structured_output_model=None):
            calls.append((prompt, structured_output_model))
            outcome = outcomes[min(len(calls), len(outcomes)) - 1]
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

    def agent_factory(model, system):
        seen.append((model, system))
        return FakeAgent()

    settings = BedrockSettings(region="us-east-1", planner_model_id="sonnet", fast_model_id="haiku")
    client = BedrockClient(settings, model_factory=lambda kind: kind, agent_factory=agent_factory, sleep=lambda s: None)
    return client, calls, seen


def test_generate_plan_returns_a_full_week_and_uses_the_planner_model(profiles):
    client, calls, seen = fake_client([FakeResult(FullWeekPlannerOutput.model_validate({"meals": week()}))])
    out = generate_plan(client, profiles["south_veg_nut_allergy"])
    assert len(out.meals) == 28
    assert seen[0] == ("planner", system_prompt())            # Sonnet, with the system prompt file
    assert calls[0][1] is FullWeekPlannerOutput               # the schema sent to the model
    assert "nuts (Mother)" in calls[0][0]
    assert client.usage.records[0].agent == "meal_planner" and client.usage.records[0].kind == "planner"


def test_a_failed_call_is_retried_with_the_problem_in_the_prompt(profiles):
    good = FakeResult(FullWeekPlannerOutput.model_validate({"meals": week()}))
    client, calls, _ = fake_client([RuntimeError("model glitch"), good])
    out = generate_plan(client, profiles["south_veg_nut_allergy"])
    assert len(out.meals) == 28 and len(calls) == 2
    assert "could not be used" not in calls[0][0] and "model glitch" in calls[1][0]


def test_gives_up_after_two_retries(profiles):
    client, calls, _ = fake_client([RuntimeError("down")])
    with pytest.raises(StageFailed):
        generate_plan(client, profiles["south_veg_nut_allergy"])
    assert len(calls) == 3


# ---------------------------------------------------------------- budget and repeats
def test_budget_notice(profiles):
    p = profiles["south_veg_nut_allergy"]  # budget 4000
    cheap = Plan.model_validate({"meals": week(cost=100)})   # 2800
    exact = Plan.model_validate({"meals": week(cost=4000 / 28)})
    dear = Plan.model_validate({"meals": week(cost=200)})    # 5600
    assert budget_notice(cheap, p) is None
    assert budget_notice(exact, p) is None
    note = budget_notice(dear, p)
    assert "Rs 5600" in note and "Rs 4000" in note and "estimates" in note


def test_repeated_dishes_are_reported():
    plan = Plan.model_validate({"meals": week(name=lambda d, s: "Idli" if s == "breakfast" else f"Dish {d}-{s}")})
    assert repeated_dishes(plan) == {"idli": 7}
    assert repeated_dishes(plan, limit=7) == {}
    ok = Plan.model_validate({"meals": week()})
    assert repeated_dishes(ok) == {}


# ---------------------------------------------------------------- rules added from the validator's data
def test_request_lists_forbidden_words_and_risky_items(profiles):
    from project_nutrition.validators import default_validator
    text = build_request(profiles["south_veg_nut_allergy"], None, default_validator())
    assert "must NOT appear" in text and "cashew" in text and "groundnut" in text
    assert "chicken" in text and "egg" in text                 # vegetarian family: meat and egg words
    assert "Garam masala" in text                              # may hide nuts
    assert "$" not in text


def test_vegan_request_forbids_dairy_words(profiles):
    from project_nutrition.validators import default_validator
    text = build_request(profiles["vegan_family"], None, default_validator())
    for word in ["curd", "raita", "paneer", "ghee", "honey", "egg", "chicken"]:
        assert word in text.lower(), word


def test_non_vegetarian_family_without_matching_allergies_gets_few_rules(profiles):
    from project_nutrition.validators import default_validator
    v = default_validator()
    assert v.forbidden_words(profiles["large_multi_allergy"]) != []   # has allergies
    from project_nutrition.schemas import FamilyProfile
    none = FamilyProfile.model_validate(dict(members=[dict(label="A", age=30, gender="male", allergies=[])],
                                             diet="non_vegetarian", region="north_indian", weekly_budget_inr=3000))
    assert v.forbidden_words(none) == [] and v.risky_items(none) == []
    assert "must NOT appear" not in build_request(none, None, v)


def test_forbidden_words_are_flagged_by_the_validator_too(profiles):
    """The prompt and the validator share one lexicon, so every forbidden word must really be caught."""
    from project_nutrition.validators import default_validator
    v = default_validator()
    for name in ("south_veg_nut_allergy", "north_dairy_gluten", "vegan_family", "large_multi_allergy"):
        profile = profiles[name]
        missed = [w for w in v.forbidden_words(profile)
                  if v.check_text(w, profile, "t", ingredient=False).safe]
        assert missed == [], (name, missed)


def test_generate_plan_sends_the_rules_to_the_model(profiles):
    client, calls, _ = fake_client([FakeResult(FullWeekPlannerOutput.model_validate({"meals": week()}))])
    generate_plan(client, profiles["south_veg_nut_allergy"])
    assert "must NOT appear" in calls[0][0] and "Garam masala" in calls[0][0]
