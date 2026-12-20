"""Database service (Task 17). Uses moto, a fake DynamoDB in memory. Nothing here touches AWS."""
from pathlib import Path

import boto3
import pytest
import yaml
from moto import mock_aws

from project_nutrition.orchestrator import run_pipeline
from project_nutrition.orchestrator.run_log import FileRunLogWriter, new_job_id
from project_nutrition.schemas.saved import SavedPlan
from project_nutrition.services.database import (
    Database, DatabaseError, DynamoRunLogWriter, NotFoundError, TableNames, MAX_BODY_BYTES)
from tests.fakes import PipelineFake

TEMPLATE = Path(__file__).resolve().parents[3] / "infra" / "template.yaml"
NAMES = TableNames(profiles="Profiles", plans="Plans", jobs="Jobs", run_log="RunLog")
ALICE, BOB = "user-alice", "user-bob"


def _template_tables():
    class Loader(yaml.SafeLoader):
        pass
    Loader.add_multi_constructor("!", lambda loader, suffix, node: None)  # CloudFormation tags such as !Ref
    resources = yaml.load(TEMPLATE.read_text(encoding="utf-8"), Loader=Loader)["Resources"]
    return {name: r["Properties"] for name, r in resources.items() if r["Type"] == "AWS::DynamoDB::Table"}


@pytest.fixture
def clock():
    state = {"t": 1_800_000_000.0}

    def now():
        state["t"] += 1
        return state["t"]
    return now


@pytest.fixture
def db(clock):
    """Tables are created from infra/template.yaml, so the code and the template cannot drift apart."""
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name="us-east-1")
        wanted = {"ProfilesTable": "Profiles", "PlansTable": "Plans", "JobsTable": "Jobs", "RunLogTable": "RunLog"}
        for logical, props in _template_tables().items():
            resource.create_table(TableName=wanted[logical], BillingMode="PAY_PER_REQUEST",
                                  AttributeDefinitions=props["AttributeDefinitions"], KeySchema=props["KeySchema"])
        yield Database(NAMES, resource=resource, clock=clock)


@pytest.fixture(scope="module")
def result_and_profile():
    import json
    families = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "families.json").read_text(encoding="utf-8"))
    from project_nutrition.schemas import FamilyProfile
    profile = FamilyProfile.model_validate({k: v for k, v in families["south_veg_nut_allergy"].items() if k != "description"})
    return run_pipeline(PipelineFake().client(), profile), profile


@pytest.fixture
def saved(result_and_profile):
    r, profile = result_and_profile
    return SavedPlan(profile=profile, plan=r.plan, shopping_list=r.shopping_list, recipes=r.recipes,
                     ingredients=r.ingredients, complete=r.complete, job_id="job-1")


# ------------------------------------------------------------------ plans
def test_a_plan_round_trips_with_shopping_list_recipes_and_profile(db, saved):
    created = db.create_plan(ALICE, saved)
    back = db.get_plan(ALICE, created.plan_id)
    assert back == created
    assert back.shopping_list == saved.shopping_list and back.shopping_list.total_inr == saved.shopping_list.total_inr
    assert back.recipes == saved.recipes and len(back.recipes) == 14
    assert back.ingredients == saved.ingredients
    assert back.profile == saved.profile                      # FR-DAT-04: copy of the profile used
    assert back.plan.meals == saved.plan.meals and back.job_id == "job-1"


def test_ids_and_times_are_set_by_the_database(db, saved):
    forged = saved.model_copy(update={"plan_id": "chosen-by-caller", "created_at": "1999", "updated_at": "1999"})
    created = db.create_plan(ALICE, forged)
    assert created.plan_id != "chosen-by-caller" and len(created.plan_id) == 32
    assert created.created_at.startswith("2027") and created.created_at == created.updated_at


def test_the_list_is_newest_first_and_small(db, saved):
    first = db.create_plan(ALICE, saved)
    second = db.create_plan(ALICE, saved.model_copy(update={"complete": False}))
    listing = db.list_plans(ALICE)
    assert [s.plan_id for s in listing] == [second.plan_id, first.plan_id]
    assert listing[0].complete is False and listing[0].meals == 28 and listing[0].total_inr == saved.shopping_list.total_inr
    assert not hasattr(listing[0], "recipes")


