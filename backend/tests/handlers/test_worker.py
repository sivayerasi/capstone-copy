"""Worker Lambda (Task 19). Fake DynamoDB (moto) and fake models: no AWS calls."""
import pytest

from project_nutrition.handlers.worker import FAILED_MESSAGE, handler
from tests.fakes import PipelineFake, raises
from tests.services.test_database import ALICE, BOB


def start(db, profiles, name="south_veg_nut_allergy", user=ALICE):
    profile_id = db.create_profile(user, profiles[name]).profile_id
    db.create_job(user, "job-1")
    return {"type": "generate", "user_id": user, "job_id": "job-1", "profile_id": profile_id}


def test_a_generate_job_saves_the_plan_and_finishes(db, profiles):
    event = start(db, profiles)
    out = handler(event, None, database=db, client=PipelineFake().client())
    job = db.get_job(ALICE, "job-1")
    assert out["ok"] is True and job["status"] == "done" and job["plan_id"] == out["plan_id"]
    saved = db.get_plan(ALICE, out["plan_id"])
    assert len(saved.plan.meals) == 28 and saved.shopping_list.total_inr > 0 and len(saved.recipes) == 14
    assert saved.profile == profiles["south_veg_nut_allergy"] and saved.job_id == "job-1"
    log = db.get_run_log(ALICE, "job-1")
    assert log and log[-1]["kind"] == "summary"


def test_the_job_is_running_with_a_stage_while_the_pipeline_works(db, profiles):
    seen = []
    original = db.update_job
    db.update_job = lambda *a, **k: (seen.append((k.get("status"), k.get("stage"))), original(*a, **k))[1]
    handler(start(db, profiles), None, database=db, client=PipelineFake().client())
    stages = [s for st, s in seen if st == "running"]
    assert stages[0] == "starting" and {"planning", "ingredients", "recipes"} <= set(stages)
    assert seen[-1] == ("done", "done")


def test_a_model_failure_ends_the_job_as_failed_with_a_safe_message(db, profiles):
    out = handler(start(db, profiles), None, database=db,
                  client=PipelineFake(planner=raises("secret internal detail arn:aws:xyz")).client())
    job = db.get_job(ALICE, "job-1")
    assert out["ok"] is False and job["status"] == "failed" and job["error"] == FAILED_MESSAGE
    assert db.list_plans(ALICE) == []
    assert "secret internal detail" not in str(job)
    assert db.get_run_log(ALICE, "job-1")                    # the details are in the run log, for the developer


def test_another_users_profile_cannot_be_used(db, profiles):
    bobs = db.create_profile(BOB, profiles["vegan_family"]).profile_id
    db.create_job(ALICE, "job-1")
    out = handler({"type": "generate", "user_id": ALICE, "job_id": "job-1", "profile_id": bobs}, None,
                  database=db, client=PipelineFake().client())
    assert out["ok"] is False and db.get_job(ALICE, "job-1")["status"] == "failed" and db.list_plans(ALICE) == []


def test_a_job_of_another_user_is_not_touched(db, profiles):
    event = start(db, profiles)
    handler({**event, "user_id": BOB}, None, database=db, client=PipelineFake().client())
    assert db.get_job(ALICE, "job-1")["status"] == "waiting"


@pytest.mark.parametrize("event", [{}, {"type": "generate"}, {"user_id": ALICE}, {"job_id": "x"}])
def test_an_event_without_user_or_job_is_ignored(db, event):
    assert handler(event, None, database=db) == {"ok": False}


def test_an_unknown_job_type_fails_the_job(db, profiles):
    event = {**start(db, profiles), "type": "mystery"}
    assert handler(event, None, database=db, client=PipelineFake().client())["ok"] is False
    assert db.get_job(ALICE, "job-1")["status"] == "failed"
