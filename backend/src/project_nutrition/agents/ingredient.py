"""Ingredient agent (FR-ING-01, FR-ING-02, FR-ING-08).

For every distinct dish in the safe plan, the Haiku model gives the amount of each ingredient needed for ONE meal of
that dish for the whole family. Code later multiplies by how often the dish appears and adds everything up
(shopping list builder, Task 11), and the Recipe agent cooks from the same amounts (Task 12), so the two always match.

    plan_ingredients(client, profile, plan)  ->  IngredientResult

The output goes through the safety workflow: unsafe dishes are sent back for a fix (up to 2 attempts) and dropped if
they stay unsafe. The pipeline (Task 13) then removes meals that use a dropped dish.

Prompt files (NFR-MNT-01):
    prompts/ingredient.md              standing rules
    prompts/ingredient_request.md      per-family request
    prompts/ingredient_fix.md          fix mode, added to the standing rules
    prompts/ingredient_fix_request.md  per-fix request
"""
from dataclasses import dataclass, field
from string import Template
from typing import Optional

from project_nutrition.agents.common import (
    DIET_TEXT, REGION_TEXT, describe_allergies, describe_feedback, describe_members, describe_rules, load_prompt,
    portion_units)
from project_nutrition.orchestrator.safety_workflow import GuardOutcome, guard_ingredients, produce_valid
from project_nutrition.schemas.parsing import AgentOutputError, parse_agent_output
from project_nutrition.schemas.plan import MealPlannerOutput
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.shopping_list import DishIngredients, IngredientAgentOutput
from project_nutrition.validators.safety_validator import SafetyValidator, default_validator

AGENT_NAME = "ingredient"
FIX_AGENT_NAME = "ingredient_fix"
KIND = "fast"  # Haiku (ADR-0004)

# Rough weight limit for one dish for one adult portion, in kg. A catch for obviously wrong numbers, not a target.
MAX_KG_PER_PORTION = 1.2
_TO_KG = {"kg": 1.0, "gram": 0.001, "litre": 1.0, "ml": 0.001}  # piece, bunch and dozen cannot be weighed


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


@dataclass(frozen=True)
class DishRequest:
    name: str
    key_ingredients: tuple
    times: int  # how many meals in the week use this dish


def dishes_from_plan(plan: MealPlannerOutput) -> list[DishRequest]:
    """The distinct dishes of a plan, in order of first use, with how often each appears."""
    order, first, counts = [], {}, {}
    for meal in plan.meals:
        key = _norm(meal.name)
        if key not in first:
            order.append(key)
            first[key] = meal
        counts[key] = counts.get(key, 0) + 1
    return [DishRequest(first[k].name, tuple(first[k].key_ingredients), counts[k]) for k in order]


def system_prompt() -> str:
    return load_prompt("ingredient.md")


def fix_system_prompt() -> str:
    return system_prompt() + "\n" + load_prompt("ingredient_fix.md")


def describe_dishes(dishes: list) -> str:
    return "\n".join(f"- {d.name}: main ingredients: {', '.join(d.key_ingredients)}" for d in dishes)


def build_request(profile: FamilyProfile, dishes: list, feedback: Optional[list] = None,
                  validator: Optional[SafetyValidator] = None) -> str:
    return Template(load_prompt("ingredient_request.md")).substitute(
        diet=DIET_TEXT[profile.diet], region=REGION_TEXT[profile.region], count=len(profile.members),
        portions=f"{portion_units(profile):g}", members=describe_members(profile),
        allergies=describe_allergies(profile), rules=describe_rules(profile, validator),
        dishes=describe_dishes(dishes), feedback=describe_feedback(feedback), n=len(dishes))


# ---------------------------------------------------------------------------------------------- checking the reply
def dish_weight_kg(dish: DishIngredients) -> float:
    """Total weight of the ingredients that can be weighed. Pieces, bunches and dozens are not counted."""
    return sum(i.quantity * _TO_KG[i.unit] for i in dish.ingredients if i.unit in _TO_KG)


