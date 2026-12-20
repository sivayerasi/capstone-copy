"""Fix, retry, drop (FR-SAF-03, FR-SAF-04, FR-SAF-06, NFR-REL-01).

Two small tools, used by the pipeline after every agent:

1. produce_valid(): call an agent, check its JSON against the schema, and retry up to 2 times if the call
   fails or the output is invalid. After that it raises StageFailed so the caller can report an error.
2. guard_items(): check every item with the safety validator. Unsafe items go back to the agent for a fix,
   up to 2 attempts. Whatever is still unsafe is DROPPED and a notice is written for the user.
   An unsafe item is never returned.

Both work with any agent, real or fake: an agent is just a function that returns raw JSON text or a dict.
"""
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Hashable, Optional, Sequence, Type, TypeVar

from pydantic import BaseModel

from project_nutrition.schemas.parsing import AgentOutputError, parse_agent_output
from project_nutrition.schemas.plan import MealPlannerOutput, Plan
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.recipe import Recipe, RecipeBatchOutput
from project_nutrition.schemas.shopping_list import DishIngredients, IngredientAgentOutput
from project_nutrition.validators.safety_validator import CheckResult, SafetyValidator

MAX_FIX_ATTEMPTS = 2
MAX_FORMAT_RETRIES = 2

M = TypeVar("M", bound=BaseModel)
T = TypeVar("T")


class StageFailed(RuntimeError):
    """An agent stage could not produce usable output. The caller reports an error to the user."""

    def __init__(self, stage: str, problems: list[str]):
        super().__init__(f"{stage} failed: " + "; ".join(problems[-3:]))
        self.stage = stage
        self.problems = problems


@dataclass(frozen=True)
class Event:
    """One step of the workflow. The run log (Task 14) stores these."""

    stage: str
    kind: str  # checked, attempt_failed, fix_requested, fix_failed, fixed, still_unsafe, dropped, group_failed
    attempt: int
    detail: str
    at: float = field(default_factory=time.time)  # seconds since 1970, to put events and model calls in order


@dataclass(frozen=True)
class FixRequest:
    """One unsafe item sent back to the agent, with the reasons in plain sentences."""

    item: Any
    reasons: list
    attempt: int


@dataclass(frozen=True)
class Dropped:
    label: str
    reasons: list


@dataclass
class GuardOutcome:
    items: list  # safe items, in their original order
    dropped: list = field(default_factory=list)
    notices: list = field(default_factory=list)


def _describe(exc: Exception) -> str:
    if isinstance(exc, AgentOutputError):
        return str(exc)
    return f"{type(exc).__name__}: {exc}"


def produce_valid(stage: str, produce: Callable[[Optional[list]], Any], model: Type[M], *, log: list,
                  max_retries: int = MAX_FORMAT_RETRIES) -> M:
    """Call an agent and return validated output. Retries a failed call or invalid output up to max_retries times.

    produce(feedback) is called with None the first time. On a retry it receives the previous problems as a list
    of sentences, so the agent can correct itself.
    """
    feedback = None
    problems: list = []
    for attempt in range(1, max_retries + 2):
        try:
            return parse_agent_output(model, produce(feedback))
        except Exception as exc:  # any failure of the call or the output is retried, then reported
            message = _describe(exc)
            problems.append(message)
            feedback = [message]
            log.append(Event(stage, "attempt_failed", attempt, message))
    raise StageFailed(stage, problems)


