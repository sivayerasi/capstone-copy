"""The pipeline: one function that makes a whole plan (ADR-0005, ADR-0006).

    run_pipeline(client, profile)  ->  PipelineResult

Order, with the safety check after every agent (FR-SAF-01):
    1. planning      Meal Planner (Sonnet)          28 meals, fix or drop unsafe ones
    2. ingredients   Ingredient agent (Haiku)       amounts per dish, fix or drop unsafe ones
    3. shopping list plain code                     adds up, converts, prices, checks the budget
    4. recipes       Recipe agent (Haiku)           groups of 4 dishes, a few at a time

What happens when something goes wrong:
- A dish whose ingredients cannot be made safe is removed from the plan, the shopping list and the recipes, and the
  user gets a notice.
- A recipe that cannot be written or made safe is reported, and the rest of the plan is kept (NFR-REL-02).
- If planning or the ingredient stage fails completely, or no safe meal is left, PipelineFailed is raised
  (NFR-REL-01). The caller shows a clear error and lets the user try again.

The budget notice comes from the shopping list, which uses real prices. The planner's own cost guess is not used.
Progress events (stage, status, percent) are sent to an optional callback, for the "building your plan" screen.
"""
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from project_nutrition.agents.ingredient import plan_ingredients
from project_nutrition.agents.meal_planner import plan_week
from project_nutrition.agents.recipe import MAX_WORKERS, plan_recipes
from project_nutrition.orchestrator.run_log import RunLogWriter, new_job_id, save_run_log
from project_nutrition.orchestrator.safety_workflow import Event, StageFailed
from project_nutrition.schemas.plan import Plan
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.shopping_list import ShoppingList
from project_nutrition.services.usage import UsageTracker
from project_nutrition.shopping.builder import build_shopping_list
from project_nutrition.shopping.catalog import PriceCatalog
from project_nutrition.validators.safety_validator import SafetyValidator, default_validator

# stage -> percent done when the stage starts
STAGE_START = {"planning": 0, "ingredients": 35, "shopping_list": 50, "recipes": 55, "done": 100}
STAGE_LABEL = {"planning": "Planning the week's meals", "ingredients": "Working out the ingredients",
               "shopping_list": "Building the shopping list", "recipes": "Writing the recipes", "done": "Your plan is ready"}


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


class PipelineFailed(RuntimeError):
    """The plan could not be made. The message says which step failed. Events and notices are kept for the run log."""

    def __init__(self, stage: str, message: str, events: list, notices: list):
        super().__init__(message)
        self.stage, self.events, self.notices = stage, events, notices


@dataclass(frozen=True)
class ProgressEvent:
    stage: str
    status: str        # "started", "finished" or "failed"
    percent: int
    message: str


@dataclass
class PipelineResult:
    plan: Plan                     # the meals that are left, with all notices
    shopping_list: ShoppingList
    recipes: list
    ingredients: list              # amounts per dish (kept so an edit can re-run only part of the plan)
    notices: list
    complete: bool                 # all 28 meals and a recipe for every dish
    events: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    job_id: str = ""


def _remove_meals(plan: Plan, dish_names: list) -> Plan:
    names = {_norm(n) for n in dish_names}
    kept = [m for m in plan.meals if _norm(m.name) not in names]
    return plan.model_copy(update={"meals": kept})


def run_pipeline(client, profile: FamilyProfile, *, validator: Optional[SafetyValidator] = None,
                 catalog: Optional[PriceCatalog] = None, progress: Optional[Callable[[ProgressEvent], None]] = None,
                 max_workers: int = MAX_WORKERS, clock: Callable[[], float] = time.perf_counter,
                 run_log: Optional[RunLogWriter] = None, job_id: Optional[str] = None) -> PipelineResult:
    """Make a whole plan. If a run_log writer is given, the run is saved to it, also when the run fails (NFR-REL-03)."""
    validator = validator or default_validator()
    catalog = catalog or PriceCatalog.from_file()
    job_id = job_id or new_job_id()
    events: list = []
    notices: list = []
    usage_start = len(client.usage.records)
    started = time.time()

    def save(calls, status, error=None, stats=None):
        usage = UsageTracker.from_records(client.usage.records[usage_start:]).summary()
        save_run_log(run_log, job_id, calls, events, status=status, started=started, usage=usage, error=error, stats=stats)

    with client.record_calls() as calls:
        try:
            result = _execute(client, profile, validator, catalog, progress, max_workers, clock, events, notices)
        except PipelineFailed as exc:
            save(calls, "failed", error=str(exc))
            raise
        except Exception as exc:
            save(calls, "error", error=f"{type(exc).__name__}: {exc}")
            raise
        save(calls, "complete" if result.complete else "partial", stats=result.stats)
    result.job_id = job_id
    return result


