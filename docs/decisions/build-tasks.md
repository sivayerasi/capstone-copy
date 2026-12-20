# Build tasks: Project Nutrition

Generated 2026-12-10. Source: `docs/requirements.md` (FR and NFR IDs) and decision records 0001 to 0013.
32 tasks. Effort: S about 2 hours, M about 4 hours, L about 8 hours. Remaining estimate: about 146 hours.

| # | Task | Slice | Effort | Risk | Priority | Depends on |
|---|---|---|---|---|---|---|
| 1 | Project setup and local tooling | Foundation | S | low | Support | none |
| 2 | Data schemas (profile, plan, shopping list, recipe) | Safety core | M | low | Must | 1 |
| 3 | Safety validator: ingredient matching | Safety core | L | high | Must | 2 |
| 4 | Validator workflow: fix, retry, drop | Safety core | M | high | Must | 2, 3 |
| 5 | Sample families and validator regression tests | Safety core | M | medium | Must | 3 |
| 6 | Review of the allergen file by a dietitian or allergist | Safety core | S | medium | Must | 3, 5 |
| 7 | Bedrock client and model settings | Agents | M | medium | Must | 2 |
| 8 | Meal Planner agent | Agents | L | high | Must | 2, 7 |
| 9 | Planner with validator (walking skeleton, step 1) | Agents | M | high | Must | 3, 4, 8 |
| 10 | Ingredient agent: quantities per dish | Agents | M | medium | Must | 2, 7, 9 |
| 11 | Shopping list builder (code, no AI) | Agents | M | medium | Must | 2, 10 |
| 12 | Recipe agent (grouped calls) | Agents | M | medium | Must | 2, 7, 10 |
| 13 | Orchestrator pipeline | Agents | L | high | Must | 4, 9, 10, 11, 12 |
| 14 | Run log and token tracking | Agents | S | low | Should | 13 |
| 15 | Plan editing: swap, regenerate day, lock, regenerate all | Agents | L | high | Must | 13 |
| 16 | End-to-end measurement: speed, cost, quality | Agents | M | medium | Should | 13, 14, 15 |
| 17 | Database service (DynamoDB) | Backend | M | medium | Must | 2, 14 |
| 18 | SAM template: API, Cognito, Lambdas, permissions | Backend | L | medium | Must | 17 |
| 19 | Lambda packaging and cold start test | Backend | M | high | Must | 13, 18 |
| 20 | API handlers: profiles, plan jobs, saved plans, edits | Backend | L | medium | Must | 13, 15, 17, 18 |
| 21 | Frontend foundation | Frontend | M | low | Must | 1 |
| 22 | Sign-up, login and logout pages | Frontend | M | medium | Must | 18, 21 |
| 23 | Family profile form | Frontend | M | low | Must | 20, 21 |
| 24 | Generate, progress and error screens | Frontend | M | medium | Must | 20, 21 |
| 25 | Plan, recipe and shopping list views | Frontend | L | medium | Must | 20, 21 |
| 26 | Saved plans screen | Frontend | S | low | Must | 20, 21 |
| 27 | Edit controls | Frontend | M | medium | Must | 15, 25 |
| 28 | Print and download | Frontend | S | low | Should | 25 |
| 29 | Security and privacy review | Hardening | M | medium | Must | 20, 18 |
| 30 | Logging and budget alert in SAM | Hardening | S | low | Should | 18, 14 |
| 31 | Acceptance test run (AC-01 to AC-14) | Testing | L | medium | Must | 16, 20, 22, 23, 24, 25, 26, 27, 28 |
| 32 | Documentation and demo preparation | Testing | M | low | Support | 31 |

---

## Slice: Foundation

### Task 1: Project setup and local tooling

**Traces to**: none (setup or documentation)
**Depends on**: none
**Effort**: S  **Risk**: low  **Priority**: Support  **Status**: complete
**ADR reference**: ADR-0001, ADR-0013

**What to build**:
- Backend venv, pinned requirements, pytest
- Data files for prices and allergens
- SAM starter, React/Vite starter