def guard_items(stage: str, items: Sequence[T], *, check: Callable[[T], CheckResult],
                fix: Callable[[list], Any], model: Type[M], extract: Callable[[M], list],
                key: Callable[[T], Hashable], label: Callable[[T], str], log: list,
                max_fix_attempts: int = MAX_FIX_ATTEMPTS,
                is_locked: Callable[[T], bool] = lambda item: False) -> GuardOutcome:
    """Return only safe items. Unsafe ones are sent to fix() up to max_fix_attempts times, then dropped."""
    order = {}
    for n, item in enumerate(items):
        order.setdefault(key(item), n)

    safe: list = []
    pending: list = []  # (original item, current version, reasons)
    for item in items:
        result = check(item)
        if result.safe:
            safe.append(item)
        else:
            pending.append((item, item, result.reasons()))

    dropped: list = []
    notices: list = []
    log.append(Event(stage, "checked", 0, f"{len(items)} checked, {len(pending)} not safe"))

    def drop(original, reasons, why):
        dropped.append(Dropped(label(original), reasons))
        notices.append(f"We left out {label(original)} because it could not be made safe for your family's "
                       f"allergies or diet{why}.")
        log.append(Event(stage, "dropped", 0, f"{label(original)}: {'; '.join(reasons)}"))

    # Locked meals must stay exactly as they are, so they cannot be sent for a fix.
    still = []
    for original, current, reasons in pending:
        if is_locked(current):
            drop(original, reasons, " (it is locked, so it was not changed)")
        else:
            still.append((original, current, reasons))
    pending = still

    for attempt in range(1, max_fix_attempts + 1):
        if not pending:
            break
        requests = [FixRequest(current, reasons, attempt) for _, current, reasons in pending]
        log.append(Event(stage, "fix_requested", attempt,
                         " | ".join(f"{label(c)}: {' '.join(r)}" for _, c, r in pending)))
        try:
            replacements = extract(parse_agent_output(model, fix(requests)))
        except Exception as exc:  # a failed fix call counts as a used attempt
            log.append(Event(stage, "fix_failed", attempt, _describe(exc)))
            continue
        by_key = {key(r): r for r in replacements}  # only requested items are accepted back
        remaining = []
        for original, current, reasons in pending:
            replacement = by_key.get(key(original))
            if replacement is None:
                remaining.append((original, current, reasons))
                continue
            result = check(replacement)
            if result.safe:
                safe.append(replacement)
                log.append(Event(stage, "fixed", attempt, label(original)))
            else:
                remaining.append((original, replacement, result.reasons()))
                log.append(Event(stage, "still_unsafe", attempt, f"{label(original)}: {'; '.join(result.reasons())}"))
        pending = remaining

    for original, _, reasons in pending:
        drop(original, reasons, "")

    safe.sort(key=lambda i: order.get(key(i), len(order)))
    return GuardOutcome(items=safe, dropped=dropped, notices=notices)


# ---------------------------------------------------------------------------------------------- per agent
def _norm(name: str) -> str:
    return " ".join(name.lower().split())


def guard_meal_plan(output: MealPlannerOutput, profile: FamilyProfile, validator: SafetyValidator,
                    fix: Callable[[list], Any], *, log: list, max_fix_attempts: int = MAX_FIX_ATTEMPTS):
    """Return (Plan, GuardOutcome). Raises StageFailed if no safe meal is left."""
    outcome = guard_items(
        "meal_planner", output.meals, check=lambda m: validator.check_meal(m, profile), fix=fix,
        model=MealPlannerOutput, extract=lambda o: o.meals, key=lambda m: (m.day, m.slot),
        label=lambda m: f"Day {m.day} {m.slot} ({m.name})", log=log, max_fix_attempts=max_fix_attempts,
        is_locked=lambda m: m.locked)
    if not outcome.items:
        raise StageFailed("meal_planner", ["no safe meals were left after the safety check"])
    return Plan(meals=outcome.items, notices=outcome.notices), outcome


def run_meal_planner(generate: Callable[[Optional[list]], Any], fix: Callable[[list], Any], profile: FamilyProfile,
                     validator: SafetyValidator, *, log: Optional[list] = None):
    """Generate a plan, check its format, then make sure every meal in it is safe. Returns (Plan, GuardOutcome)."""
    log = [] if log is None else log
    output = produce_valid("meal_planner", generate, MealPlannerOutput, log=log)
    return guard_meal_plan(output, profile, validator, fix, log=log)


def guard_ingredients(output: IngredientAgentOutput, profile: FamilyProfile, validator: SafetyValidator,
                      fix: Callable[[list], Any], *, log: list, max_fix_attempts: int = MAX_FIX_ATTEMPTS) -> GuardOutcome:
    return guard_items(
        "ingredient", output.dishes, check=lambda d: validator.check_dish_ingredients(d, profile), fix=fix,
        model=IngredientAgentOutput, extract=lambda o: o.dishes, key=lambda d: _norm(d.dish_name),
        label=lambda d: f"'{d.dish_name}'", log=log, max_fix_attempts=max_fix_attempts)


def guard_recipes(output: RecipeBatchOutput, profile: FamilyProfile, validator: SafetyValidator,
                  fix: Callable[[list], Any], *, log: list, max_fix_attempts: int = MAX_FIX_ATTEMPTS) -> GuardOutcome:
    return guard_items(
        "recipe", output.recipes, check=lambda r: validator.check_recipe(r, profile), fix=fix,
        model=RecipeBatchOutput, extract=lambda o: o.recipes, key=lambda r: _norm(r.dish_name),
        label=lambda r: f"the recipe for '{r.dish_name}'", log=log, max_fix_attempts=max_fix_attempts)
