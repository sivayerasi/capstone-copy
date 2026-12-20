"""API Lambda (Task 20). Fake DynamoDB, fake worker start and fake models: no AWS calls."""
import base64
import json

import pytest

from project_nutrition.handlers import api as api_module
from project_nutrition.handlers.api import ROUTES, handler
from project_nutrition.handlers.worker import EDIT_FAILED_MESSAGE, FAILED_MESSAGE
from project_nutrition.handlers.worker import handler as worker_handler
from tests.fakes import PipelineFake, raises
from tests.services.test_database import ALICE, BOB

NOT_STARTED = lambda payload: None  # noqa: E731


def event(method, path, user=ALICE, body=None, raw_body=None, base64_body=False):
    claims = {"sub": user} if user is not None else {}
    ev = {"rawPath": path, "requestContext": {"http": {"method": method}, "authorizer": {"jwt": {"claims": claims}}}}
    if user is None:
        del ev["requestContext"]["authorizer"]
    if raw_body is not None:
        ev["body"] = raw_body
    elif body is not None:
        ev["body"] = json.dumps(body)
    if base64_body:
        ev["body"], ev["isBase64Encoded"] = base64.b64encode(ev["body"].encode()).decode(), True
    return ev


class Client:
    """Calls the handler. `worker` is what happens when the API starts a job: nothing, or the real worker in-process."""

    def __init__(self, db, invoker=NOT_STARTED):
        self.db, self.invoker, self.started = db, invoker, []

    def _invoke(self, payload):
        self.started.append(payload)
        return self.invoker(payload)

    def call(self, method, path, **kw):
        out = handler(event(method, path, **kw), None, database=self.db, invoker=self._invoke)
        body = json.loads(out["body"]) if out.get("body") else None
        assert out["headers"]["content-type"] == "application/json"
        return out["statusCode"], body


@pytest.fixture
def api(db):
    return Client(db)


def make_worker(db, fake):
    return lambda payload: worker_handler(payload, None, database=db, client=fake.client())


def sample(profiles, name="south_veg_nut_allergy"):
    return json.loads(profiles[name].model_dump_json())


# ------------------------------------------------------------------ every call needs a verified user
@pytest.mark.parametrize("method,pattern,name", ROUTES)
def test_without_a_token_every_route_is_rejected(api, method, pattern, name):
    path = pattern.replace("(?P<profile_id>[^/]+)", "a" * 32).replace("(?P<plan_id>[^/]+)", "a" * 32).replace("(?P<job_id>[^/]+)", "a" * 32)
    status, body = api.call(method, path, user=None, body={})
    assert status == 401 and body["error"]["code"] == "unauthorized"
    assert api.started == []


def test_an_empty_user_id_in_the_token_is_rejected(api):
    assert api.call("GET", "/profiles", user="")[0] == 401
    assert api.call("GET", "/profiles", user="   ")[0] == 401


def test_unknown_paths_also_need_a_token(api):
    assert api.call("GET", "/nothing", user=None)[0] == 401
    assert api.call("GET", "/nothing")[0] == 404


def test_the_user_id_comes_only_from_the_token(api, profiles):
    body = {**sample(profiles), "user_id": BOB}
    assert api.call("POST", "/profiles", body=body)[0] == 400          # not accepted in the body
    status, saved = api.call("POST", "/profiles", body=sample(profiles))
    assert status == 201
    assert [p["profile_id"] for p in api.call("GET", "/profiles", user=BOB)[1]["profiles"]] == []


# ------------------------------------------------------------------ profiles
def test_profile_create_get_update_list_delete(api, profiles):
    status, created = api.call("POST", "/profiles", body=sample(profiles))
    assert status == 201 and created["profile"]["diet"] == "vegetarian"
    pid = created["profile_id"]
    assert api.call("GET", f"/profiles/{pid}")[1]["profile"] == created["profile"]
    status, updated = api.call("PUT", f"/profiles/{pid}", body=sample(profiles, "vegan_family"))
    assert status == 200 and updated["profile"]["diet"] == "vegan"
    assert [p["profile_id"] for p in api.call("GET", "/profiles")[1]["profiles"]] == [pid]
    assert api.call("DELETE", f"/profiles/{pid}") == (200, {"deleted": True})
    assert api.call("GET", f"/profiles/{pid}")[0] == 404


