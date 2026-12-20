"""Worker Lambda: builds or edits one plan in the background (ADR-0007).

The API Lambda starts it with an event like:
    {"type": "generate", "user_id": "<from the login token>", "job_id": "<job already created>", "profile_id": "..."}
    {"type": "swap", ..., "plan_id": "...", "day": 2, "slot": "dinner"}
    {"type": "regenerate_day", ..., "plan_id": "...", "day": 2}
    {"type": "regenerate_unlocked", ..., "plan_id": "..."}
    {"type": "regenerate_all", ..., "plan_id": "..."}

The worker moves the job from waiting to running to done (or failed) and saves the plan. It never raises: a failure is
written to the job so the page can show it. The user sees a short safe message. Details go to the run log and the
function log. An edit never changes the saved plan unless it succeeds (FR-EDT-06).
"""
import logging
import threading

from project_nutrition.handlers.common import result_to_saved, saved_to_result
from project_nutrition.orchestrator import PipelineFailed, run_pipeline
from project_nutrition.orchestrator.editing import EditError, regenerate_day, regenerate_unlocked, swap_meal
from project_nutrition.schemas.saved import SavedPlan
from project_nutrition.services.bedrock_client import BedrockClient
from project_nutrition.services.database import Database, DatabaseError, DynamoRunLogWriter, TableNames
from project_nutrition.services.settings import BedrockSettings

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

FAILED_MESSAGE = "The plan could not be made. Please try again."
EDIT_FAILED_MESSAGE = "The change could not be made. Your plan was not changed. Please try again."
EDIT_TYPES = ("swap", "regenerate_day", "regenerate_unlocked", "regenerate_all")


def handler(event, context=None, *, database=None, client=None):
    """`database` and `client` can be given by tests. In Lambda they are made from the environment and the function role."""
    user_id, job_id = event.get("user_id"), event.get("job_id")
    if not user_id or not job_id:
        log.error("worker event without user_id or job_id")
        return {"ok": False}
    try:
        database = database or Database(TableNames.from_env())
        database.update_job(user_id, job_id, status="running", stage="starting")
    except DatabaseError as exc:
        log.exception("cannot start job %s: %s", job_id, exc)
        return {"ok": False}

    kind = event.get("type")
    failed_message = FAILED_MESSAGE if kind == "generate" else EDIT_FAILED_MESSAGE
    try:
        client = client or BedrockClient(BedrockSettings.from_env())
        run_log = DynamoRunLogWriter(database, user_id)
        if kind == "generate":
            plan_id = _generate(database, client, run_log, user_id, job_id, event)
        elif kind in EDIT_TYPES:
            plan_id = _edit(database, client, run_log, user_id, job_id, event)
        else:
            raise ValueError(f"unknown job type: {kind!r}")
        database.update_job(user_id, job_id, status="done", stage="done", plan_id=plan_id)
        log.info("job %s (%s) done: plan %s", job_id, kind, plan_id)
        return {"ok": True, "plan_id": plan_id}
    except EditError as exc:          # the message tells the user what to do, for example "unlock the meal first"
        log.warning("job %s not possible: %s", job_id, exc)
        return _fail(database, user_id, job_id, str(exc))
    except PipelineFailed as exc:
        log.error("job %s failed at %s: %s", job_id, exc.stage, exc)
        return _fail(database, user_id, job_id, failed_message)
    except Exception as exc:  # noqa: BLE001 - the job must always end in a state the page can show
        log.exception("job %s failed: %s", job_id, type(exc).__name__)
        return _fail(database, user_id, job_id, failed_message)


def _generate(database, client, run_log, user_id, job_id, event) -> str:
    profile = database.get_profile(user_id, event["profile_id"]).profile
    lock = threading.Lock()

    def progress(e):
        if e.status == "started":
            with lock:
                database.update_job(user_id, job_id, status="running", stage=e.stage)

    result = run_pipeline(client, profile, run_log=run_log, job_id=job_id, progress=progress)
    saved = database.create_plan(user_id, SavedPlan(
        job_id=job_id, complete=result.complete, profile=profile, plan=result.plan,
        shopping_list=result.shopping_list, recipes=result.recipes, ingredients=result.ingredients))
    return saved.plan_id


def _edit(database, client, run_log, user_id, job_id, event) -> str:
    kind, plan_id = event["type"], event["plan_id"]
    saved = database.get_plan(user_id, plan_id)
    profile, current = saved.profile, saved_to_result(saved)
    database.update_job(user_id, job_id, status="running", stage="editing")
    options = {"run_log": run_log, "job_id": job_id}
    if kind == "swap":
        result = swap_meal(client, profile, current, event["day"], event["slot"], **options)
    elif kind == "regenerate_day":
        result = regenerate_day(client, profile, current, event["day"], **options)
    elif kind == "regenerate_unlocked":
        result = regenerate_unlocked(client, profile, current, **options)
    else:
        result = run_pipeline(client, profile, **options)
    database.update_plan(user_id, plan_id, result_to_saved(saved, result, job_id))
    return plan_id


def _fail(database, user_id, job_id, message):
    try:
        database.update_job(user_id, job_id, status="failed", stage="failed", error=message)
    except DatabaseError:
        log.exception("could not mark job %s as failed", job_id)
    return {"ok": False}
