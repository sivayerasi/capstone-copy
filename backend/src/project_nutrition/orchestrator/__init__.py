"""The orchestrator: the safety workflow (used by every agent) and the pipeline (which uses every agent).

The pipeline names are loaded on first use. Importing them here directly would be a circular import,
because the agents import the safety workflow from this package.
"""
from project_nutrition.orchestrator.safety_workflow import (
    Dropped, Event, FixRequest, GuardOutcome, StageFailed, guard_ingredients, guard_items, guard_meal_plan,
    guard_recipes, produce_valid, run_meal_planner)

_PIPELINE_NAMES = {"PipelineFailed", "PipelineResult", "ProgressEvent", "run_pipeline"}
_EDITING_NAMES = {"EditError", "EditFailed", "EditResult", "regenerate_all", "regenerate_day", "regenerate_unlocked",
                  "set_locks", "swap_meal"}

__all__ = ["Dropped", "Event", "FixRequest", "GuardOutcome", "StageFailed", "guard_ingredients", "guard_items",
           "guard_meal_plan", "guard_recipes", "produce_valid", "run_meal_planner", *sorted(_PIPELINE_NAMES), *sorted(_EDITING_NAMES)]


def __getattr__(name):
    if name in _PIPELINE_NAMES:
        from project_nutrition.orchestrator import pipeline
        return getattr(pipeline, name)
    if name in _EDITING_NAMES:
        from project_nutrition.orchestrator import editing
        return getattr(editing, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
