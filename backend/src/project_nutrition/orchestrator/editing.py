"""Plan editing (FR-EDT-01 to FR-EDT-07, NFR-PER-02, NFR-CST-03).

    swap_meal(client, profile, current, day, slot)       one meal
    regenerate_day(client, profile, current, day)        the unlocked meals of one day
    regenerate_unlocked(client, profile, current)        everything except the locked meals
    regenerate_all(client, profile)                      a completely new plan (no locks)
    set_locks(current, [(day, slot), ...])               mark meals as locked (no model call)

`current` is the result of run_pipeline or of an earlier edit. Edits never change `current`; they return a new
result, so a failed edit leaves the user's plan as it was.

How an edit works (one engine for all of them):
1. The planner (Sonnet) proposes a different dish for each meal to replace, one call.
2. Each new meal goes through the safety check (fix up to 2 times). If no safe dish is found, the OLD meal is kept
   and the user gets a notice.
3. Only dishes that are new need work. The Ingredient agent and the Recipe agent run for those dishes only
   (NFR-CST-03). Dishes already in the plan reuse their amounts and recipes.
4. Dishes that no meal uses any more are removed, and the shopping list is rebuilt by code from the final plan.
5. Locked meals are never touched (FR-EDT-07), and the whole final plan is checked again (FR-EDT-06).
"""
import time
from dataclasses import dataclass, field, replace
from string import Template
from typing import Iterable, Optional

from project_nutrition.agents.common import (
    DIET_TEXT, REGION_TEXT, describe_ages, describe_allergies, describe_feedback, describe_members, describe_rules,
    load_prompt)
from project_nutrition.agents.ingredient import plan_ingredients
from project_nutrition.agents.meal_planner import make_fixer as make_plan_fixer
from project_nutrition.agents.meal_planner import system_prompt as planner_system_prompt
from project_nutrition.agents.recipe import MAX_WORKERS, plan_recipes
from project_nutrition.orchestrator.pipeline import PipelineResult, run_pipeline
from project_nutrition.orchestrator.run_log import RunLogWriter, new_job_id, save_run_log
from project_nutrition.orchestrator.safety_workflow import StageFailed, guard_items, produce_valid
from project_nutrition.schemas.parsing import AgentOutputError, parse_agent_output
from project_nutrition.schemas.plan import SLOTS, Meal, MealPlannerOutput
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.services.usage import UsageTracker
from project_nutrition.shopping.builder import build_shopping_list
from project_nutrition.shopping.catalog import PriceCatalog
from project_nutrition.validators.safety_validator import SafetyValidator, default_validator

AGENT_NAME = "meal_planner_replace"
SLOT_ORDER = {slot: n for n, slot in enumerate(SLOTS)}
# notices that are worked out again from the new shopping list on every edit
_RECOMPUTED = ("The estimated cost of your shopping list", "Some prices are rough guesses")


class EditError(ValueError):
    """The edit cannot be done as asked, for example the meal is locked. Nothing was changed. Say what to do next."""


class EditFailed(RuntimeError):
    """The edit could not be completed, for example the model kept failing. The plan is unchanged."""


@dataclass
class EditResult(PipelineResult):
    changed: list = field(default_factory=list)      # (day, slot) of meals that now hold a different dish
    kept_old: list = field(default_factory=list)     # (day, slot) where no safe replacement was found
    new_dishes: list = field(default_factory=list)   # dish names that needed new amounts and recipes


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


def _key(meal: Meal) -> tuple:
    return (meal.day, meal.slot)


def _label(day: int, slot: str) -> str:
    return f"Day {day} {slot}"


def _sorted(meals: Iterable[Meal]) -> list:
    return sorted(meals, key=lambda m: (m.day, SLOT_ORDER[m.slot]))


# ---------------------------------------------------------------------------------------------- locks
def set_locks(current: PipelineResult, locked: Iterable[tuple]) -> PipelineResult:
    """A copy of the result in which exactly the given (day, slot) meals are locked. No model call."""
    wanted = {(int(d), s) for d, s in locked}
    unknown = wanted - {_key(m) for m in current.plan.meals}
    if unknown:
        raise EditError("These meals are not in the plan: " + ", ".join(_label(d, s) for d, s in sorted(unknown)) + ".")
    meals = [m.model_copy(update={"locked": _key(m) in wanted}) for m in current.plan.meals]
    return replace(current, plan=current.plan.model_copy(update={"meals": meals}))