def test_invalid_profiles_get_clear_messages(api, profiles):
    bad = sample(profiles)
    bad["members"][0]["age"] = -3
    bad["weekly_budget_inr"] = 0
    bad["diet"] = "pescatarian"
    status, body = api.call("POST", "/profiles", body=bad)
    err = body["error"]
    assert status == 400 and err["code"] == "invalid_input" and len(err["fields"]) == 3
    assert any("Age" in m for m in err["fields"]) and any("Weekly budget" in m for m in err["fields"])
    assert api.call("GET", "/profiles")[1]["profiles"] == []


def test_a_profile_with_unsafe_text_is_rejected(api, profiles):
    bad = sample(profiles)
    bad["members"][0]["label"] = "<script>alert(1)</script>"
    assert api.call("POST", "/profiles", body=bad)[0] == 400


def test_user_b_cannot_reach_user_a_profile(api, profiles):
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    for method, body in (("GET", None), ("PUT", sample(profiles, "vegan_family")), ("DELETE", None)):
        status, err = api.call(method, f"/profiles/{pid}", user=BOB, body=body)
        assert status == 404 and err["error"]["code"] == "not_found"
    assert api.call("GET", f"/profiles/{pid}")[1]["profile"]["diet"] == "vegetarian"


# ------------------------------------------------------------------ bad requests
@pytest.mark.parametrize("raw", ["not json", "[1, 2]", "", "null", '"text"'])
def test_bad_bodies_are_rejected(api, raw):
    assert api.call("POST", "/profiles", raw_body=raw)[0] == 400


def test_a_missing_body_is_rejected(api):
    assert api.call("POST", "/profiles")[0] == 400


def test_a_very_large_body_is_rejected(api):
    assert api.call("POST", "/profiles", raw_body=json.dumps({"x": "y" * 70_000}))[0] == 413


def test_a_base64_body_is_read(api, profiles):
    assert api.call("POST", "/profiles", body=sample(profiles), base64_body=True)[0] == 201
    assert api.call("POST", "/profiles", raw_body="@@@", base64_body=False)[0] == 400


@pytest.mark.parametrize("bad_id", ["x", "../etc", "A" * 32, "0" * 31, "%00"])
def test_a_malformed_id_is_not_found(api, bad_id):
    assert api.call("GET", f"/profiles/{bad_id}")[0] == 404
    assert api.call("GET", f"/plans/{bad_id}")[0] == 404
    assert api.call("GET", f"/jobs/{bad_id}")[0] == 404


def test_wrong_method_and_unknown_path(api):
    assert api.call("PATCH", "/profiles")[0] == 405
    assert api.call("GET", "/unknown")[0] == 404


# ------------------------------------------------------------------ starting jobs
def test_generate_starts_a_job_with_the_user_from_the_token(api, profiles):
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    status, body = api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})
    assert status == 202 and body["status"] == "waiting" and len(body["job_id"]) == 32
    assert api.started == [{"type": "generate", "profile_id": pid, "user_id": ALICE, "job_id": body["job_id"]}]
    job = api.call("GET", f"/jobs/{body['job_id']}")[1]
    assert job["status"] == "waiting" and "user_id" not in job and "userId" not in job


def test_a_job_cannot_use_a_missing_or_foreign_profile(api, profiles):
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    assert api.call("POST", "/jobs", user=BOB, body={"type": "generate", "profile_id": pid})[0] == 404
    assert api.call("POST", "/jobs", body={"type": "generate", "profile_id": "0" * 32})[0] == 404
    assert api.started == []


@pytest.mark.parametrize("body", [{}, {"type": "mystery"}, {"type": 5}, {"type": "generate"},
                                  {"type": "swap", "plan_id": "a" * 32, "day": 9, "slot": "lunch"},
                                  {"type": "swap", "plan_id": "a" * 32, "day": 1, "slot": "brunch"},
                                  {"type": "generate", "profile_id": "a" * 32, "extra": 1}])
def test_bad_job_requests_are_rejected(api, body):
    status, err = api.call("POST", "/jobs", body=body)
    assert status == 400 and err["error"]["code"] == "invalid_input" and api.started == []


def test_when_the_worker_cannot_be_started_the_job_fails_and_the_user_can_retry(api, profiles):
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    api.invoker = raises("AccessDenied arn:aws:lambda:secret")
    status, err = api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})
    assert status == 503 and "arn:" not in json.dumps(err) and "try again" in err["error"]["message"]
    job_id = api.started[0]["job_id"]
    job = api.call("GET", f"/jobs/{job_id}")[1]
    assert job["status"] == "failed" and job["error"]
    api.invoker = NOT_STARTED
    assert api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})[0] == 202