def _execute(client, profile, validator, catalog, progress, max_workers, clock, events: list, notices: list):
    timings: dict = {}
    usage_start = len(client.usage.records)
    started = clock()

    def report(stage: str, status: str, message: Optional[str] = None) -> None:
        if progress is None:
            return
        percent = STAGE_START["done"] if stage == "done" else STAGE_START[stage]
        try:
            progress(ProgressEvent(stage, status, percent, message or STAGE_LABEL[stage]))
        except Exception as exc:  # a broken progress display must never break the plan
            events.append(Event("pipeline", "progress_failed", 0, f"{type(exc).__name__}: {exc}"))

    def fail(stage: str, message: str, cause: Optional[Exception] = None) -> PipelineFailed:
        report(stage, "failed", message)
        error = PipelineFailed(stage, message, events, notices)
        error.__cause__ = cause
        return error

    def stage_start(stage: str) -> float:
        report(stage, "started")
        return clock()

    def stage_end(stage: str, began: float) -> None:
        timings[stage] = round(clock() - began, 3)
        report(stage, "finished")

    # ---- 1. planning
    t = stage_start("planning")
    try:
        week = plan_week(client, profile, validator, log=events, add_budget_notice=False)
    except StageFailed as exc:
        raise fail("planning", f"We could not plan the week's meals. {exc}", exc)
    plan = week.plan.model_copy(update={"notices": []})
    notices += week.plan.notices
    stage_end("planning", t)

    # ---- 2. ingredients
    t = stage_start("ingredients")
    try:
        ing = plan_ingredients(client, profile, plan, validator, log=events)
    except StageFailed as exc:
        raise fail("ingredients", f"We could not work out the ingredients. {exc}", exc)
    notices += ing.outcome.notices
    if ing.dropped_names:
        plan = _remove_meals(plan, ing.dropped_names)
    covered = {_norm(d.dish_name) for d in ing.dishes}
    orphans = sorted({m.name for m in plan.meals if _norm(m.name) not in covered})
    if orphans:  # a meal with no ingredient entry cannot be shopped for, so it is left out
        notices.append("We left out meals we could not work out ingredients for: " + ", ".join(orphans) + ".")
        plan = _remove_meals(plan, orphans)
    if not plan.meals:
        raise fail("ingredients", "No safe meals were left after the ingredient check.")
    stage_end("ingredients", t)

    # ---- 3. shopping list
    t = stage_start("shopping_list")
    shopping = build_shopping_list(plan, ing.dishes, profile, catalog)
    notices += shopping.notices
    events.append(Event("shopping_list", "built", 0,
                        f"{len(shopping.shopping_list.items)} lines, total Rs {shopping.shopping_list.total_inr:g}, "
                        f"{len(shopping.estimated)} priced by guess, budget warning: {shopping.shopping_list.budget_warning}"))
    stage_end("shopping_list", t)

    # ---- 4. recipes (only for dishes that are still in the plan)
    t = stage_start("recipes")
    in_plan = {_norm(m.name) for m in plan.meals}
    dishes = [d for d in ing.dishes if _norm(d.dish_name) in in_plan]
    rec = plan_recipes(client, profile, dishes, validator, log=events, max_workers=max_workers)
    notices += rec.notices
    stage_end("recipes", t)

    complete = plan.is_complete and not rec.missing
    plan = plan.model_copy(update={"notices": list(notices)})
    report("done", "finished")
    tracker = UsageTracker.from_records(client.usage.records[usage_start:])
    stats = {
        "seconds": round(clock() - started, 3), "stage_seconds": timings,
        "meals_planned": len(week.plan.meals), "meals_final": len(plan.meals),
        "meals_unsafe_first_answer": week.initially_unsafe, "plan_fix_calls": week.fix_calls,
        "dishes": len(dishes), "dishes_dropped_unsafe": len(ing.dropped_names),
        "ingredient_unsafe_first_answer": ing.initially_unsafe, "ingredient_fix_calls": ing.fix_calls,
        "recipes": len(rec.recipes), "recipe_calls": rec.calls, "recipe_unsafe_first_answer": rec.initially_unsafe,
        "recipe_fix_calls": rec.fix_calls, "recipes_missing": rec.missing,
    }
    return PipelineResult(plan=plan, shopping_list=shopping.shopping_list, recipes=rec.recipes, ingredients=ing.dishes,
                          notices=list(notices), complete=complete, events=events, usage=tracker.summary(), stats=stats)