**Acceptance criteria**:
- [x] pytest passes (5 tests)
- [x] npm run build succeeds
- [x] sam validate passes

## Slice: Safety core

### Task 2: Data schemas (profile, plan, shopping list, recipe)

**Traces to**: FR-PRO-01, FR-PRO-02, FR-PRO-03, FR-PRO-04, FR-PRO-05, FR-PRO-06, FR-PRO-07, FR-PRO-09, FR-MP-08, FR-ING-08, FR-REC-06, FR-SAF-06, NFR-MNT-01
**Depends on**: 1
**Effort**: M  **Risk**: low  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0006, ADR-0008

**What to build**:
- Pydantic models for family profile, dish, plan, shopping list, recipe
- Input rules: required fields, positive numbers, age range, allowed allergies, diets and regions
- No health-condition fields
- JSON schema check helper for agent output

**Acceptance criteria**:
- [x] Invalid profile is rejected with a clear message
- [x] Agent-output sample that breaks the schema is rejected
- [x] Spike family loads

### Task 3: Safety validator: ingredient matching

**Traces to**: FR-SAF-01, FR-SAF-02, FR-SAF-05, FR-MP-02, FR-MP-03, FR-ING-07
**Depends on**: 2
**Effort**: L  **Risk**: high  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0006
**Acceptance scenarios**: AC-03, AC-04

**What to build**:
- Normalise ingredient text, remove neutral phrases, match allergen and diet terms
- Use item tags from the price list; may_contain counts as unsafe for allergic members
- Unknown ingredient is unsafe for a member with an allergy
- Diet check: vegan, vegetarian, eggetarian, non-vegetarian
- Check a dish, a shopping item and a recipe step

**Acceptance criteria**:
- [x] Peanuts in the spike's Day 4 dish are flagged for the nut-allergic family
- [x] Eggplant, coconut milk and nutmeg are not flagged as allergens
- [x] Vegan family: milk, ghee, honey, egg and fish are flagged
- [x] Unknown ingredient with an allergic member is unsafe

### Task 4: Validator workflow: fix, retry, drop

**Traces to**: FR-SAF-03, FR-SAF-04, FR-SAF-06, NFR-REL-01
**Depends on**: 2, 3
**Effort**: M  **Risk**: high  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0005, ADR-0006
**Acceptance scenarios**: AC-10

**What to build**:
- On conflict ask the agent to fix the dish, up to 2 retries
- If still unsafe, drop the dish and record a notice for the user
- Check JSON structure before passing output to the next agent
- Works with a fake agent so no AWS calls are needed

**Acceptance criteria**:
- [x] Fake agent that fixes on retry 1 passes
- [x] Fake agent that never fixes: dish dropped, notice created, no unsafe dish in the result
- [x] Invalid JSON is retried then reported

### Task 5: Sample families and validator regression tests

**Traces to**: NFR-MNT-02, FR-SAF-01
**Depends on**: 3
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0006
**Acceptance scenarios**: AC-03, AC-04