def test_user_b_cannot_see_user_a_job(api, profiles):
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    job_id = api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})[1]["job_id"]
    assert api.call("GET", f"/jobs/{job_id}", user=BOB)[0] == 404


# ------------------------------------------------------------------ the whole chain, with the real worker and fake models
def test_make_a_plan_then_reopen_it_with_all_parts(db, profiles):
    api = Client(db, make_worker(db, PipelineFake()))
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    job_id = api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})[1]["job_id"]
    job = api.call("GET", f"/jobs/{job_id}")[1]
    assert job["status"] == "done" and job["plan_id"]
    status, plan = api.call("GET", f"/plans/{job['plan_id']}")
    assert status == 200 and len(plan["plan"]["meals"]) == 28 and len(plan["recipes"]) == 14
    assert plan["shopping_list"]["total_inr"] > 0 and plan["shopping_list"]["is_estimate"] is True
    assert plan["profile"]["diet"] == "vegetarian" and plan["complete"] is True
    listing = api.call("GET", "/plans")[1]["plans"]
    assert [p["plan_id"] for p in listing] == [job["plan_id"]] and listing[0]["meals"] == 28
    assert api.call("GET", "/plans", user=BOB)[1]["plans"] == []                  # user B sees nothing
    assert api.call("GET", f"/plans/{job['plan_id']}", user=BOB)[0] == 404


def test_a_failed_generation_gives_a_clear_message_and_can_be_retried(db, profiles):
    api = Client(db, make_worker(db, PipelineFake(planner=raises("model down: secret detail"))))
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    job_id = api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})[1]["job_id"]
    job = api.call("GET", f"/jobs/{job_id}")[1]
    assert job["status"] == "failed" and job["error"] == FAILED_MESSAGE and "secret detail" not in json.dumps(job)
    assert api.call("GET", "/plans")[1]["plans"] == []
    api.invoker = make_worker(db, PipelineFake())                                    # the model is back: retry
    retry = api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})[1]["job_id"]
    assert retry != job_id and api.call("GET", f"/jobs/{retry}")[1]["status"] == "done"


def make_plan(db, profiles, api=None):
    api = api or Client(db, make_worker(db, PipelineFake()))
    pid = api.call("POST", "/profiles", body=sample(profiles))[1]["profile_id"]
    job_id = api.call("POST", "/jobs", body={"type": "generate", "profile_id": pid})[1]["job_id"]
    return api, api.call("GET", f"/jobs/{job_id}")[1]["plan_id"]


def meal(plan, day, slot):
    return next(m for m in plan["plan"]["meals"] if m["day"] == day and m["slot"] == slot)


def test_swap_changes_only_that_meal(db, profiles):
    api, plan_id = make_plan(db, profiles)
    before = api.call("GET", f"/plans/{plan_id}")[1]
    status, job = api.call("POST", "/jobs", body={"type": "swap", "plan_id": plan_id, "day": 2, "slot": "dinner"})
    assert status == 202
    after = api.call("GET", f"/plans/{plan_id}")[1]
    assert api.call("GET", f"/jobs/{job['job_id']}")[1]["status"] == "done"
    assert meal(after, 2, "dinner")["name"] != meal(before, 2, "dinner")["name"]
    others = [m for m in before["plan"]["meals"] if (m["day"], m["slot"]) != (2, "dinner")]
    assert all(meal(after, m["day"], m["slot"])["name"] == m["name"] for m in others)
    assert after["created_at"] == before["created_at"] and after["plan_id"] == plan_id


def test_locks_are_saved_and_a_locked_meal_cannot_be_swapped(db, profiles):
    api, plan_id = make_plan(db, profiles)
    status, locked = api.call("PUT", f"/plans/{plan_id}/locks", body={"locked": [{"day": 1, "slot": "lunch"}]})
    assert status == 200 and meal(locked, 1, "lunch")["locked"] is True and meal(locked, 1, "dinner")["locked"] is False
    assert meal(api.call("GET", f"/plans/{plan_id}")[1], 1, "lunch")["locked"] is True
    job_id = api.call("POST", "/jobs", body={"type": "swap", "plan_id": plan_id, "day": 1, "slot": "lunch"})[1]["job_id"]
    job = api.call("GET", f"/jobs/{job_id}")[1]
    assert job["status"] == "failed" and "locked" in job["error"].lower()
    unchanged = api.call("GET", f"/plans/{plan_id}")[1]
    assert meal(unchanged, 1, "lunch")["name"] == meal(locked, 1, "lunch")["name"]


