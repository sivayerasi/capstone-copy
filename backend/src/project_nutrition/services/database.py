"""The only module that talks to DynamoDB (ADR-0008).

Four tables:
    Profiles  key: userId + profileId     one family profile
    Plans     key: userId + planId        one saved plan, as one item
    Jobs      key: jobId (expires)        status of one plan generation; carries the userId of its owner
    RunLog    key: jobId + seq (expires)  one item per model call or safety step (see orchestrator/run_log.py)

Rules:
- Every read, change and delete of a profile, plan or job takes the user ID. The ID of the signed-in user comes from
  the login token (Cognito), never from the request body. Another user's data is reported as "not found", the
  same as data that does not exist, so a user cannot learn that it exists (FR-ACC-04, NFR-SEC-05).
- The profile, plan and run-log body are stored as JSON text in one attribute. DynamoDB cannot store Python floats,
  and this keeps the data exactly as the schemas define it. Small fields for keys, listing and expiry stay normal
  attributes.
- An item must stay under DynamoDB's 400 KB limit. A normal plan is about 50 KB. A bigger one is refused.
- No email addresses or secrets are stored here (NFR-SEC-03, NFR-SEC-06).
"""
import json
import os
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable, Optional

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from project_nutrition.schemas.profile import FamilyProfile
from project_nutrition.schemas.saved import PlanSummary, SavedPlan, StoredProfile

MAX_BODY_BYTES = 300_000      # leaves room below the 400 KB item limit
MAX_USER_ID_LENGTH = 128
JOB_TTL_SECONDS = 2 * 86400   # a job record is only needed while the page is waiting for it
JOB_STATUSES = ("waiting", "running", "done", "failed")


class DatabaseError(Exception):
    """The data could not be stored or read. The message is safe to show."""


class NotFoundError(DatabaseError):
    """No such item for this user. Also used when the item belongs to someone else."""


@dataclass(frozen=True)
class TableNames:
    profiles: str
    plans: str
    jobs: str
    run_log: str

    @classmethod
    def from_env(cls, env=None) -> "TableNames":
        env = os.environ if env is None else env
        try:
            return cls(profiles=env["PROFILES_TABLE"], plans=env["PLANS_TABLE"], jobs=env["JOBS_TABLE"],
                       run_log=env["RUN_LOG_TABLE"])
        except KeyError as exc:
            raise DatabaseError(f"table name setting missing: {exc.args[0]}") from None