def check_output(output: IngredientAgentOutput, dishes: list, portions: float) -> IngredientAgentOutput:
    """Keep exactly the dishes that were asked for. Raise AgentOutputError if one is missing or looks wrong.

    Extra dishes are dropped, repeated dishes keep their first entry. Raising makes the caller retry with the problem
    as feedback."""
    wanted = {_norm(d.name): d.name for d in dishes}
    kept, problems = {}, []
    for dish in output.dishes:
        key = _norm(dish.dish_name)
        if key in wanted and key not in kept:
            kept[key] = dish
    missing = [wanted[k] for k in wanted if k not in kept]
    if missing:
        problems.append("Missing dishes: " + ", ".join(missing) + ". Return one entry for every dish.")
    limit = MAX_KG_PER_PORTION * portions
    for key, dish in kept.items():
        weight = dish_weight_kg(dish)
        if weight > limit:
            problems.append(f"The amounts for '{dish.dish_name}' add up to {weight:.1f} kg, which is too much for "
                            f"one meal for this family (about {limit:.1f} kg at most). Check the units.")
    if problems:
        raise AgentOutputError("The ingredient list needs corrections: " + " ".join(problems), problems)
    return IngredientAgentOutput(dishes=[kept[k] for k in wanted])


def generate_ingredients(client, profile: FamilyProfile, dishes: list, validator: Optional[SafetyValidator] = None, *,
                         log: Optional[list] = None) -> IngredientAgentOutput:
    """One Haiku call for all dishes. A failed call, a bad reply or wrong amounts are retried up to 2 times."""
    log = [] if log is None else log
    validator = validator or default_validator()
    portions = portion_units(profile)

    def produce(feedback):
        raw = client.run(AGENT_NAME, KIND, system_prompt(), build_request(profile, dishes, feedback, validator),
                         IngredientAgentOutput)
        return check_output(parse_agent_output(IngredientAgentOutput, raw), dishes, portions).model_dump()

    return produce_valid(AGENT_NAME, produce, IngredientAgentOutput, log=log)


# ---------------------------------------------------------------------------------------------- fix and plan_ingredients
def build_fix_request(profile: FamilyProfile, requests: list, validator: Optional[SafetyValidator] = None) -> str:
    dishes = "\n".join(
        f"- {r.item.dish_name}: "
        + ", ".join(f"{i.name} {i.quantity:g} {i.unit}" for i in r.item.ingredients)
        + f". Problems: {' '.join(r.reasons)}" for r in requests)
    return Template(load_prompt("ingredient_fix_request.md")).substitute(
        diet=DIET_TEXT[profile.diet], region=REGION_TEXT[profile.region], count=len(profile.members),
        portions=f"{portion_units(profile):g}", allergies=describe_allergies(profile),
        rules=describe_rules(profile, validator), dishes=dishes)


def make_fixer(client, profile: FamilyProfile, validator: SafetyValidator):
    def fix(requests: list):
        return client.run(FIX_AGENT_NAME, KIND, fix_system_prompt(), build_fix_request(profile, requests, validator),
                          IngredientAgentOutput)
    return fix


@dataclass
class IngredientResult:
    dishes: list                      # safe DishIngredients, in plan order
    times: dict                       # normalised dish name -> number of meals that use it
    outcome: GuardOutcome             # dropped dishes and notices
    log: list = field(default_factory=list)
    initially_unsafe: int = 0
    fix_calls: int = 0

    @property
    def dropped_names(self) -> list:
        """Names of dishes that had to be left out. The pipeline removes the meals that use them."""
        return [d.label.strip("'") for d in self.outcome.dropped]


def plan_ingredients(client, profile: FamilyProfile, plan: MealPlannerOutput,
                     validator: Optional[SafetyValidator] = None, *, log: Optional[list] = None) -> IngredientResult:
    """Per-dish amounts for every distinct dish of a (safe) plan, with unsafe dishes fixed or dropped."""
    log = [] if log is None else log
    validator = validator or default_validator()
    dishes = dishes_from_plan(plan)
    output = generate_ingredients(client, profile, dishes, validator, log=log)
    initially_unsafe = sum(1 for d in output.dishes if not validator.check_dish_ingredients(d, profile).safe)
    outcome = guard_ingredients(output, profile, validator, make_fixer(client, profile, validator), log=log)
    return IngredientResult(
        dishes=outcome.items, times={_norm(d.name): d.times for d in dishes}, outcome=outcome, log=log,
        initially_unsafe=initially_unsafe, fix_calls=sum(1 for e in log if e.kind == "fix_requested" and e.stage == "ingredient"))
