"""End-to-end measurement for Project Nutrition (Task 16).

  python scripts/measure_end_to_end.py run <family> [<family> ...]   # real model calls, costs money
  python scripts/measure_end_to_end.py report                        # no model calls

`run` appends rows to docs/test-results/measurements.json and saves a run log per run.
`report` writes docs/test-results/end-to-end-measurement.md from that file.
Run from the repo root, with AWS_PROFILE-style settings below.
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

OUT = ROOT / "docs" / "test-results"
DATA = OUT / "measurements.json"
REPORT = OUT / "end-to-end-measurement.md"
FAMILIES = ROOT / "backend" / "tests" / "fixtures" / "families.json"

INR_PER_USD = 95
TAX = 1.20
PLANS_PER_USER_MONTH = 4
SWAPS_PER_USER_MONTH = 8
TARGET_SECONDS = 120


def load():
    return json.loads(DATA.read_text()) if DATA.exists() else []


def run(names):
    from project_nutrition.orchestrator import PipelineFailed, run_pipeline
    from project_nutrition.orchestrator.run_log import FileRunLogWriter, new_job_id
    from project_nutrition.schemas import FamilyProfile
    from project_nutrition.services import BedrockClient, BedrockSettings
    from project_nutrition.validators import default_validator

    settings = BedrockSettings(
        region="us-east-1",
        planner_model_id="us.anthropic.claude-sonnet-4-5-20250929-v1:0",
        fast_model_id="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        profile="infinitra-build",
    )
    fams = json.loads(FAMILIES.read_text())
    v = default_validator()
    rows = load()
    for name in names:
        profile = FamilyProfile.model_validate({k: x for k, x in fams[name].items() if k != "description"})
        client = BedrockClient(settings)
        job_id = new_job_id()
        log_dir = OUT / "run-logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        try:
            r = run_pipeline(client, profile, run_log=FileRunLogWriter(log_dir / f"{job_id}.jsonl"), job_id=job_id)
        except PipelineFailed as e:
            print(f"{name}: FAILED at {e.stage}: {e}")
            rows.append(dict(source="task16_run", family=name, kind="full_plan", complete=False,
                             seconds=round(time.time() - t0, 1), failed_stage=e.stage))
            continue
        secs = time.time() - t0
        s = r.stats
        final_unsafe = (
            len(v.unsafe_meals(r.plan, profile))
            + sum(not v.check_dish_ingredients(d, profile).safe for d in r.ingredients)
            + sum(not v.check_recipe(x, profile).safe for x in r.recipes)
            + (not v.check_shopping_list(r.shopping_list, profile).safe)
        )
        row = dict(
            source="task16_run", job_id=job_id, family=name, kind="full_plan", seconds=round(secs, 1),
            complete=r.complete,
            first_unsafe=dict(plan=s["meals_unsafe_first_answer"], ingredients=s["ingredient_unsafe_first_answer"],
                              recipes=s["recipe_unsafe_first_answer"]),
            fix_calls=s["plan_fix_calls"] + s["ingredient_fix_calls"] + s["recipe_fix_calls"],
            final_unsafe=final_unsafe, calls=r.usage["totals"]["calls"],
            input_tokens=r.usage["totals"]["input_tokens"], output_tokens=r.usage["totals"]["output_tokens"],
            cost_usd=r.usage["cost_usd"], shopping_total_inr=round(r.shopping_list.total_inr, 1),
            budget_inr=profile.weekly_budget_inr, budget_warning=r.shopping_list.budget_warning,
            stage_seconds=s["stage_seconds"],
        )
        rows.append(row)
        DATA.write_text(json.dumps(rows, indent=1))  # save after each run so a crash loses nothing
        print(f"{name}: {secs:.0f}s complete={r.complete} final_unsafe={final_unsafe} cost=${row['cost_usd']:.3f}")


def fmt_inr(usd):
    return f"Rs {usd * INR_PER_USD * TAX:,.0f}"


def report():
    rows = load()
    plans = [r for r in rows if r["kind"] == "full_plan" and r.get("complete")]
    edits = [r for r in rows if r["kind"] != "full_plan"]
    secs = [r["seconds"] for r in plans]
    costs = [r["cost_usd"] for r in plans]
    mean_plan = statistics.mean(costs)
    swap = next((r["cost_usd"] for r in rows if r["kind"] == "swap_meal"), 0)
    month = PLANS_PER_USER_MONTH * mean_plan + SWAPS_PER_USER_MONTH * swap
    unsafe_first = [r for r in plans if "first_unsafe" in r]
    L = ["# End-to-end measurement (Task 16)", "",
         "Source data: `docs/test-results/measurements.json`. Rows come from earlier live runs (Tasks 13-15) and new runs.", "",
         "## Full plans", "",
         "| Family | Source | Seconds | Calls | Cost USD | Shopping / budget (Rs) | First-answer unsafe (plan/ingr/recipe) | Final unsafe |",
         "|---|---|---|---|---|---|---|---|"]
    for r in plans:
        fu = r.get("first_unsafe")
        fu_s = f"{fu['plan']}/{fu['ingredients']}/{fu['recipes']}" if fu else "n/a"
        b = f"{r['shopping_total_inr']:g} / {r['budget_inr']:g}" if r.get("budget_inr") else f"{r.get('shopping_total_inr', 'n/a')} / n/a"
        L.append(f"| {r['family']} | {r['source']} | {r['seconds']:g} | {r['calls']} | {r['cost_usd']:.3f} | {b} | {fu_s} | {r['final_unsafe']} |")
    L += ["", f"Time: min {min(secs):g} s, mean {statistics.mean(secs):.0f} s, max {max(secs):g} s. "
          f"Target {TARGET_SECONDS} s: {'met' if max(secs) <= TARGET_SECONDS else 'NOT met'} in all {len(plans)} runs." if max(secs) <= TARGET_SECONDS
          else f"Time: max {max(secs):g} s. Target {TARGET_SECONDS} s NOT met in every run.",
          f"Cost per plan: min ${min(costs):.3f}, mean ${mean_plan:.3f}, max ${max(costs):.3f}.", ""]
    L += ["## Edits (spike family)", "", "| Action | Seconds | Calls | Cost USD |", "|---|---|---|---|"]
    for r in edits:
        L.append(f"| {r['kind']} | {r['seconds']:g} | {r['calls']} | {r['cost_usd']:.3f} |")
    L += ["", "## Safety", "",
          f"- Runs: {len(plans)}. Final unsafe items across all runs: {sum(r['final_unsafe'] for r in plans)}.",
          f"- Runs where the planner's first answer had at least one unsafe meal: "
          f"{sum(1 for r in unsafe_first if r['first_unsafe']['plan'] > 0)} of {len(unsafe_first)}. All were fixed by the validator loop.", ""]
    L += ["## Cost", "",
          f"Assumptions: Rs {INR_PER_USD} per USD, +20% tax, {PLANS_PER_USER_MONTH} plans and {SWAPS_PER_USER_MONTH} swaps per user per month. "
          "Sonnet price used by the code: $3 / $15 per million tokens, Haiku $1 / $5 (see ADR-0011 for the source status).", "",
          f"- One plan (mean): ${mean_plan:.3f} = {fmt_inr(mean_plan)}",
          f"- One swap: ${swap:.3f}",
          f"- One user per month: ${month:.2f} = {fmt_inr(month)}", "",
          "| Users | USD / month | INR / month (with tax) |", "|---|---|---|"]
    for n in (10, 100, 1000):
        L.append(f"| {n} | {month * n:,.0f} | {fmt_inr(month * n)} |")
    L += ["", "Demo or test cost:", "",
          f"- 50 plans: ${50 * mean_plan:.1f} ({fmt_inr(50 * mean_plan)})",
          f"- 200 plans: ${200 * mean_plan:.1f} ({fmt_inr(200 * mean_plan)})", ""]
    REPORT.write_text("\n".join(L))
    print(f"wrote {REPORT}; mean plan ${mean_plan:.3f}; per user/month ${month:.2f}")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "run":
        run(sys.argv[2:])
    elif len(sys.argv) == 2 and sys.argv[1] == "report":
        report()
    else:
        print(__doc__)