# ---------------------------------------------------------------------------------------------- the replacement call
def replace_system_prompt() -> str:
    return planner_system_prompt() + "\n" + load_prompt("meal_planner_replace.md")


def build_replace_request(profile: FamilyProfile, targets: list, others: list, feedback: Optional[list] = None,
                          validator: Optional[SafetyValidator] = None) -> str:
    """targets: [(day, slot, old Meal or None)]. others: the meals that stay."""
    lines = []
    for day, slot, old in targets:
        lines.append(f"- {_label(day, slot)}: currently {old.name}. Choose a clearly different dish." if old else
                     f"- {_label(day, slot)}: currently empty. Choose a suitable dish.")
    keeping = sorted({m.name for m in others})
    return Template(load_prompt("meal_planner_replace_request.md")).substitute(
        diet=DIET_TEXT[profile.diet], region=REGION_TEXT[profile.region], members=describe_members(profile),
        allergies=describe_allergies(profile), age_notes=describe_ages(profile),
        rules=describe_rules(profile, validator), meals="\n".join(lines), others=", ".join(keeping) or "none",
        feedback=describe_feedback(feedback))


def generate_replacements(client, profile: FamilyProfile, targets: list, others: list, validator: SafetyValidator, *,
                          log: list) -> list:
    """One Sonnet call for all meals to replace. A missing slot or an unchanged dish is sent back for a retry."""
    wanted = [(d, s) for d, s, _ in targets]
    old_name = {(d, s): _norm(old.name) for d, s, old in targets if old}

    def produce(feedback):
        raw = client.run(AGENT_NAME, "planner", replace_system_prompt(),
                         build_replace_request(profile, targets, others, feedback, validator), MealPlannerOutput)
        by_key = {(m.day, m.slot): m for m in parse_agent_output(MealPlannerOutput, raw).meals}
        problems = []
        for key in wanted:
            meal = by_key.get(key)
            if meal is None:
                problems.append(f"Missing a replacement for {_label(*key)}.")
            elif old_name.get(key) == _norm(meal.name):
                problems.append(f"{_label(*key)} must be a different dish from {meal.name}.")
        if problems:
            raise AgentOutputError("The replacements need corrections: " + " ".join(problems), problems)
        return {"meals": [by_key[k].model_copy(update={"locked": False}).model_dump() for k in wanted]}

    return produce_valid(AGENT_NAME, produce, MealPlannerOutput, log=log).meals


# ---------------------------------------------------------------------------------------------- the engine
def _replace(client, profile: FamilyProfile, current: PipelineResult, targets: list, *,
             validator: Optional[SafetyValidator], catalog: Optional[PriceCatalog], max_workers: int,
             run_log: Optional[RunLogWriter], job_id: Optional[str], what: str) -> EditResult:
    validator = validator or default_validator()
    catalog = catalog or PriceCatalog.from_file()
    job_id = job_id or new_job_id()
    events: list = []
    usage_start = len(client.usage.records)
    started = time.time()
    clock_start = time.perf_counter()

    def save(calls, status, error=None, stats=None):
        usage = UsageTracker.from_records(client.usage.records[usage_start:]).summary()
        save_run_log(run_log, job_id, calls, events, status=status, started=started, usage=usage, error=error, stats=stats)

    with client.record_calls() as calls:
        try:
            result = _do_replace(client, profile, current, targets, validator, catalog, max_workers, events, what,
                                 usage_start)
        except Exception as exc:
            save(calls, "failed", error=f"{type(exc).__name__}: {exc}")
            raise
        result.stats["seconds"] = round(time.perf_counter() - clock_start, 3)
        save(calls, "complete" if result.complete else "partial", stats=result.stats)
    result.job_id = job_id
    return result