**What to build**:
- About 8 sample families: nut allergy, dairy plus gluten, vegan, eggetarian, child, elderly, low budget, large family
- Regression test list of unsafe dishes (starting with the spike's peanut dish)

**Acceptance criteria**:
- [x] All sample families load
- [x] Each unsafe dish in the list is caught

### Task 6: Review of the allergen file by a dietitian or allergist

**Traces to**: FR-SAF-02
**Depends on**: 3, 5
**Effort**: S  **Risk**: medium  **Priority**: Must  **Status**: pending
**ADR reference**: ADR-0006

**What to build**:
- Human review of allergen_lexicon.json by a dietitian or allergist, or a documented best-effort review
- Fix flagged items and record the review date in the file meta

**Acceptance criteria**:
- [ ] Review recorded
- [ ] Open decisions confirmed: coconut, may-contain, hing, refined oils

## Slice: Agents

### Task 7: Bedrock client and model settings

**Traces to**: NFR-REL-01, NFR-SEC-02, NFR-SEC-03, NFR-SEC-06, NFR-CST-01
**Depends on**: 2
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0001, ADR-0002, ADR-0004

**What to build**:
- Strands model factory reading model IDs and region from settings
- Retry with backoff on throttling
- Capture token usage per call
- Send no email addresses to the model

**Acceptance criteria**:
- [x] Live call to Sonnet and Haiku works (needs AWS login)
- [x] Throttling error is retried
- [x] Token counts are returned

### Task 8: Meal Planner agent

**Traces to**: FR-MP-01, FR-MP-02, FR-MP-03, FR-MP-04, FR-MP-05, FR-MP-06, FR-MP-07, FR-MP-08, FR-PRO-05, NFR-MNT-01
**Depends on**: 2, 7
**Effort**: L  **Risk**: high  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0001, ADR-0004, ADR-0006
**Acceptance scenarios**: AC-02

**What to build**:
- Prompt file and output schema stored as separate versioned files
- 7 days x 4 meals with key ingredients and estimated cost per dish
- Diet, region, allergies, age-based portions and softness, dish repeat limit (max 2)
- Budget estimate and warning flag

**Acceptance criteria**:
- [x] Spike family returns 28 meals matching the schema
- [x] South Indian and North Indian samples look correct to you
- [x] Repeat limit respected

### Task 9: Planner with validator (walking skeleton, step 1)

**Traces to**: FR-SAF-01, FR-SAF-03, FR-SAF-04, FR-MP-03, FR-MP-06
**Depends on**: 3, 4, 8
**Effort**: M  **Risk**: high  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0005, ADR-0006
**Acceptance scenarios**: AC-03, AC-04, AC-05

**What to build**:
- Run the planner, validate, fix or drop dishes, return a safe plan with notices
- Measure how often the planner needs a fix across sample families

**Acceptance criteria**:
- [x] Nut-allergic family: no nuts in 10 runs
- [x] Vegan family: no animal products in 10 runs
- [x] Low budget shows a warning

### Task 10: Ingredient agent: quantities per dish

**Traces to**: FR-ING-01, FR-ING-02, FR-ING-08
**Depends on**: 2, 7, 9
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0004, ADR-0006

**What to build**:
- Prompt and schema for per-dish quantities scaled to family size and portions
- Output uses units from the price list where possible

**Acceptance criteria**:
- [x] Quantities per dish match the family size
- [x] Output validates against the schema
- [x] Validator passes on the output

### Task 11: Shopping list builder (code, no AI)

**Traces to**: FR-ING-01, FR-ING-03, FR-ING-04, FR-ING-05, FR-ING-06, FR-MP-06
**Depends on**: 2, 10
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0006
**Acceptance scenarios**: AC-05, AC-09

**What to build**:
- Merge duplicates across dishes with alias matching
- Group into vegetables, grains and pulses, dairy, spices, oils, others
- Price from price_reference.json, category average with an 'unknown price' mark otherwise
- Total, label as estimate, budget warning

**Acceptance criteria**:
- [x] Same ingredient in 3 dishes becomes one line with a total
- [x] Total matches the sum of items
- [x] Over-budget plan shows a warning

### Task 12: Recipe agent (grouped calls)

**Traces to**: FR-REC-01, FR-REC-02, FR-REC-03, FR-REC-04, FR-REC-05, FR-REC-06
**Depends on**: 2, 7, 10
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0004, ADR-0006
**Acceptance scenarios**: AC-09

**What to build**:
- 4 dishes per call
- Use the per-dish quantities from the Ingredient agent
- Steps, prep time, cook time, servings, regional style, tips

**Acceptance criteria**:
- [x] Every dish in the plan has a recipe
- [x] Recipe quantities equal the per-dish quantities
- [x] No allergen in any recipe step (validator)

### Task 13: Orchestrator pipeline

**Traces to**: NFR-REL-01, NFR-REL-02, NFR-PER-01, NFR-PER-04, NFR-CST-03, FR-SAF-03, FR-SAF-04
**Depends on**: 4, 9, 10, 11, 12
**Effort**: L  **Risk**: high  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0005, ADR-0006
**Acceptance scenarios**: AC-02, AC-10

**What to build**:
- Order: planner, validator, ingredient, validator, shopping builder, recipes in parallel groups, validator
- A failed dish or group does not stop the plan
- Progress events for the status endpoint
- Respect the Bedrock request limit

**Acceptance criteria**:
- [x] Full plan for the spike family in 2 minutes or less
- [x] One failing recipe group still returns the rest
- [x] Invalid JSON retried twice then reported

### Task 14: Run log and token tracking

**Traces to**: NFR-REL-03, NFR-CST-02
**Depends on**: 13
**Effort**: S  **Risk**: low  **Priority**: Should  **Status**: complete
**ADR reference**: ADR-0008, ADR-0011

**What to build**:
- Record each agent's input, output, validator result, retries and tokens, with no secrets or emails
- Writer interface that the database layer implements

**Acceptance criteria**:
- [x] Run log has an entry per agent step
- [x] Log contains no secrets or emails

### Task 15: Plan editing: swap, regenerate day, lock, regenerate all

**Traces to**: FR-EDT-01, FR-EDT-02, FR-EDT-03, FR-EDT-04, FR-EDT-05, FR-EDT-06, FR-EDT-07, NFR-PER-02, NFR-CST-03
**Depends on**: 13
**Effort**: L  **Risk**: high  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0005, ADR-0006
**Acceptance scenarios**: AC-06, AC-07, AC-08

**What to build**:
- Swap one meal and update only its recipe and shopping items
- Regenerate one day
- Locked meals stay unchanged when regenerating
- All edits pass the validator

**Acceptance criteria**:
- [x] Swap changes only that meal, recipe and affected items
- [x] 3 locked meals unchanged after regenerate
- [x] Single swap in 30 seconds or less

### Task 16: End-to-end measurement: speed, cost, quality

**Traces to**: NFR-PER-01, NFR-PER-02, NFR-CST-01
**Depends on**: 13, 14, 15
**Effort**: M  **Risk**: medium  **Priority**: Should  **Status**: complete
**ADR reference**: ADR-0004, ADR-0011

**What to build**:
- Run all sample families, record time, tokens and cost from the run log
- Replace the 2x cost guess in ADR-0011 with measured numbers
- Compare newer Sonnet and Haiku versions (skipped to save cost; noted in ADR-0004)

**Acceptance criteria**:
- [x] Table of time and cost per family
- [x] ADR-0011 updated
- [x] Model choice confirmed or changed in ADR-0004

## Slice: Backend

### Task 17: Database service (DynamoDB)

**Traces to**: FR-DAT-01, FR-DAT-02, FR-DAT-04, FR-ACC-04, NFR-SEC-05
**Depends on**: 2, 14
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0008

**What to build**:
- Profiles, Plans, Jobs, RunLog access with user-ID keys
- Plan saved with its shopping list, recipes and profile copy
- Tests use a mocked DynamoDB

**Acceptance criteria**:
- [x] User A cannot read user B's data
- [x] Plan round-trips with its shopping list and recipes

### Task 18: SAM template: API, Cognito, Lambdas, permissions

**Traces to**: FR-ACC-01, FR-ACC-02, FR-ACC-03, FR-ACC-05, NFR-SEC-01, NFR-SEC-02, NFR-SEC-03, NFR-SEC-05
**Depends on**: 17
**Effort**: L  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0007, ADR-0009, ADR-0013

**What to build**:
- Cognito user pool with email verification
- API Gateway checks the token
- API Lambda and worker Lambda (long timeout)
- Least-privilege roles for the tables and Bedrock models
- Secrets Manager only where a secret exists

**Acceptance criteria**:
- [x] sam validate --lint passes
- [x] sam build succeeds
- [x] Roles reviewed: no wildcard access to all resources

### Task 19: Lambda packaging and cold start test

**Traces to**: NFR-PER-01, NFR-PER-03
**Depends on**: 13, 18
**Effort**: M  **Risk**: high  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0007, ADR-0013

**What to build**:
- sam build with Strands and run the worker locally with sam local invoke
- Check package size and cold start time

**Acceptance criteria**:
- [x] Package builds within Lambda size limits
- [x] Cold start time recorded (import time only; real AWS cold start measured after first deploy)
- [x] Worker runs a plan locally

### Task 20: API handlers: profiles, plan jobs, saved plans, edits

**Traces to**: FR-PRO-08, FR-PRO-07, FR-DAT-03, FR-ACC-04, NFR-SEC-04, NFR-PER-03, NFR-REL-01, FR-WEB-10
**Depends on**: 13, 15, 17, 18
**Effort**: L  **Risk**: medium  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0007, ADR-0008, ADR-0009
**Acceptance scenarios**: AC-11

**What to build**:
- Profile create, edit, delete
- Start plan returns a job ID; status endpoint; get, list and delete plans
- Edit endpoints for swap, regenerate day, lock, regenerate all
- Input validation and clear error messages; user ID from the verified token only

**Acceptance criteria**:
- [x] Without a token every call is rejected
- [x] Generation failure returns a clear message and allows retry
- [x] Saved plan reopens with all parts

## Slice: Frontend

### Task 21: Frontend foundation

**Traces to**: FR-WEB-09, FR-WEB-11, NFR-USE-02
**Depends on**: 1
**Effort**: M  **Risk**: low  **Priority**: Must  **Status**: complete
**ADR reference**: ADR-0003
**Acceptance scenarios**: AC-12, AC-14

**What to build**:
- Router, layout, API client, auth state
- Medical disclaimer visible on every page
- Mobile-first styles, English text

**Acceptance criteria**:
- [x] Disclaimer visible on all pages
- [x] Layout works at phone width

### Task 22: Sign-up, login and logout pages

**Traces to**: FR-ACC-01, FR-ACC-02, FR-WEB-01
**Depends on**: 18, 21
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: code ready — verify end-to-end after deploy
**ADR reference**: ADR-0009
**Acceptance scenarios**: AC-01

**What to build**:
- Pages for sign-up, email code confirmation, login, logout
- Clear error for wrong password and duplicate email

**Acceptance criteria**:
- [ ] New user can sign up, confirm, log in and out (needs the deployed Cognito stack)
- [ ] Wrong password rejected (needs the deployed Cognito stack)

### Task 23: Family profile form

**Traces to**: FR-PRO-01, FR-PRO-02, FR-PRO-03, FR-PRO-04, FR-PRO-05, FR-PRO-06, FR-PRO-07, FR-PRO-08, FR-PRO-09, FR-WEB-02, NFR-USE-03
**Depends on**: 20, 21
**Effort**: M  **Risk**: low  **Priority**: Must  **Status**: code ready — verify end-to-end after deploy
**ADR reference**: ADR-0003, ADR-0008

**What to build**:
- Members, allergies list, one diet, one region, budget in INR
- Validation with messages that say what to fix
- Save, edit, delete profile; no health-condition fields

**Acceptance criteria**:
- [ ] Invalid input shows a clear message (needs the deployed API)
- [ ] Saved profile can be edited and deleted (needs the deployed API)

### Task 24: Generate, progress and error screens

**Traces to**: FR-WEB-03, FR-WEB-10, NFR-PER-03
**Depends on**: 20, 21
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: code ready — verify end-to-end after deploy
**ADR reference**: ADR-0007

**What to build**:
- Start generation, poll job status, progress indicator
- Failure message with a retry button

**Acceptance criteria**:
- [ ] Progress shows while a plan builds (needs the deployed API)
- [ ] Failure shows a message and retry works (needs the deployed API)

### Task 25: Plan, recipe and shopping list views

**Traces to**: FR-WEB-04, FR-WEB-05, FR-WEB-06, FR-ING-06, FR-MP-06, NFR-USE-01
**Depends on**: 20, 21
**Effort**: L  **Risk**: medium  **Priority**: Must  **Status**: code ready — verify end-to-end after deploy
**ADR reference**: ADR-0003
**Acceptance scenarios**: AC-02, AC-05, AC-12

**What to build**:
- 7 days x 4 meals grid that works on phones
- Recipe page for any dish
- Shopping list by category with estimated total, labelled as estimate
- Budget warning and notices for dropped dishes

**Acceptance criteria**:
- [ ] Plan opens as a 7x4 view (needs the deployed API)
- [ ] Costs are labelled as estimates (needs the deployed API)
- [ ] Notice shows when a dish was left out (needs the deployed API)

### Task 26: Saved plans screen

**Traces to**: FR-WEB-07, FR-DAT-03
**Depends on**: 20, 21
**Effort**: S  **Risk**: low  **Priority**: Must  **Status**: pending
**ADR reference**: ADR-0003
**Acceptance scenarios**: AC-11

**What to build**:
- List, reopen and delete saved plans

**Acceptance criteria**:
- [ ] Saved plan appears after logging out and in

### Task 27: Edit controls

**Traces to**: FR-EDT-01, FR-EDT-02, FR-EDT-03, FR-EDT-04
**Depends on**: 15, 25
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: code ready — verify end-to-end after deploy (needs the deployed API)
**ADR reference**: ADR-0003
**Acceptance scenarios**: AC-06, AC-07, AC-08

**What to build**:
- Swap meal, regenerate day, lock and unlock meals, regenerate all
- Show which parts changed

**Acceptance criteria**:
- [ ] Locked meals unchanged after regenerate
- [ ] Only the chosen part changes

### Task 28: Print and download

**Traces to**: FR-WEB-08
**Depends on**: 25
**Effort**: S  **Risk**: low  **Priority**: Should  **Status**: code ready — verify end-to-end after deploy
**ADR reference**: ADR-0003
**Acceptance scenarios**: AC-13

**What to build**:
- Print-friendly styles and a download for the plan and shopping list

**Acceptance criteria**:
- [ ] Readable printed plan and shopping list

## Slice: Hardening

### Task 29: Security and privacy review

**Traces to**: NFR-SEC-04, NFR-SEC-06, NFR-SEC-07, NFR-SEC-02, NFR-SEC-03
**Depends on**: 20, 18
**Effort**: M  **Risk**: medium  **Priority**: Must  **Status**: pending
**ADR reference**: ADR-0002, ADR-0009, ADR-0012

**What to build**:
- Check input sanitising, secrets in code and logs, least-privilege roles, data sent to the model
- Account and data deletion (Should)
- Short privacy note that states where data is stored

**Acceptance criteria**:
- [ ] No secrets in repo or logs
- [ ] Model input contains no emails
- [ ] Account deletion removes the user's data

### Task 30: Logging and budget alert in SAM

**Traces to**: NFR-REL-03, NFR-CST-02
**Depends on**: 18, 14
**Effort**: S  **Risk**: low  **Priority**: Should  **Status**: pending
**ADR reference**: ADR-0011, ADR-0013

**What to build**:
- CloudWatch log settings without secrets
- AWS budget alert at USD 25 per month in the template

**Acceptance criteria**:
- [ ] Template validates
- [ ] Alert defined

## Slice: Testing

### Task 31: Acceptance test run (AC-01 to AC-14)

**Traces to**: NFR-USE-01, FR-SAF-04
**Depends on**: 16, 20, 22, 23, 24, 25, 26, 27, 28
**Effort**: L  **Risk**: medium  **Priority**: Must  **Status**: pending
**ADR reference**: ADR-0005, ADR-0006
**Acceptance scenarios**: AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, AC-08, AC-09, AC-10, AC-11, AC-12, AC-13, AC-14

**What to build**:
- Run every acceptance scenario with the sample families and record results
- Fix defects found

**Acceptance criteria**:
- [ ] Results table for AC-01 to AC-14
- [ ] Any failure has a fix or a recorded reason

### Task 32: Documentation and demo preparation

**Traces to**: none (setup or documentation)
**Depends on**: 31
**Effort**: M  **Risk**: low  **Priority**: Support  **Status**: pending
**ADR reference**: ADR-0013

**What to build**:
- User guide
- Update architecture document and decision records
- Test results and final report material
- Demo script with sample families

**Acceptance criteria**:
- [ ] Documents match the built system

---

## Gap analysis

Requirements indexed: 86 (67 Must). Covered by at least one task: 86.
Not covered: none.
Not covered and Must: none.
