"""API Lambda: the web requests (Task 20, ADR-0007, ADR-0009).

API Gateway checks the login token before this code runs. The user ID is read only from the verified token
(`requestContext.authorizer.jwt.claims.sub`). It is never read from the path, the query or the body (FR-ACC-04).

    POST   /profiles                      save a family profile
    GET    /profiles                      list my profiles
    GET    /profiles/{id}                 one profile
    PUT    /profiles/{id}                 replace a profile
    DELETE /profiles/{id}                 delete a profile
    POST   /jobs                          start a background job: make a plan, or edit one (returns 202 and a job ID)
    GET    /jobs/{id}                     job status: waiting, running, done, failed
    GET    /plans                         list my saved plans (small items)
    GET    /plans/{id}                    one saved plan with shopping list and recipes
    DELETE /plans/{id}                    delete a plan
    PUT    /plans/{id}/locks              lock or unlock meals (no model call, answers at once)

Errors are JSON: {"error": {"code": "...", "message": "...", "fields": [...]}}. The message is safe to show to the user.
Details of unexpected errors go to the function log, never to the response.
"""
import base64
import binascii
import functools
import json
import logging
import os
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from project_nutrition.orchestrator.run_log import new_job_id
from project_nutrition.schemas.errors import friendly_errors
from project_nutrition.schemas.plan import DAYS, Slot
from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.saved import SavedPlan
from project_nutrition.services.database import Database, DatabaseError, NotFoundError, TableNames

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

MAX_BODY_BYTES = 64_000
ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, fields: Optional[list] = None):
        super().__init__(message)
        self.status, self.code, self.message, self.fields = status, code, message, fields or []


# ---------------------------------------------------------------------------------------------- request bodies
class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GenerateJob(_Body):
    type: Literal["generate"]
    profile_id: str


class SwapJob(_Body):
    type: Literal["swap"]
    plan_id: str
    day: int = Field(ge=1, le=DAYS)
    slot: Slot


class RegenerateDayJob(_Body):
    type: Literal["regenerate_day"]
    plan_id: str
    day: int = Field(ge=1, le=DAYS)


class RegenerateUnlockedJob(_Body):
    type: Literal["regenerate_unlocked"]
    plan_id: str


class RegenerateAllJob(_Body):
    type: Literal["regenerate_all"]
    plan_id: str


JOB_MODELS = {m.model_fields["type"].annotation.__args__[0]: m for m in
              (GenerateJob, SwapJob, RegenerateDayJob, RegenerateUnlockedJob, RegenerateAllJob)}


class LockedMeal(_Body):
    day: int = Field(ge=1, le=DAYS)
    slot: Slot


class LocksBody(_Body):
    locked: list[LockedMeal] = Field(max_length=DAYS * 4)


# ---------------------------------------------------------------------------------------------- helpers
def _reply(status: int, body=None) -> dict:
    out = {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"}}
    if body is not None:
        out["body"] = json.dumps(body, ensure_ascii=False)
    return out


def _error(status: int, code: str, message: str, fields: Optional[list] = None) -> dict:
    return _reply(status, {"error": {"code": code, "message": message, "fields": fields or []}})


def _user_id(event: dict) -> str:
    try:
        sub = event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]
    except (KeyError, TypeError):
        sub = None
    if not isinstance(sub, str) or not sub.strip():
        raise ApiError(401, "unauthorized", "Please sign in again.")
    return sub


def _json_body(event: dict) -> dict:
    raw = event.get("body")
    if not raw:
        raise ApiError(400, "bad_request", "Send the details as JSON in the request body.")
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            raise ApiError(400, "bad_request", "The request body could not be read.") from None
    if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
        raise ApiError(413, "too_large", "The request is too large.")
    try:
        data = json.loads(raw)
    except ValueError:
        raise ApiError(400, "bad_request", "The request body is not valid JSON.") from None
    if not isinstance(data, dict):
        raise ApiError(400, "bad_request", "The request body must be a JSON object.")
    return data


def _validate(model, data):
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        messages = friendly_errors(exc)
        raise ApiError(400, "invalid_input", messages[0], messages) from None


def _id(value: str, what: str) -> str:
    """An ID in a path or body. A malformed ID cannot exist, so it is reported as not found."""
    if not isinstance(value, str) or not ID_PATTERN.match(value):
        raise ApiError(404, "not_found", f"{what} not found.")
    return value


@functools.lru_cache(maxsize=1)
def _default_database() -> Database:
    return Database(TableNames.from_env())


@functools.lru_cache(maxsize=1)
def _default_invoker():
    import boto3
    client = boto3.client("lambda")
    function_name = os.environ["WORKER_FUNCTION_NAME"]

    def invoke(payload: dict) -> None:
        client.invoke(FunctionName=function_name, InvocationType="Event", Payload=json.dumps(payload).encode("utf-8"))
    return invoke