def _do_replace(client, profile, current, targets_keys, validator, catalog, max_workers, events, what, usage_start):
    old_meals = {_key(m): m for m in current.plan.meals}
    targets = [(d, s, old_meals.get((d, s))) for d, s in targets_keys]
    target_set = set(targets_keys)
    others = [m for k, m in old_meals.items() if k not in target_set]
    notices: list = []

    # 1. a different dish for each meal (one Sonnet call)
    try:
        proposed = generate_replacements(client, profile, targets, others, validator, log=events)
    except StageFailed as exc:
        raise EditFailed(f"We could not find new meals. {exc}") from exc

    # 2. safety check, fix, and keep the old meal where nothing safe is found
    week = MealPlannerOutput(meals=[*others, *proposed])               # lets the fix call see the other dishes
    guard = guard_items(
        "meal_planner", proposed, check=lambda m: validator.check_meal(m, profile),
        fix=make_plan_fixer(client, profile, validator, week), model=MealPlannerOutput,
        extract=lambda o: o.meals, key=_key, label=lambda m: f"{_label(m.day, m.slot)} ({m.name})", log=events)
    new_by_key = {_key(m): m for m in guard.items}

    # 3. amounts and recipes only for dishes the plan has not seen before
    known = {_norm(d.dish_name): d for d in current.ingredients}
    fresh = [m for m in new_by_key.values() if _norm(m.name) not in known]
    new_dishes: list = []
    if fresh:
        try:
            ing = plan_ingredients(client, profile, MealPlannerOutput(meals=fresh), validator, log=events)
        except StageFailed as exc:
            raise EditFailed(f"We could not work out the ingredients for the new meals. {exc}") from exc
        for dish in ing.dishes:
            known[_norm(dish.dish_name)] = dish
            new_dishes.append(dish)
        dropped = {_norm(n) for n in ing.dropped_names}
        for key in [k for k, m in new_by_key.items() if _norm(m.name) in dropped]:
            del new_by_key[key]

    kept_old = []
    for d, s in targets_keys:
        if (d, s) in new_by_key:
            continue
        if (d, s) in old_meals:
            kept_old.append((d, s))
            notices.append(f"We could not find a safe new dish for {_label(d, s)}, so we kept {old_meals[(d, s)].name}.")
        else:
            notices.append(f"We could not find a safe dish for {_label(d, s)}, so it is left empty.")

    # 4. the new plan. Locked meals are copied exactly as they were.
    kept = set(kept_old)
    final = {k: m for k, m in old_meals.items() if k not in target_set or k in kept}
    final.update(new_by_key)
    plan = current.plan.model_copy(update={"meals": _sorted(final.values()), "notices": []})
    unsafe = validator.unsafe_meals(plan, profile)                      # FR-EDT-06: everything is checked again
    if unsafe:
        bad = {_key(m) for m, _ in unsafe}
        for m, _ in unsafe:
            notices.append(f"We left out {_label(m.day, m.slot)} ({m.name}) because it is no longer safe for your family.")
        plan = plan.model_copy(update={"meals": [m for m in plan.meals if _key(m) not in bad]})
        if not plan.meals:
            raise EditFailed("No safe meals were left after the edit.")
    used = []
    for meal in plan.meals:
        if _norm(meal.name) not in used:
            used.append(_norm(meal.name))
    ingredients = [known[n] for n in used if n in known]

    new_names = {_norm(d.dish_name) for d in new_dishes}
    need_recipes = [d for d in ingredients if _norm(d.dish_name) in new_names]
    rec = plan_recipes(client, profile, need_recipes, validator, log=events, max_workers=max_workers) if need_recipes else None
    notices += rec.notices if rec else []
    recipes_by_name = {_norm(r.dish_name): r for r in current.recipes}
    for r in (rec.recipes if rec else []):
        recipes_by_name[_norm(r.dish_name)] = r
    recipes = [recipes_by_name[n] for n in used if n in recipes_by_name]

    # 5. the shopping list is rebuilt by code (no model call)
    shopping = build_shopping_list(plan, ingredients, profile, catalog)
    carried = [n for n in current.notices if not n.startswith(_RECOMPUTED)]
    all_notices = carried + notices + shopping.notices
    plan = plan.model_copy(update={"notices": list(all_notices)})
    changed = [k for k in targets_keys if k in new_by_key]
    missing_recipes = [d.dish_name for d in ingredients if _norm(d.dish_name) not in recipes_by_name]
    usage = UsageTracker.from_records(client.usage.records[usage_start:]).summary()
    stats = {"edit": what, "meals_replaced": len(changed), "meals_kept_old": len(kept_old),
             "new_dishes": len(new_dishes), "recipes_missing": missing_recipes,
             "model_calls": usage["totals"]["calls"], "seconds": 0.0}
    return EditResult(plan=plan, shopping_list=shopping.shopping_list, recipes=recipes, ingredients=ingredients,
                      notices=all_notices, complete=plan.is_complete and not missing_recipes, events=events, usage=usage,
                      stats=stats, changed=changed, kept_old=kept_old, new_dishes=[d.dish_name for d in new_dishes])


