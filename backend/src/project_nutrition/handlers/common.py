"""Conversions shared by the API and the worker."""
from project_nutrition.orchestrator.pipeline import PipelineResult
from project_nutrition.schemas.saved import SavedPlan


def saved_to_result(saved: SavedPlan) -> PipelineResult:
    """A saved plan as the object the editing functions work on."""
    return PipelineResult(plan=saved.plan, shopping_list=saved.shopping_list, recipes=list(saved.recipes),
                          ingredients=list(saved.ingredients), notices=list(saved.plan.notices), complete=saved.complete,
                          job_id=saved.job_id)


def result_to_saved(base: SavedPlan, result: PipelineResult, job_id: str) -> SavedPlan:
    """The saved plan after an edit. Keeps the profile copy; the database sets the ID and times."""
    return base.model_copy(update={"plan": result.plan, "shopping_list": result.shopping_list, "recipes": list(result.recipes),
                                   "ingredients": list(result.ingredients), "complete": result.complete, "job_id": job_id})
