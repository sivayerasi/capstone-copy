# End-to-end measurement (Task 16)

Source data: `docs/test-results/measurements.json`. Rows come from earlier live runs (Tasks 13-15) and new runs.

## Full plans

| Family | Source | Seconds | Calls | Cost USD | Shopping / budget (Rs) | First-answer unsafe (plan/ingr/recipe) | Final unsafe |
|---|---|---|---|---|---|---|---|
| south_veg_nut_allergy | task13_live_run | 73.6 | 10 | 0.179 | 1741 / 4000 | 3/0/0 | 0 |
| north_dairy_gluten | task13_live_run | 69.8 | 11 | 0.189 | 1472 / 5000 | 3/0/1 | 0 |
| vegan_family | task13_live_run | 68.4 | 10 | 0.172 | 1432 / 3500 | 1/0/0 | 0 |
| spike_family | task14_run_log demo-run-1 | 70.2 | 10 | 0.172 | 1668.5 / n/a | 1/0/0 | 0 |
| spike_family | task15_live_output | 71 | 9 | 0.163 | n/a / n/a | n/a | 0 |
| large_multi_allergy | task16_run | 82.5 | 10 | 0.199 | 6507.9 / 9000 | 1/0/0 | 0 |
| low_budget_family | task16_run | 64.4 | 9 | 0.142 | 2347 / 1500 | 0/0/0 | 0 |
| toddler_soy_family | task16_run | 65.7 | 9 | 0.151 | 1491.2 / 3800 | 0/0/0 | 0 |
| eggetarian_family | task16_run | 68.1 | 9 | 0.154 | 2397.5 / 4500 | 0/0/0 | 0 |

Time: min 64.4 s, mean 70 s, max 82.5 s. Target 120 s: met in all 9 runs.
Cost per plan: min $0.142, mean $0.169, max $0.199.

## Edits (spike family)

| Action | Seconds | Calls | Cost USD |
|---|---|---|---|
| swap_meal | 9 | 3 | 0.023 |
| regenerate_day | 19 | 3 | 0.039 |
| regenerate_unlocked_rest | 56 | 9 | 0.155 |

## Safety

- Runs: 9. Final unsafe items across all runs: 0.
- Runs where the planner's first answer had at least one unsafe meal: 5 of 8. All were fixed by the validator loop.

## Cost

Assumptions: Rs 95 per USD, +20% tax, 4 plans and 8 swaps per user per month. Sonnet price used by the code: $3 / $15 per million tokens, Haiku $1 / $5 (see ADR-0011 for the source status).

- One plan (mean): $0.169 = Rs 19
- One swap: $0.023
- One user per month: $0.86 = Rs 98

| Users | USD / month | INR / month (with tax) |
|---|---|---|
| 10 | 9 | Rs 980 |
| 100 | 86 | Rs 9,802 |
| 1000 | 860 | Rs 98,021 |

Demo or test cost:

- 50 plans: $8.4 (Rs 963)
- 200 plans: $33.8 (Rs 3,852)