def _check_id(value: str, what: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_USER_ID_LENGTH:
        raise DatabaseError(f"{what} is missing or invalid")
    return value


def _plain(value):
    """DynamoDB gives numbers back as Decimal. Turn them into int or float."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _not_found(what: str) -> NotFoundError:
    return NotFoundError(f"{what} not found")


class Database:
    def __init__(self, tables: TableNames, resource=None, clock: Callable[[], float] = time.time):
        if resource is None:
            import boto3
            # LOCAL_DYNAMODB_ENDPOINT is set only when testing on a computer with DynamoDB Local (empty in AWS).
            resource = boto3.resource("dynamodb", endpoint_url=os.environ.get("LOCAL_DYNAMODB_ENDPOINT") or None)
        self._tables = tables
        self._db = resource
        self._clock = clock

    # ------------------------------------------------------------------ helpers
    def _table(self, name: str):
        return self._db.Table(name)

    def _now_iso(self) -> str:
        return datetime.fromtimestamp(self._clock(), tz=timezone.utc).isoformat(timespec="milliseconds")

    @staticmethod
    def _body(model) -> str:
        text = model.model_dump_json()
        if len(text.encode("utf-8")) > MAX_BODY_BYTES:
            raise DatabaseError("This item is too large to save")
        return text

    def _put(self, table: str, item: dict, condition: Optional[str] = None, what: str = "item") -> None:
        kwargs = {"Item": item}
        if condition:
            kwargs["ConditionExpression"] = condition
        try:
            self._table(table).put_item(**kwargs)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise _not_found(what) from None
            raise DatabaseError(f"Could not save the {what}") from exc

    def _get(self, table: str, key: dict, what: str) -> dict:
        try:
            item = self._table(table).get_item(Key=key).get("Item")
        except ClientError as exc:
            raise DatabaseError(f"Could not read the {what}") from exc
        if not item:
            raise _not_found(what)
        return item

    def _delete(self, table: str, key: dict, what: str) -> None:
        try:
            self._table(table).delete_item(Key=key, ConditionExpression="attribute_exists(userId)")
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise _not_found(what) from None
            raise DatabaseError(f"Could not delete the {what}") from exc

    def _query_user(self, table: str, user_id: str, attributes: list):
        """All items of one user, with only the named attributes. Names are aliased: DynamoDB reserves many words."""
        names = {f"#a{i}": name for i, name in enumerate(attributes)}
        items, start = [], None
        while True:
            kwargs = {"KeyConditionExpression": Key("userId").eq(user_id),
                      "ProjectionExpression": ", ".join(names), "ExpressionAttributeNames": names}
            if start:
                kwargs["ExclusiveStartKey"] = start
            try:
                page = self._table(table).query(**kwargs)
            except ClientError as exc:
                raise DatabaseError("Could not read the list") from exc
            items.extend(page["Items"])
            start = page.get("LastEvaluatedKey")
            if not start:
                return items

    # ------------------------------------------------------------------ profiles
    def create_profile(self, user_id: str, profile: FamilyProfile) -> StoredProfile:
        _check_id(user_id, "user ID")
        now = self._now_iso()
        stored = StoredProfile(profile_id=uuid.uuid4().hex, created_at=now, updated_at=now, profile=profile)
        self._put(self._tables.profiles, {"userId": user_id, "profileId": stored.profile_id, "createdAt": now,
                                          "updatedAt": now, "body": self._body(profile)},
                  condition="attribute_not_exists(userId)", what="profile")
        return stored

    def get_profile(self, user_id: str, profile_id: str) -> StoredProfile:
        _check_id(user_id, "user ID"); _check_id(profile_id, "profile ID")
        item = self._get(self._tables.profiles, {"userId": user_id, "profileId": profile_id}, "profile")
        return self._profile_from(item)

    def list_profiles(self, user_id: str) -> list:
        _check_id(user_id, "user ID")
        items = self._query_user(self._tables.profiles, user_id, ["userId", "profileId", "createdAt", "updatedAt", "body"])
        return sorted((self._profile_from(i) for i in items), key=lambda p: p.created_at)

    def update_profile(self, user_id: str, profile_id: str, profile: FamilyProfile) -> StoredProfile:
        _check_id(user_id, "user ID"); _check_id(profile_id, "profile ID")
        old = self.get_profile(user_id, profile_id)
        now = self._now_iso()
        self._put(self._tables.profiles, {"userId": user_id, "profileId": profile_id, "createdAt": old.created_at,
                                          "updatedAt": now, "body": self._body(profile)},
                  condition="attribute_exists(userId)", what="profile")
        return StoredProfile(profile_id=profile_id, created_at=old.created_at, updated_at=now, profile=profile)

    def delete_profile(self, user_id: str, profile_id: str) -> None:
        _check_id(user_id, "user ID"); _check_id(profile_id, "profile ID")
        self._delete(self._tables.profiles, {"userId": user_id, "profileId": profile_id}, "profile")

    @staticmethod
    def _profile_from(item: dict) -> StoredProfile:
        return StoredProfile(profile_id=item["profileId"], created_at=item["createdAt"], updated_at=item["updatedAt"],
                             profile=FamilyProfile.model_validate_json(item["body"]))

    # ------------------------------------------------------------------ plans
    def create_plan(self, user_id: str, plan: SavedPlan) -> SavedPlan:
        """Save a new plan. The plan ID and times are set here; the ones in `plan` are ignored."""
        _check_id(user_id, "user ID")
        now = self._now_iso()
        saved = plan.model_copy(update={"plan_id": uuid.uuid4().hex, "created_at": now, "updated_at": now})
        self._write_plan(user_id, saved, condition="attribute_not_exists(userId)")
        return saved

    def get_plan(self, user_id: str, plan_id: str) -> SavedPlan:
        _check_id(user_id, "user ID"); _check_id(plan_id, "plan ID")
        item = self._get(self._tables.plans, {"userId": user_id, "planId": plan_id}, "plan")
        return SavedPlan.model_validate_json(item["body"])

    def update_plan(self, user_id: str, plan_id: str, plan: SavedPlan) -> SavedPlan:
        """Replace a saved plan (after an edit). Keeps the original creation time."""
        _check_id(user_id, "user ID"); _check_id(plan_id, "plan ID")
        old = self.get_plan(user_id, plan_id)
        saved = plan.model_copy(update={"plan_id": plan_id, "created_at": old.created_at, "updated_at": self._now_iso()})
        self._write_plan(user_id, saved, condition="attribute_exists(userId)")
        return saved

    def list_plans(self, user_id: str) -> list:
        """Newest first. Does not return the plan bodies."""
        _check_id(user_id, "user ID")
        items = self._query_user(self._tables.plans, user_id, ["planId", "summary"])
        summaries = [PlanSummary.model_validate_json(i["summary"]) for i in items]
        return sorted(summaries, key=lambda s: s.created_at, reverse=True)

    def delete_plan(self, user_id: str, plan_id: str) -> None:
        _check_id(user_id, "user ID"); _check_id(plan_id, "plan ID")
        self._delete(self._tables.plans, {"userId": user_id, "planId": plan_id}, "plan")

    def _write_plan(self, user_id: str, saved: SavedPlan, condition: str) -> None:
        summary = PlanSummary(plan_id=saved.plan_id, created_at=saved.created_at, updated_at=saved.updated_at,
                              family_name=saved.profile.name or "", complete=saved.complete,
                              total_inr=saved.shopping_list.total_inr, meals=len(saved.plan.meals))
        self._put(self._tables.plans, {"userId": user_id, "planId": saved.plan_id, "createdAt": saved.created_at,
                                       "updatedAt": saved.updated_at, "summary": summary.model_dump_json(),
                                       "body": self._body(saved)},
                  condition=condition, what="plan")

    # ------------------------------------------------------------------ jobs
    def create_job(self, user_id: str, job_id: str) -> dict:
        _check_id(user_id, "user ID"); _check_id(job_id, "job ID")
        now = self._now_iso()
        item = {"jobId": job_id, "userId": user_id, "status": "waiting", "stage": "", "planId": "", "error": "",
                "createdAt": now, "updatedAt": now, "expiresAt": int(self._clock()) + JOB_TTL_SECONDS}
        self._put(self._tables.jobs, item, condition="attribute_not_exists(jobId)", what="job")
        return self._job_view(item)

    def get_job(self, user_id: str, job_id: str) -> dict:
        _check_id(user_id, "user ID"); _check_id(job_id, "job ID")
        item = self._get(self._tables.jobs, {"jobId": job_id}, "job")
        if item.get("userId") != user_id:
            raise _not_found("job")
        return self._job_view(item)

    def update_job(self, user_id: str, job_id: str, *, status: str, stage: str = "", plan_id: str = "",
                   error: str = "") -> dict:
        _check_id(user_id, "user ID"); _check_id(job_id, "job ID")
        if status not in JOB_STATUSES:
            raise DatabaseError(f"unknown job status: {status}")
        try:
            result = self._table(self._tables.jobs).update_item(
                Key={"jobId": job_id},
                UpdateExpression="SET #s = :s, #g = :g, #p = :p, #e = :e, #t = :t",
                ConditionExpression="#u = :u",
                ExpressionAttributeNames={"#s": "status", "#g": "stage", "#p": "planId", "#e": "error",
                                          "#t": "updatedAt", "#u": "userId"},
                ExpressionAttributeValues={":s": status, ":g": stage, ":p": plan_id, ":e": error[:500],
                                           ":t": self._now_iso(), ":u": user_id},
                ReturnValues="ALL_NEW")
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise _not_found("job") from None
            raise DatabaseError("Could not update the job") from exc
        return self._job_view(result["Attributes"])

    @staticmethod
    def _job_view(item: dict) -> dict:
        """What the status endpoint may show. The owner is not included."""
        return {"job_id": item["jobId"], "status": item["status"], "stage": item.get("stage", ""),
                "plan_id": item.get("planId", ""), "error": item.get("error", ""),
                "created_at": item["createdAt"], "updated_at": item["updatedAt"]}

    # ------------------------------------------------------------------ run log
    def write_run_log(self, user_id: str, items: list) -> None:
        """Save the items made by orchestrator/run_log.py. Each is stamped with the owner."""
        _check_id(user_id, "user ID")
        try:
            with self._table(self._tables.run_log).batch_writer() as batch:
                for item in items:
                    row = {k: v for k, v in item.items() if k not in ("job_id", "expires_at")}
                    row.update({"jobId": item["job_id"], "userId": user_id, "expiresAt": int(item["expires_at"])})
                    if len(json.dumps(row, default=str).encode("utf-8")) > MAX_BODY_BYTES:
                        raise DatabaseError("A run log item is too large to save")
                    batch.put_item(Item=row)
        except ClientError as exc:
            raise DatabaseError("Could not save the run log") from exc

    def get_run_log(self, user_id: str, job_id: str) -> list:
        """The items of one run, in order. Items of other users are never returned."""
        _check_id(user_id, "user ID"); _check_id(job_id, "job ID")
        items, start = [], None
        while True:
            kwargs = {"KeyConditionExpression": Key("jobId").eq(job_id)}
            if start:
                kwargs["ExclusiveStartKey"] = start
            try:
                page = self._table(self._tables.run_log).query(**kwargs)
            except ClientError as exc:
                raise DatabaseError("Could not read the run log") from exc
            items.extend(page["Items"])
            start = page.get("LastEvaluatedKey")
            if not start:
                break
        out = []
        for item in items:
            if item.get("userId") != user_id:
                continue
            row = _plain({k: v for k, v in item.items() if k not in ("jobId", "userId", "expiresAt")})
            row.update({"job_id": item["jobId"], "expires_at": int(item["expiresAt"])})
            out.append(row)
        return out


class DynamoRunLogWriter:
    """Plugs into run_pipeline(run_log=...). Saves the run log of one user's job."""

    def __init__(self, database: Database, user_id: str):
        self._database = database
        self._user_id = user_id

    def write(self, items: list) -> None:
        self._database.write_run_log(self._user_id, items)