def test_regenerate_rest_keeps_locked_meals(db, profiles):
    api, plan_id = make_plan(db, profiles)
    locks = [{"day": 1, "slot": "breakfast"}, {"day": 3, "slot": "dinner"}]
    before = api.call("PUT", f"/plans/{plan_id}/locks", body={"locked": locks})[1]
    job_id = api.call("POST", "/jobs", body={"type": "regenerate_unlocked", "plan_id": plan_id})[1]["job_id"]
    assert api.call("GET", f"/jobs/{job_id}")[1]["status"] == "done"
    after = api.call("GET", f"/plans/{plan_id}")[1]
    for lock in locks:
        assert meal(after, lock["day"], lock["slot"])["name"] == meal(before, lock["day"], lock["slot"])["name"]
        assert meal(after, lock["day"], lock["slot"])["locked"] is True
    assert meal(after, 5, "lunch")["name"] != meal(before, 5, "lunch")["name"]


def test_regenerate_day_and_regenerate_all(db, profiles):
    api, plan_id = make_plan(db, profiles)
    before = api.call("GET", f"/plans/{plan_id}")[1]
    job_id = api.call("POST", "/jobs", body={"type": "regenerate_day", "plan_id": plan_id, "day": 4})[1]["job_id"]
    assert api.call("GET", f"/jobs/{job_id}")[1]["status"] == "done"
    day = api.call("GET", f"/plans/{plan_id}")[1]
    assert meal(day, 4, "lunch")["name"] != meal(before, 4, "lunch")["name"] and meal(day, 6, "lunch")["name"] == meal(before, 6, "lunch")["name"]
    job_id = api.call("POST", "/jobs", body={"type": "regenerate_all", "plan_id": plan_id})[1]["job_id"]
    assert api.call("GET", f"/jobs/{job_id}")[1]["status"] == "done"
    assert len(api.call("GET", f"/plans/{plan_id}")[1]["plan"]["meals"]) == 28 and len(api.call("GET", "/plans")[1]["plans"]) == 1


def test_a_failed_edit_leaves_the_plan_unchanged(db, profiles):
    api, plan_id = make_plan(db, profiles)
    before = api.call("GET", f"/plans/{plan_id}")[1]
    api.invoker = make_worker(db, PipelineFake(plan_replace=raises("model down")))
    job_id = api.call("POST", "/jobs", body={"type": "swap", "plan_id": plan_id, "day": 2, "slot": "lunch"})[1]["job_id"]
    job = api.call("GET", f"/jobs/{job_id}")[1]
    assert job["status"] == "failed" and job["error"] == EDIT_FAILED_MESSAGE
    assert api.call("GET", f"/plans/{plan_id}")[1] == before


def test_user_b_cannot_edit_lock_or_delete_user_a_plan(db, profiles):
    api, plan_id = make_plan(db, profiles)
    assert api.call("POST", "/jobs", user=BOB, body={"type": "swap", "plan_id": plan_id, "day": 1, "slot": "lunch"})[0] == 404
    assert api.call("PUT", f"/plans/{plan_id}/locks", user=BOB, body={"locked": []})[0] == 404
    assert api.call("DELETE", f"/plans/{plan_id}", user=BOB)[0] == 404
    assert api.call("GET", f"/plans/{plan_id}")[0] == 200


def test_invalid_locks_are_rejected(db, profiles):
    api, plan_id = make_plan(db, profiles)
    for body in ({"locked": [{"day": 9, "slot": "lunch"}]}, {"locked": [{"day": 1, "slot": "brunch"}]}, {"locked": "all"}, {}):
        assert api.call("PUT", f"/plans/{plan_id}/locks", body=body)[0] == 400


def test_delete_plan(db, profiles):
    api, plan_id = make_plan(db, profiles)
    assert api.call("DELETE", f"/plans/{plan_id}") == (200, {"deleted": True})
    assert api.call("GET", f"/plans/{plan_id}")[0] == 404 and api.call("GET", "/plans")[1]["plans"] == []


# ------------------------------------------------------------------ nothing internal leaks
def test_an_unexpected_error_gives_a_safe_message(db, profiles):
    class Broken:
        def list_profiles(self, user):
            raise RuntimeError("password=hunter2 arn:aws:dynamodb:table/Profiles")
    out = handler(event("GET", "/profiles"), None, database=Broken(), invoker=NOT_STARTED)
    assert out["statusCode"] == 500
    assert "hunter2" not in out["body"] and "arn:" not in out["body"] and "Something went wrong" in out["body"]