def test_update_keeps_the_creation_time_and_changes_the_rest(db, saved):
    created = db.create_plan(ALICE, saved)
    edited = saved.model_copy(update={"complete": False})
    updated = db.update_plan(ALICE, created.plan_id, edited)
    assert updated.plan_id == created.plan_id and updated.created_at == created.created_at
    assert updated.updated_at > created.updated_at
    assert db.get_plan(ALICE, created.plan_id).complete is False
    assert len(db.list_plans(ALICE)) == 1


def test_delete_removes_the_plan(db, saved):
    created = db.create_plan(ALICE, saved)
    db.delete_plan(ALICE, created.plan_id)
    with pytest.raises(NotFoundError):
        db.get_plan(ALICE, created.plan_id)
    assert db.list_plans(ALICE) == []
    with pytest.raises(NotFoundError):
        db.delete_plan(ALICE, created.plan_id)


def test_a_plan_that_is_too_large_is_refused(db, saved):
    big = saved.model_copy(update={"plan": saved.plan.model_copy(update={"notices": ["x" * 1000] * (MAX_BODY_BYTES // 1000 + 5)})})
    with pytest.raises(DatabaseError, match="too large"):
        db.create_plan(ALICE, big)
    assert db.list_plans(ALICE) == []


# ------------------------------------------------------------------ user A cannot reach user B's data
def test_user_b_cannot_read_change_or_delete_user_a_plan(db, saved):
    created = db.create_plan(ALICE, saved)
    with pytest.raises(NotFoundError):
        db.get_plan(BOB, created.plan_id)
    with pytest.raises(NotFoundError):
        db.update_plan(BOB, created.plan_id, saved.model_copy(update={"complete": False}))
    with pytest.raises(NotFoundError):
        db.delete_plan(BOB, created.plan_id)
    assert db.list_plans(BOB) == []
    after = db.get_plan(ALICE, created.plan_id)
    assert after == created                                    # nothing changed or was deleted


def test_other_users_data_looks_the_same_as_missing_data(db, saved):
    created = db.create_plan(ALICE, saved)
    with pytest.raises(NotFoundError) as other:
        db.get_plan(BOB, created.plan_id)
    with pytest.raises(NotFoundError) as missing:
        db.get_plan(BOB, "0" * 32)
    assert str(other.value) == str(missing.value)


def test_each_user_lists_only_their_own_plans(db, saved):
    a = db.create_plan(ALICE, saved)
    b = db.create_plan(BOB, saved)
    assert [s.plan_id for s in db.list_plans(ALICE)] == [a.plan_id]
    assert [s.plan_id for s in db.list_plans(BOB)] == [b.plan_id]


@pytest.mark.parametrize("bad", ["", "   ", None, "x" * 200])
def test_a_missing_or_odd_user_id_is_refused(db, saved, bad):
    with pytest.raises(DatabaseError):
        db.create_plan(bad, saved)
    with pytest.raises(DatabaseError):
        db.list_plans(bad)


# ------------------------------------------------------------------ profiles
def test_profile_create_read_update_delete(db, profiles):
    spike, vegan = profiles["south_veg_nut_allergy"], profiles["vegan_family"]
    created = db.create_profile(ALICE, spike)
    assert db.get_profile(ALICE, created.profile_id).profile == spike
    updated = db.update_profile(ALICE, created.profile_id, vegan)
    assert updated.profile == vegan and updated.created_at == created.created_at and updated.updated_at > created.updated_at
    assert [p.profile_id for p in db.list_profiles(ALICE)] == [created.profile_id]
    db.delete_profile(ALICE, created.profile_id)
    assert db.list_profiles(ALICE) == []


def test_user_b_cannot_reach_user_a_profile(db, profiles):
    created = db.create_profile(ALICE, profiles["vegan_family"])
    with pytest.raises(NotFoundError):
        db.get_profile(BOB, created.profile_id)
    with pytest.raises(NotFoundError):
        db.update_profile(BOB, created.profile_id, profiles["elderly_couple"])
    with pytest.raises(NotFoundError):
        db.delete_profile(BOB, created.profile_id)
    assert db.list_profiles(BOB) == []
    assert db.get_profile(ALICE, created.profile_id).profile == profiles["vegan_family"]


def test_every_sample_family_is_stored_and_read_back_unchanged(db, profiles):
    for name, profile in profiles.items():
        created = db.create_profile(ALICE, profile)
        assert db.get_profile(ALICE, created.profile_id).profile == profile, name


# ------------------------------------------------------------------ jobs
def test_job_goes_from_waiting_to_done(db):
    job = db.create_job(ALICE, "job-a")
    assert job["status"] == "waiting" and "user" not in " ".join(job)
    assert db.update_job(ALICE, "job-a", status="running", stage="ingredients")["stage"] == "ingredients"
    done = db.update_job(ALICE, "job-a", status="done", plan_id="plan-1")
    assert done["status"] == "done" and done["plan_id"] == "plan-1"
    assert db.get_job(ALICE, "job-a") == done


def test_job_failure_keeps_a_short_message(db):
    db.create_job(ALICE, "job-f")
    failed = db.update_job(ALICE, "job-f", status="failed", error="e" * 2000)
    assert failed["status"] == "failed" and len(failed["error"]) == 500


def test_user_b_cannot_see_or_change_user_a_job(db):
    db.create_job(ALICE, "job-a")
    with pytest.raises(NotFoundError):
        db.get_job(BOB, "job-a")
    with pytest.raises(NotFoundError):
        db.update_job(BOB, "job-a", status="failed", error="hacked")
    assert db.get_job(ALICE, "job-a")["status"] == "waiting"


def test_a_job_id_cannot_be_reused(db):
    db.create_job(ALICE, "job-a")
    with pytest.raises(NotFoundError):
        db.create_job(BOB, "job-a")
    assert db.get_job(ALICE, "job-a")["status"] == "waiting"


def test_jobs_expire_automatically(db, clock):
    db.create_job(ALICE, "job-a")
    item = db._table("Jobs").get_item(Key={"jobId": "job-a"})["Item"]
    assert item["expiresAt"] > 1_800_000_000 and item["expiresAt"] - 1_800_000_000 < 3 * 86400


def test_unknown_job_status_is_refused(db):
    db.create_job(ALICE, "job-a")
    with pytest.raises(DatabaseError):
        db.update_job(ALICE, "job-a", status="paused")


# ------------------------------------------------------------------ run log
def test_a_pipeline_run_is_logged_through_the_writer(db, profiles):
    job_id = new_job_id()
    result = run_pipeline(PipelineFake().client(), profiles["vegan_family"], run_log=DynamoRunLogWriter(db, ALICE), job_id=job_id)
    items = db.get_run_log(ALICE, job_id)
    assert len(items) > 10 and items[-1]["kind"] == "summary" and items[-1]["status"]
    assert [i["seq"] for i in items] == sorted(i["seq"] for i in items)
    assert all(i["job_id"] == job_id for i in items)
    assert any(i["kind"] == "model_call" and isinstance(i["input_tokens"], int) for i in items)
    assert items[-1]["calls"] == result.usage["totals"]["calls"]


def test_the_run_log_equals_what_the_file_writer_would_save(db, profiles, tmp_path):
    file_writer = FileRunLogWriter(tmp_path / "log.jsonl")
    both = type("Both", (), {"write": lambda self, items: (file_writer.write(items), db.write_run_log(ALICE, items))})()
    run_pipeline(PipelineFake().client(), profiles["vegan_family"], run_log=both, job_id="job-x")
    import json
    from_file = [json.loads(line) for line in (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert db.get_run_log(ALICE, "job-x") == from_file


def test_user_b_cannot_read_user_a_run_log(db, profiles):
    run_pipeline(PipelineFake().client(), profiles["vegan_family"], run_log=DynamoRunLogWriter(db, ALICE), job_id="job-a")
    assert db.get_run_log(BOB, "job-a") == []
    assert len(db.get_run_log(ALICE, "job-a")) > 0


def test_run_log_items_expire_automatically(db, profiles):
    run_pipeline(PipelineFake().client(), profiles["vegan_family"], run_log=DynamoRunLogWriter(db, ALICE), job_id="job-a")
    assert all("expiresAt" in i for i in db._table("RunLog").scan()["Items"])


# ------------------------------------------------------------------ setup
def test_table_names_come_from_settings():
    names = TableNames.from_env({"PROFILES_TABLE": "p", "PLANS_TABLE": "l", "JOBS_TABLE": "j", "RUN_LOG_TABLE": "r"})
    assert names == TableNames("p", "l", "j", "r")
    with pytest.raises(DatabaseError, match="RUN_LOG_TABLE"):
        TableNames.from_env({"PROFILES_TABLE": "p", "PLANS_TABLE": "l", "JOBS_TABLE": "j"})


def test_a_database_error_does_not_leak_aws_details(db, saved):
    broken = Database(TableNames("Missing", "Missing", "Missing", "Missing"), resource=db._db)
    with pytest.raises(DatabaseError) as err:
        broken.create_plan(ALICE, saved)
    assert "Missing" not in str(err.value) and "arn" not in str(err.value).lower()
