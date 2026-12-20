"""Recipe agent (FR-REC-01 to FR-REC-06, NFR-PER-04, NFR-REL-02).

The Haiku model writes steps, times and tips for groups of about 4 dishes per call. It does NOT write the ingredient
list. Code puts in the amounts from the Ingredient agent, so a recipe and the shopping list always agree (FR-REC-03).

    plan_recipes(client, profile, dishes)  ->  RecipeResult

Every recipe, including each step and tip, goes through the safety workflow: unsafe recipes are sent back for a fix
(up to 2 attempts) and dropped if they stay unsafe. Groups run a few at a time. If one group fails completely, the
others are not affected and the dishes of the failed group are reported (NFR-REL-02).

Prompt files (NFR-MNT-01):
    prompts/recipe.md, recipe_request.md, recipe_fix.md, recipe_fix_request.md
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from string import Template
from typing import Optional

from project_nutrition.agents.common import (
    DIET_TEXT, REGION_TEXT, describe_ages, describe_allergies, describe_feedback, describe_members, describe_rules,
    load_prompt)
from project_nutrition.orchestrator.safety_workflow import Event, StageFailed, guard_recipes, produce_valid
from project_nutrition.schemas.parsing import AgentOutputError, parse_agent_output
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.recipe import Recipe, RecipeBatchDraft, RecipeBatchOutput
from project_nutrition.schemas.shopping_list import DishIngredients
from project_nutrition.validators.safety_validator import SafetyValidator, default_validator

AGENT_NAME = "recipe"
FIX_AGENT_NAME = "recipe_fix"
KIND = "fast"          # Haiku (ADR-0004)
BATCH_SIZE = 4         # dishes per call. Keeps a week to about 6 calls, under the Bedrock request limit (ADR-0006)
MAX_WORKERS = 3        # groups running at the same time


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


def system_prompt() -> str:
    return load_prompt("recipe.md")


def fix_system_prompt() -> str:
    return system_prompt() + "\n" + load_prompt("recipe_fix.md")


def format_amounts(dish: DishIngredients) -> str:
    return ", ".join(f"{i.name} {i.quantity:g} {i.unit}" for i in dish.ingredients)


def chunks(items: list, size: int = BATCH_SIZE) -> list:
    return [items[i:i + size] for i in range(0, len(items), size)]


def build_request(profile: FamilyProfile, batch: list, feedback: Optional[list] = None,
                  validator: Optional[SafetyValidator] = None) -> str:
    servings = len(profile.members)
    return Template(load_prompt("recipe_request.md")).substitute(
        diet=DIET_TEXT[profile.diet], region=REGION_TEXT[profile.region], servings=servings,
        members=describe_members(profile), allergies=describe_allergies(profile), age_notes=describe_ages(profile),
        rules=describe_rules(profile, validator),
        dishes="\n".join(f"- {d.dish_name}: {format_amounts(d)}" for d in batch),
        feedback=describe_feedback(feedback), n=len(batch))


def assemble(draft, dish: DishIngredients, servings: int) -> Recipe:
    """A full recipe: the model's steps, times and tips, with the ingredient amounts taken from the Ingredient agent."""
    return Recipe(dish_name=dish.dish_name, ingredients=dish.ingredients, steps=draft.steps, prep_min=draft.prep_min,
                  cook_min=draft.cook_min, servings=servings, tips=draft.tips)


def check_coverage(output: RecipeBatchDraft, batch: list) -> RecipeBatchDraft:
    """Keep exactly the dishes asked for, in order. Raise AgentOutputError if a recipe is missing."""
    wanted = {_norm(d.dish_name): d.dish_name for d in batch}
    kept = {}
    for draft in output.recipes:
        key = _norm(draft.dish_name)
        if key in wanted and key not in kept:
            kept[key] = draft
    missing = [wanted[k] for k in wanted if k not in kept]
    if missing:
        problem = "Missing recipes for: " + ", ".join(missing) + ". Return one recipe for every dish."
        raise AgentOutputError("The recipes need corrections: " + problem, [problem])
    return RecipeBatchDraft(recipes=[kept[k] for k in wanted])


def generate_batch(client, profile: FamilyProfile, batch: list, validator: SafetyValidator, *,
                   log: list) -> RecipeBatchDraft:
    """One Haiku call for one group of dishes. A failed call or a bad reply is retried up to 2 times."""
    def produce(feedback):
        raw = client.run(AGENT_NAME, KIND, system_prompt(), build_request(profile, batch, feedback, validator),
                         RecipeBatchDraft)
        return check_coverage(parse_agent_output(RecipeBatchDraft, raw), batch).model_dump()

    return produce_valid(AGENT_NAME, produce, RecipeBatchDraft, log=log)


