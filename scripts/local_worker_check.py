"""Helper for running the worker Lambda on this computer with `sam local invoke` (Task 19).

  python scripts/local_worker_check.py setup     # make the tables in DynamoDB Local, one profile and one job; write the event files
  python scripts/local_worker_check.py verify    # read the job and the saved plan back and print what was stored

DynamoDB Local must be running:  docker run -d --name nutrition-ddb -p 8000:8000 amazon/dynamodb-local
Only the database is local. The models are real Bedrock calls (about USD 0.17 per run).
"""
import json
import sys
from pathlib import Path

import boto3
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))
from project_nutrition.schemas import FamilyProfile  # noqa: E402
from project_nutrition.services.database import Database, TableNames  # noqa: E402

ENDPOINT = "http://localhost:8000"
OUT = ROOT / "infra" / ".local"
USER, JOB = "local-user-1", "local-job-1"
FAMILY = "south_veg_nut_allergy"
# `sam local` fills the table names with the template IDs, so the local tables are named the same.
NAMES = TableNames(profiles="ProfilesTable", plans="PlansTable", jobs="JobsTable", run_log="RunLogTable")


def resource():
    return boto3.resource("dynamodb", region_name="us-east-1", endpoint_url=ENDPOINT,
                          aws_access_key_id="local", aws_secret_access_key="local")


def template_tables():
    class Loader(yaml.SafeLoader):
        pass
    Loader.add_multi_constructor("!", lambda loader, suffix, node: None)
    resources = yaml.load((ROOT / "infra" / "template.yaml").read_text(encoding="utf-8"), Loader=Loader)["Resources"]
    return {n: r["Properties"] for n, r in resources.items() if r["Type"] == "AWS::DynamoDB::Table"}


def setup():
    res = resource()
    wanted = {name: name for name in ("ProfilesTable", "PlansTable", "JobsTable", "RunLogTable")}
    existing = {t.name for t in res.tables.all()}
    for logical, props in template_tables().items():
        if wanted[logical] in existing:
            res.Table(wanted[logical]).delete()
        res.create_table(TableName=wanted[logical], BillingMode="PAY_PER_REQUEST",
                         AttributeDefinitions=props["AttributeDefinitions"], KeySchema=props["KeySchema"])
    db = Database(NAMES, resource=res)
    families = json.loads((ROOT / "backend" / "tests" / "fixtures" / "families.json").read_text(encoding="utf-8"))
    profile = FamilyProfile.model_validate({k: v for k, v in families[FAMILY].items() if k != "description"})
    profile_id = db.create_profile(USER, profile).profile_id
    db.create_job(USER, JOB)
    OUT.mkdir(exist_ok=True)
    (OUT / "worker-event.json").write_text(json.dumps(
        {"type": "generate", "user_id": USER, "job_id": JOB, "profile_id": profile_id}, indent=1))
    print("ready:", OUT / "worker-event.json")


def verify():
    db = Database(NAMES, resource=resource())
    job = db.get_job(USER, JOB)
    print("job:", job)
    if job["status"] == "done":
        saved = db.get_plan(USER, job["plan_id"])
        log = db.get_run_log(USER, JOB)
        print(f"plan: {len(saved.plan.meals)} meals, {len(saved.recipes)} recipes, shopping Rs {saved.shopping_list.total_inr:.0f}, complete={saved.complete}")
        print(f"run log: {len(log)} items; summary: {log[-1].get('status')}, {log[-1].get('calls')} calls, cost micro-USD {log[-1].get('cost_usd_micro')}")


if __name__ == "__main__":
    {"setup": setup, "verify": verify}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