# ---------------------------------------------------------------------------------------------- routes
class _Api:
    def __init__(self, event: dict, user_id: str, database: Database, invoker):
        self.event, self.user, self.db, self.invoke = event, user_id, database, invoker

    # profiles
    def create_profile(self):
        profile = _validate(FamilyProfile, _json_body(self.event))
        return _reply(201, self.db.create_profile(self.user, profile).model_dump(mode="json"))

    def list_profiles(self):
        return _reply(200, {"profiles": [p.model_dump(mode="json") for p in self.db.list_profiles(self.user)]})

    def get_profile(self, profile_id):
        return _reply(200, self.db.get_profile(self.user, _id(profile_id, "Profile")).model_dump(mode="json"))

    def update_profile(self, profile_id):
        profile = _validate(FamilyProfile, _json_body(self.event))
        return _reply(200, self.db.update_profile(self.user, _id(profile_id, "Profile"), profile).model_dump(mode="json"))

    def delete_profile(self, profile_id):
        self.db.delete_profile(self.user, _id(profile_id, "Profile"))
        return _reply(200, {"deleted": True})

    # jobs
    def start_job(self):
        data = _json_body(self.event)
        model = JOB_MODELS.get(data.get("type")) if isinstance(data.get("type"), str) else None
        if model is None:
            raise ApiError(400, "invalid_input", "The job type must be one of: " + ", ".join(JOB_MODELS) + ".")
        job = _validate(model, data)
        if job.type == "generate":
            self.db.get_profile(self.user, _id(job.profile_id, "Profile"))      # must exist and be mine
        else:
            self.db.get_plan(self.user, _id(job.plan_id, "Plan"))
        job_id = new_job_id()
        self.db.create_job(self.user, job_id)
        try:
            self.invoke({**job.model_dump(), "user_id": self.user, "job_id": job_id})
        except Exception:  # noqa: BLE001
            log.exception("could not start the worker for job %s", job_id)
            message = "The plan could not be started. Please try again in a moment."
            self.db.update_job(self.user, job_id, status="failed", stage="failed", error=message)
            raise ApiError(503, "unavailable", message) from None
        return _reply(202, {"job_id": job_id, "status": "waiting"})

    def get_job(self, job_id):
        return _reply(200, self.db.get_job(self.user, _id(job_id, "Job")))

    # plans
    def list_plans(self):
        return _reply(200, {"plans": [p.model_dump(mode="json") for p in self.db.list_plans(self.user)]})

    def get_plan(self, plan_id):
        return _reply(200, self.db.get_plan(self.user, _id(plan_id, "Plan")).model_dump(mode="json"))

    def delete_plan(self, plan_id):
        self.db.delete_plan(self.user, _id(plan_id, "Plan"))
        return _reply(200, {"deleted": True})

    def set_locks(self, plan_id):
        # Loaded here, not at the top: these pull in the model code, which the other quick requests do not need.
        from project_nutrition.handlers.common import saved_to_result
        from project_nutrition.orchestrator.editing import EditError, set_locks
        plan_id = _id(plan_id, "Plan")
        body = _validate(LocksBody, _json_body(self.event))
        saved = self.db.get_plan(self.user, plan_id)
        try:
            result = set_locks(saved_to_result(saved), [(m.day, m.slot) for m in body.locked])
        except EditError as exc:
            raise ApiError(400, "invalid_input", str(exc)) from None
        updated = self.db.update_plan(self.user, plan_id, saved.model_copy(update={"plan": result.plan}))
        return _reply(200, updated.model_dump(mode="json"))


ROUTES = [
    ("POST", r"/profiles", "create_profile"), ("GET", r"/profiles", "list_profiles"),
    ("GET", r"/profiles/(?P<profile_id>[^/]+)", "get_profile"), ("PUT", r"/profiles/(?P<profile_id>[^/]+)", "update_profile"),
    ("DELETE", r"/profiles/(?P<profile_id>[^/]+)", "delete_profile"),
    ("POST", r"/jobs", "start_job"), ("GET", r"/jobs/(?P<job_id>[^/]+)", "get_job"),
    ("GET", r"/plans", "list_plans"), ("GET", r"/plans/(?P<plan_id>[^/]+)", "get_plan"),
    ("DELETE", r"/plans/(?P<plan_id>[^/]+)", "delete_plan"), ("PUT", r"/plans/(?P<plan_id>[^/]+)/locks", "set_locks"),
]


def _route(method: str, path: str):
    path = path.rstrip("/") or "/"
    path_known = False
    for route_method, pattern, name in ROUTES:
        match = re.fullmatch(pattern, path)
        if match:
            path_known = True
            if route_method == method:
                return name, match.groupdict()
    if path_known:
        raise ApiError(405, "method_not_allowed", "This request type is not allowed here.")
    raise ApiError(404, "not_found", "Not found.")


def handler(event, context=None, *, database=None, invoker=None):
    """`database` and `invoker` can be given by tests. In Lambda they are made from the environment."""
    try:
        user_id = _user_id(event)          # first, so a request without a verified user learns nothing else
        http = event.get("requestContext", {}).get("http", {})
        name, params = _route(str(http.get("method", "")).upper(), str(event.get("rawPath", "")))
        api = _Api(event, user_id, database or _default_database(), invoker or _default_invoker())
        return getattr(api, name)(**params)
    except ApiError as exc:
        return _error(exc.status, exc.code, exc.message, exc.fields)
    except NotFoundError as exc:
        return _error(404, "not_found", str(exc) + ".")
    except DatabaseError as exc:
        log.exception("database error: %s", exc)
        return _error(500, "server_error", "Something went wrong on our side. Please try again.")
    except Exception:  # noqa: BLE001 - nothing internal may reach the user
        log.exception("unexpected error")
        return _error(500, "server_error", "Something went wrong on our side. Please try again.")