# ---------------------------------------------------------------------------------------------- fixing
def build_fix_request(profile: FamilyProfile, requests: list, validator: Optional[SafetyValidator] = None) -> str:
    recipes = "\n".join(
        f"- {r.item.dish_name}. Steps: " + " ".join(f"{n}. {s}" for n, s in enumerate(r.item.steps, 1))
        + (f" Tips: {' '.join(r.item.tips)}" if r.item.tips else "") + f" Problems: {' '.join(r.reasons)}"
        for r in requests)
    return Template(load_prompt("recipe_fix_request.md")).substitute(
        diet=DIET_TEXT[profile.diet], region=REGION_TEXT[profile.region], servings=len(profile.members),
        allergies=describe_allergies(profile), rules=describe_rules(profile, validator), recipes=recipes)


def make_fixer(client, profile: FamilyProfile, validator: SafetyValidator, by_name: dict):
    """fix(requests) for the safety workflow. The model returns drafts, and code adds the ingredient amounts back."""
    servings = len(profile.members)

    def fix(requests: list):
        raw = client.run(FIX_AGENT_NAME, KIND, fix_system_prompt(), build_fix_request(profile, requests, validator),
                         RecipeBatchDraft)
        drafts = parse_agent_output(RecipeBatchDraft, raw).recipes
        recipes = [assemble(d, by_name[_norm(d.dish_name)], servings).model_dump()
                   for d in drafts if _norm(d.dish_name) in by_name]
        return {"recipes": recipes}

    return fix


# ---------------------------------------------------------------------------------------------- the whole step
@dataclass
class RecipeResult:
    recipes: list                                  # safe recipes, in dish order
    failed: list = field(default_factory=list)     # dishes whose group failed after all retries
    dropped: list = field(default_factory=list)    # dishes whose recipe could not be made safe
    notices: list = field(default_factory=list)
    log: list = field(default_factory=list)
    initially_unsafe: int = 0
    fix_calls: int = 0
    calls: int = 0                                 # groups sent to the model

    @property
    def missing(self) -> list:
        """Dishes that have no recipe. The pipeline decides what to show for them."""
        return self.failed + self.dropped


@dataclass
class _BatchOutcome:
    recipes: list
    failed: list
    dropped: list
    notices: list
    log: list
    initially_unsafe: int


def _run_batch(client, profile, batch, validator) -> _BatchOutcome:
    log: list = []
    by_name = {_norm(d.dish_name): d for d in batch}
    try:
        drafts = generate_batch(client, profile, batch, validator, log=log)
    except StageFailed as exc:
        log.append(Event(AGENT_NAME, "group_failed", 0, "; ".join(exc.problems[-1:])))
        return _BatchOutcome([], [d.dish_name for d in batch], [], [
            "We could not write the recipes for: " + ", ".join(d.dish_name for d in batch) + "."], log, 0)
    servings = len(profile.members)
    full = [assemble(d, by_name[_norm(d.dish_name)], servings) for d in drafts.recipes]
    unsafe = sum(1 for r in full if not validator.check_recipe(r, profile).safe)
    outcome = guard_recipes(RecipeBatchOutput(recipes=full), profile, validator,
                            make_fixer(client, profile, validator, by_name), log=log)
    dropped = [d.label.replace("the recipe for ", "").strip("'") for d in outcome.dropped]
    return _BatchOutcome(outcome.items, [], dropped, outcome.notices, log, unsafe)


def plan_recipes(client, profile: FamilyProfile, dishes: list, validator: Optional[SafetyValidator] = None, *,
                 log: Optional[list] = None, batch_size: int = BATCH_SIZE, max_workers: int = MAX_WORKERS) -> RecipeResult:
    """Recipes for every dish. Groups of `batch_size` dishes run `max_workers` at a time."""
    validator = validator or default_validator()
    batches = chunks(list(dishes), batch_size)
    if max_workers <= 1 or len(batches) <= 1:
        outcomes = [_run_batch(client, profile, b, validator) for b in batches]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            outcomes = list(pool.map(lambda b: _run_batch(client, profile, b, validator), batches))
    result = RecipeResult(recipes=[], calls=len(batches))
    for o in outcomes:                                  # merged in group order, so the result is always the same order
        result.recipes += o.recipes
        result.failed += o.failed
        result.dropped += o.dropped
        result.notices += o.notices
        result.initially_unsafe += o.initially_unsafe
        result.log += o.log
    result.fix_calls = sum(1 for e in result.log if e.kind == "fix_requested")
    if log is not None:
        log.extend(result.log)
    return result