# ---------------------------------------------------------------------------------------------- the edits
def swap_meal(client, profile: FamilyProfile, current: PipelineResult, day: int, slot: str, *,
              validator: Optional[SafetyValidator] = None, catalog: Optional[PriceCatalog] = None,
              max_workers: int = MAX_WORKERS, run_log: Optional[RunLogWriter] = None,
              job_id: Optional[str] = None) -> EditResult:
    """Replace one meal with a different dish (FR-EDT-01). Only that meal, its recipe and its shopping items change."""
    meal = next((m for m in current.plan.meals if _key(m) == (day, slot)), None)
    if meal is None:
        raise EditError(f"There is no meal for {_label(day, slot)} in this plan.")
    if meal.locked:
        raise EditError(f"{_label(day, slot)} is locked. Unlock it first if you want to change it.")
    return _replace(client, profile, current, [(day, slot)], validator=validator, catalog=catalog,
                    max_workers=max_workers, run_log=run_log, job_id=job_id, what="swap_meal")


def regenerate_day(client, profile: FamilyProfile, current: PipelineResult, day: int, *,
                   validator: Optional[SafetyValidator] = None, catalog: Optional[PriceCatalog] = None,
                   max_workers: int = MAX_WORKERS, run_log: Optional[RunLogWriter] = None,
                   job_id: Optional[str] = None) -> EditResult:
    """Replace the unlocked meals of one day (FR-EDT-02). Other days are not touched."""
    if not 1 <= day <= 7:
        raise EditError("The day must be from 1 to 7.")
    locked = {m.slot for m in current.plan.meals if m.day == day and m.locked}
    targets = [(day, s) for s in SLOTS if s not in locked]
    if not targets:
        raise EditError(f"All meals of day {day} are locked. Unlock some first.")
    return _replace(client, profile, current, targets, validator=validator, catalog=catalog, max_workers=max_workers,
                    run_log=run_log, job_id=job_id, what="regenerate_day")


def regenerate_unlocked(client, profile: FamilyProfile, current: PipelineResult, *,
                        validator: Optional[SafetyValidator] = None, catalog: Optional[PriceCatalog] = None,
                        max_workers: int = MAX_WORKERS, run_log: Optional[RunLogWriter] = None,
                        job_id: Optional[str] = None) -> EditResult:
    """Keep the locked meals and replace all the others (FR-EDT-03, FR-EDT-07). Empty slots are filled too."""
    locked = {_key(m) for m in current.plan.meals if m.locked}
    targets = [(d, s) for d in range(1, 8) for s in SLOTS if (d, s) not in locked]
    if not targets:
        raise EditError("Every meal is locked, so there is nothing to change. Unlock some first.")
    return _replace(client, profile, current, targets, validator=validator, catalog=catalog, max_workers=max_workers,
                    run_log=run_log, job_id=job_id, what="regenerate_unlocked")


def regenerate_all(client, profile: FamilyProfile, **kwargs) -> PipelineResult:
    """A completely new plan (FR-EDT-04). Locks do not apply. Takes the same options as run_pipeline."""
    return run_pipeline(client, profile, **kwargs)
